"""The Copilot as a LangGraph graph: its state, its nodes and its edges.

A model node and a ToolNode loop until the model answers. A sign-off pauses in a
node of its own for the handler's go-ahead; LangGraph runs it again from the top when
it resumes, so nothing goes before the interrupt.
"""

from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.runtime import Runtime
from langgraph.store.base import BaseStore
from langgraph.types import interrupt

from agent import api
from agent.copilot import app_api, cards, memory
from agent.copilot.tools import COPILOT_TOOLS, CopilotContext

CALL_LIMIT = 25  # model calls in one turn


class CopilotState(TypedDict):
    """What a conversation keeps: its messages, the model calls of the turn going
    on, and the card a sign-off waits on. Never the sign-in."""

    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int
    confirmation: dict | None
    remembered: list[str]


CopilotGraph = CompiledStateGraph[
    CopilotState, CopilotContext, CopilotState, CopilotState
]


class CallLimitReached(RuntimeError):
    """The Copilot used all its model calls in a turn without answering."""


def opening(question: str) -> CopilotState:
    """A turn's input: the handler's message, with the turn's calls counted afresh."""
    return CopilotState(
        messages=[HumanMessage(question)],
        model_calls=0,
        confirmation=None,
        remembered=[],
    )


def who(handler: dict) -> str:
    """Who the Copilot works for, as the app says, never as the model or the message
    says."""
    can = "can" if handler["can_approve_over_limit"] else "can't"
    return (
        f"You work for {handler['name']} ({handler['role']}, {handler['handler_id']}), "
        f"who {can} sign off payouts over the approval limit."
    )


def recall(state: CopilotState, runtime: Runtime[CopilotContext]) -> dict:
    """Look up what the Copilot remembers about the handler that bears on their
    message, as a card like any other. Without a memory there's nothing to do."""
    if runtime.store is None:
        return {}
    context = runtime.context
    message = state["messages"][-1].text
    step_id = cards.start(context, "memory", "recall", message[:80], "Asked memory")
    try:
        found = memory.recall(runtime.store, context.handler["handler_id"], message)
    except memory.UNREACHABLE as error:
        cards.end(
            context,
            step_id,
            "failed",
            "Asked memory",
            f"Memory can't be reached: {error}",
        )
        return {}
    detail = "\n".join(found) or "Nothing remembered that bears on this"
    cards.end(context, step_id, "done", detail, None)
    return {"remembered": found}


def system_prompt(instructions: str, state: CopilotState, handler: dict) -> str:
    """The instructions, who the Copilot works for, and what it remembers of them."""
    remembered = state.get("remembered") or []
    notes = "\n".join(f"- {note}" for note in remembered)
    memory_part = f"\n\nWhat you remember about them:\n{notes}" if notes else ""
    return f"{instructions}\n\n{who(handler)}{memory_part}"


def after_model(state: CopilotState) -> str:
    last = state["messages"][-1]
    return "tools" if isinstance(last, AIMessage) and last.tool_calls else END


def after_tools(state: CopilotState) -> str:
    """Pause for the handler's go-ahead when a sign-off asked for it."""
    return "confirm" if state["confirmation"] else "model"


def confirm(state: CopilotState, runtime: Runtime[CopilotContext]) -> dict:
    """Wait for the handler to press Sign off and pay, or Cancel, then do as they
    said and tell the model."""
    answer = interrupt(state["confirmation"])
    card = state["confirmation"] or {}
    context = runtime.context
    name = context.handler["name"]
    claim_id = card["claim_id"]
    held = f"{claim_id} (a payout of ${card['amount']:,.2f} to {card['customer']})"
    if answer != "sign_off":
        told = f"{name} pressed Cancel: {held} wasn't signed off, and still waits."
        return {"confirmation": None, "messages": [HumanMessage(told)]}
    step_id = cards.start(
        context, "action", "sign_off_claim", claim_id, "Sign off and pay"
    )
    try:
        paid = app_api.sign_off(context.sign_in, claim_id)
    except api.Refused as refused:
        cards.end(context, step_id, "refused", "Sign off and pay", str(refused))
        told = (
            f"{name} pressed Sign off and pay for {held}, but the app refused: "
            f"{refused}"
        )
    else:
        amount = paid["payment"]["amount"]
        cards.end(context, step_id, "done", f"Paid ${amount:,.2f}", None)
        told = f"{name} pressed Sign off and pay: {claim_id} was paid ${amount:,.2f}."
    return {"confirmation": None, "messages": [HumanMessage(told)]}


def build(
    model: BaseChatModel,
    instructions: str,
    saver: BaseCheckpointSaver,
    store: BaseStore | None,
) -> CopilotGraph:
    """Build the Copilot around a model and its instructions, saving every step."""
    bound = model.bind_tools(COPILOT_TOOLS)

    def call_model(state: CopilotState, runtime: Runtime[CopilotContext]) -> dict:
        """Call the model with the conversation so far, up to the turn's limit, and
        record the call's tokens for the app to price."""
        if state["model_calls"] >= CALL_LIMIT:
            raise CallLimitReached(f"Stopped at {CALL_LIMIT} model calls")
        context = runtime.context
        system = SystemMessage(system_prompt(instructions, state, context.handler))
        reply = bound.invoke([system, *state["messages"]])
        usage = reply.usage_metadata
        app_api.record_usage(
            context.sign_in,
            context.conversation_id,
            context.turn_id,
            {
                "model": reply.response_metadata["model_name"],
                "input_tokens": usage["input_tokens"] if usage else 0,
                "output_tokens": usage["output_tokens"] if usage else 0,
            },
        )
        return {"messages": [reply], "model_calls": state["model_calls"] + 1}

    builder = StateGraph(CopilotState, context_schema=CopilotContext)
    builder.add_node("recall", recall)
    builder.add_node("model", call_model)
    builder.add_node(
        "tools",
        ToolNode(COPILOT_TOOLS, handle_tool_errors=False, wrap_tool_call=cards.record),
    )
    builder.add_node("confirm", confirm)
    builder.add_edge(START, "recall")
    builder.add_edge("recall", "model")
    builder.add_conditional_edges("model", after_model)
    builder.add_conditional_edges("tools", after_tools)
    builder.add_edge("confirm", "model")
    return builder.compile(checkpointer=saver, store=store)
