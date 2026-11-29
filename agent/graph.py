"""The claim worker as a LangGraph graph: its state, its nodes and its edges.

The nodes take the place of the worker's middleware: the agent node counts the
model calls and retries the model, the tools node hands the backend's refusals to
the model, and the graph waits for a sign-off and pays.
"""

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
from langgraph.types import RetryPolicy, interrupt

from agent import api
from agent.tools import CLAIM_TOOLS, ClaimContext

CALL_LIMIT = 30
RETRY_DELAY = 5.0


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


def refusal(error: api.Refused) -> str:
    """Give the backend's refusal to the model. Any other error stops the claim."""
    return str(error)


def decided(messages: list[AnyMessage]) -> bool:
    """Whether this thread recorded its decision. A refusal doesn't count."""
    return any(
        isinstance(m, ToolMessage)
        and m.name == "record_decision"
        and m.status != "error"
        for m in messages
    )


def after_agent(state: ClaimState) -> str:
    """Run the tools the model asked for, or follow the claim as the backend has it."""
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and last.tool_calls:
        return "tools"
    claim = api.get_claim(state["claim_id"])
    if claim["status"] == "awaiting_signoff":
        return "sign_off"
    if claim["decision"] == "approve" and claim["payment"] is None:
        return "pay"
    return END


def sign_off(state: ClaimState) -> dict:
    """Wait for a handler's sign-off. The backend records it; the resume brings it."""
    interrupt({"claim_id": state["claim_id"]})
    return {}


def pay(state: ClaimState) -> dict:
    """Pay the approved payout. The backend treats a repeat as done."""
    claim_id = state["claim_id"]
    payout = api.get_claim(claim_id)["payout"]
    api.pay_claim(claim_id, payout)
    api.record_step(claim_id, f"Paid ${payout:,.2f}")
    return {}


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
    model: BaseChatModel, instructions: str, saver: BaseCheckpointSaver
) -> ClaimGraph:
    """Build the claim worker around a model and its instructions, saving every step."""
    bound = model.bind_tools(CLAIM_TOOLS)
    system = SystemMessage(instructions)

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
        "agent", agent, retry_policy=RetryPolicy(initial_interval=RETRY_DELAY)
    )
    builder.add_node("tools", ToolNode(CLAIM_TOOLS, handle_tool_errors=refusal))
    builder.add_node("sign_off", sign_off)
    builder.add_node("pay", pay)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", after_agent)
    builder.add_edge("tools", "agent")
    builder.add_edge("sign_off", "pay")
    builder.add_edge("pay", END)
    return builder.compile(checkpointer=saver)
