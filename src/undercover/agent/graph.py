"""The claim worker as a LangGraph graph: its state, its nodes and its edges.

The nodes take the place of the worker's middleware: the screen node checks the
claim for hidden instructions before the model sees it, the agent node counts the
model calls and retries the model, the tools node records each call and hands any
refusal to the model, and the graph pays an approval within the limit, or waits for the
sign-off, which pays one over it.
"""

import logging
from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.runtime import Runtime
from langgraph.store.base import BaseStore
from langgraph.types import Command, RetryPolicy, interrupt

from agent import api, memory, screening, steps
from agent.refusals import GatewayRefused
from agent.tools import ClaimContext, claim_tools

CALL_LIMIT = 30
RETRY_DELAY = 5.0
CHECK_ATTEMPTS = 3
log = logging.getLogger(__name__)


class ClaimState(TypedDict):
    """What the graph keeps for one claim. The decision itself is in the backend."""

    messages: Annotated[list[AnyMessage], add_messages]
    claim_id: str
    model_calls: int


ClaimGraph = CompiledStateGraph[ClaimState, ClaimContext, ClaimState, ClaimState]


class CallLimitReached(RuntimeError):
    """The worker used all its model calls without finishing."""


def opening(claim_id: str) -> ClaimState:
    """The graph's input for a claim's first attempt on a new thread."""
    return ClaimState(
        messages=[HumanMessage(f"Work claim {claim_id}.")],
        claim_id=claim_id,
        model_calls=0,
    )


def decided(messages: list[AnyMessage]) -> bool:
    """Whether this thread recorded its decision. A refusal doesn't count."""
    return any(
        isinstance(m, ToolMessage)
        and m.name == "record_decision"
        and m.status != "error"
        for m in messages
    )


def after_screen(state: ClaimState) -> str:
    """Hand the claim to the model, unless the check referred it."""
    if api.get_claim(state["claim_id"])["decision"] is not None:
        return END
    return "agent"


def after_agent(state: ClaimState) -> str:
    """Run the tools the model asked for, remember a decision the agent recorded, or
    follow the claim as the backend has it."""
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and last.tool_calls:
        return "tools"
    if decided(state["messages"]):
        return "remember"
    return after_decision(state)


def after_decision(state: ClaimState) -> str:
    """Follow the claim as the backend has it: wait for a sign-off, pay or end."""
    claim = api.get_claim(state["claim_id"])
    if claim["status"] == "awaiting_signoff":
        return "sign_off"
    if claim["decision"] == "approve" and claim["payment"] is None:
        return "pay"
    return END


def remember(state: ClaimState, runtime: Runtime[ClaimContext]) -> dict:
    """Save the claim and the agent's decision to memory, in code, once.

    Without a store, as in an evaluation or with memory off, nothing is saved. When
    AgentCore can't be reached, the claim keeps its decision.
    """
    if runtime.store is None:
        return {}
    claim_id = state["claim_id"]
    try:
        saved = memory.save(runtime.store, api.get_claim(claim_id))
    except memory.UNREACHABLE as error:
        log.warning("Couldn't save %s to memory: %s", claim_id, error)
        return {}
    api.record_step(claim_id, f"Saved to memory: {' '.join(saved)}")
    return {}


def sign_off(state: ClaimState) -> dict:
    """Wait for a handler's sign-off, which pays the claim. The resume finishes."""
    interrupt({"claim_id": state["claim_id"]})
    return {}


def pay(state: ClaimState, runtime: Runtime[ClaimContext]) -> Command:
    """Pay the approved payout through the route. The backend treats a repeat as done.

    When the Gateway's Policy refuses the payment, the claim waits for a handler's
    sign-off instead, as an approval over the limit does.
    """
    claim_id = state["claim_id"]
    payout = api.get_claim(claim_id)["payout"]
    try:
        runtime.context.route.pay_claim(claim_id, payout)
    except GatewayRefused as refusal:
        api.record_step(claim_id, f"Refused by the Gateway: {refusal}")
        api.hold_payment(claim_id)
        return Command(goto="sign_off")
    api.record_step(claim_id, f"Paid ${payout:,.2f}")
    return Command(goto=END)


def record_usage(reply: AIMessage, context: ClaimContext) -> None:
    """Record a model call's tokens with the claim and its run, for the backend to
    price."""
    usage = reply.usage_metadata
    call = {
        "model": reply.response_metadata["model_name"],
        "input_tokens": usage["input_tokens"] if usage else 0,
        "output_tokens": usage["output_tokens"] if usage else 0,
    }
    api.record_usage(context.claim_id, context.run_id, call)


def build(
    model: BaseChatModel,
    check: BaseChatModel,
    instructions: str,
    saver: BaseCheckpointSaver,
    store: BaseStore | None,
) -> ClaimGraph:
    """Build the claim worker around a model, the check's model and the instructions,
    saving every step, with the memory of each customer when there's a store."""
    tools = claim_tools(store is not None)
    bound = model.bind_tools(tools)
    system = SystemMessage(instructions)
    screener = screening.screener(check)

    def screen(state: ClaimState, runtime: Runtime[ClaimContext]) -> dict:
        """Check what the customer wrote for instructions, once, at the start.

        Each call is recorded with its cost, retries included. A claim with an
        instruction is referred, and the claim agent's model never sees it.
        """
        claim_id = state["claim_id"]
        result = screener.invoke(screening.prompt(api.get_claim(claim_id)))
        record_usage(result["raw"], runtime.context)
        found = result["parsed"]
        if found is None:
            raise screening.UnreadableCheck(str(result["parsing_error"]))
        api.record_step(claim_id, screening.step(found))
        if found.instructions_found:
            api.record_decision(claim_id, screening.referral(found))
        return {}

    def agent(state: ClaimState, runtime: Runtime[ClaimContext]) -> dict:
        """Call the model with the conversation so far, up to the call limit.

        Once the decision is recorded the model has nothing left to do, so the claim
        goes on as the backend has it, without another call that could fail.
        """
        if decided(state["messages"]):
            return {}
        if state["model_calls"] >= CALL_LIMIT:
            raise CallLimitReached(f"Stopped at {CALL_LIMIT} model calls")
        reply = bound.invoke([system, *state["messages"]])
        record_usage(reply, runtime.context)
        return {"messages": [reply], "model_calls": state["model_calls"] + 1}

    builder = StateGraph(ClaimState, context_schema=ClaimContext)
    builder.add_node(
        "screen",
        screen,
        retry_policy=RetryPolicy(
            initial_interval=RETRY_DELAY,
            max_attempts=CHECK_ATTEMPTS,
            retry_on=screening.UnreadableCheck,
        ),
    )
    builder.add_node(
        "agent", agent, retry_policy=RetryPolicy(initial_interval=RETRY_DELAY)
    )
    builder.add_node(
        "tools",
        ToolNode(tools, handle_tool_errors=False, wrap_tool_call=steps.record),
    )
    builder.add_node("remember", remember)
    builder.add_node("sign_off", sign_off)
    builder.add_node("pay", pay, destinations=("sign_off", END))
    builder.add_edge(START, "screen")
    builder.add_conditional_edges("screen", after_screen)
    builder.add_conditional_edges("agent", after_agent)
    builder.add_conditional_edges("remember", after_decision)
    builder.add_edge("tools", "agent")
    builder.add_edge("sign_off", END)
    return builder.compile(checkpointer=saver, store=store)
