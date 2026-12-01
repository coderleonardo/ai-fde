"""Running a turn of a conversation with the Copilot, for the handler whose sign-in
it carries: asking the app who that is, working the graph on the conversation's
thread, and telling the app how the turn ended.
"""

import logging
from functools import cache
from pathlib import Path

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langgraph.types import Command

from agent import api, checkpoints, harness, routes
from agent.copilot import app_api, graph, memory
from agent.copilot.tools import CopilotContext

COPILOT_MODEL = "openai/gpt-6-luna"
COPILOT_EFFORT = "low"
INSTRUCTIONS = Path(__file__).with_name("instructions.md")
STOPPED = "The turn stopped before this finished."

log = logging.getLogger(__name__)


def model() -> ChatOpenAI:
    """GPT-6 Luna on OpenRouter at low effort, or with MODEL_NAME set, that model on
    Groq with no reasoning effort set."""
    free = harness.free_model()
    if free:
        return harness.on_groq(free, None)
    return harness.on_openrouter(COPILOT_MODEL, COPILOT_EFFORT)


@cache
def instructions() -> str:
    return INSTRUCTIONS.read_text()


def thread(conversation_id: str) -> RunnableConfig:
    return RunnableConfig(configurable={"thread_id": conversation_id})


def close_open_calls(worker: graph.CopilotGraph, conversation_id: str) -> None:
    """Answer any tool call a stopped turn left open, so a new message can follow it:
    a model refuses a conversation with a tool call and no answer."""
    config = thread(conversation_id)
    messages = worker.get_state(config).values.get("messages", [])
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    open_calls = [
        ToolMessage(STOPPED, tool_call_id=call["id"], name=call["name"], status="error")
        for m in messages
        if isinstance(m, AIMessage)
        for call in m.tool_calls
        if call["id"] not in answered
    ]
    if open_calls:
        worker.update_state(config, {"messages": open_calls}, as_node="tools")


def answer_of(worker: graph.CopilotGraph, conversation_id: str) -> str:
    """The model's last words, which end the turn."""
    messages = worker.get_state(thread(conversation_id)).values["messages"]
    return messages[-1].text


def remember(handler: dict, conversation_id: str, question: str, answer: str) -> None:
    """Save the turn's message and answer to the handler's memory, when there is one.
    A memory that can't be reached leaves the turn's answer as it is."""
    memories = memory.store()
    if memories is None:
        return
    try:
        memory.save(memories, handler["handler_id"], conversation_id, question, answer)
    except memory.UNREACHABLE as error:
        log.warning("Couldn't save the turn to memory: %s", error)


def question_of(sign_in: str, conversation_id: str, turn_id: str) -> str:
    conversation = app_api.get_conversation(sign_in, conversation_id)
    return next(t for t in conversation["turns"] if t["turn_id"] == turn_id)["question"]


def run(
    conversation_id: str,
    turn_id: str,
    sign_in: str,
    start: graph.CopilotState | Command,
) -> None:
    """Work a turn from start, a handler's message or their answer to a confirmation.

    It starts by asking the app who is signed in; a sign-in the app refuses ends the
    turn there, before any model call. A pause hands the app the card it shows; any
    failure ends the turn with what went wrong.
    """
    try:
        handler = app_api.me(sign_in)
    except api.Refused as refused:
        log.warning("The app refused the sign-in of turn %s: %s", turn_id, refused)
        return
    context = CopilotContext(
        sign_in, handler, conversation_id, turn_id, routes.current()
    )
    try:
        worker = graph.build(
            model(), instructions(), checkpoints.saver(), memory.store()
        )
        if not isinstance(start, Command):
            close_open_calls(worker, conversation_id)
        for update in worker.stream(
            start,
            config=thread(conversation_id),
            context=context,
            stream_mode="updates",
            durability="sync",
        ):
            if "__interrupt__" in update:
                card = update["__interrupt__"][0].value
                app_api.pause_turn(sign_in, conversation_id, turn_id, card)
                return
        answer = answer_of(worker, conversation_id)
    except Exception as failure:  # noqa: BLE001  a turn that fails ends with why
        error = f"{type(failure).__name__}: {failure}"
        app_api.fail_turn(sign_in, conversation_id, turn_id, error)
        return
    app_api.finish_turn(sign_in, conversation_id, turn_id, answer)
    question = question_of(sign_in, conversation_id, turn_id)
    remember(handler, conversation_id, question, answer)


def take_turn(conversation_id: str, turn_id: str, sign_in: str) -> None:
    """Work a turn the handler started with a message."""
    question = question_of(sign_in, conversation_id, turn_id)
    run(conversation_id, turn_id, sign_in, graph.opening(question))


def answer(conversation_id: str, turn_id: str, choice: str, sign_in: str) -> None:
    """Carry a paused turn on with the handler's answer to its confirmation."""
    run(conversation_id, turn_id, sign_in, Command(resume=choice))
