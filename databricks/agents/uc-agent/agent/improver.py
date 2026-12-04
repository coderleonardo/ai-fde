"""The improver: an agent that proposes better versions of the claim agent.

It follows a recipe, as in our team's lab: read the results, propose a change, wait
for a handler to approve it, run the evaluations, and propose a better recipe.
LangChain's HumanInTheLoopMiddleware pauses it at each proposal, with its progress
saved, so a round waiting for a handler survives a restart. The backend records the
round, applies our rule and refuses whatever a stopped round asks for.
"""

import contextvars
import json
from dataclasses import dataclass
from typing import Any

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    HumanInTheLoopMiddleware,
    InputAgentState,
    InterruptOnConfig,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelResponse,
    after_model,
    before_model,
    wrap_model_call,
)
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import Command

from agent import api, checkpoints, dispatcher, harness, improver_api, tracing

CONFIG = {"model": "openai/gpt-oss-120b", "reasoning_effort": "medium"}
CALL_LIMIT = 40
START = "Please carry out one round of your recipe."
EVALUATIONS = ("evaluation", "held_out", "held_out")
APPROVAL: InterruptOnConfig = {"allowed_decisions": ["approve", "reject"]}

Middleware = AgentMiddleware[Any, Any, Any]


@dataclass(frozen=True)
class RoundContext:
    """The improver's context: the round it works in."""

    round_id: str


def work_evaluation(run_id: str, concurrency: int) -> None:
    """Work an evaluation through the dispatcher and finish it.

    It runs in a fresh context, as the harness runs each claim graph: a graph
    compiled without a checkpointer otherwise saves into its caller's thread.
    """
    contextvars.Context().run(dispatcher.dispatch, run_id, concurrency)
    api.finish_run(run_id)


@tool
def read_results(runtime: ToolRuntime[RoundContext]) -> str:
    """Read the current version of the claim agent's configuration, its scores, its
    mistakes and weakest explanations on the evaluation set, the earlier rounds, the
    objectives, the noise and tolerance, the spending left and the models allowed."""
    results = improver_api.read_results(runtime.context.round_id)
    return json.dumps(results, indent=2, default=str)


@tool(parse_docstring=True)
def propose_change(
    instructions: str,
    model: str,
    reasoning_effort: str,
    reason: str,
    runtime: ToolRuntime[RoundContext],
) -> str:
    """Propose a new version of the claim agent's configuration. A handler reviews it
    before it's saved.

    Args:
        instructions: The claim agent's complete instructions
        model: One of the models allowed
        reasoning_effort: A reasoning effort allowed for that model
        reason: Why this change should improve the scores
    """
    saved = improver_api.adopt(runtime.context.round_id, "change")
    return f"Saved as version {saved['version_tried']}. Run the evaluation next."


@tool
def run_evaluation(runtime: ToolRuntime[RoundContext]) -> str:
    """Run the new version once on the evaluation set and twice on the held-out set,
    then keep it or roll it back."""
    return evaluate_version(runtime.context.round_id)


@tool(parse_docstring=True)
def propose_recipe(recipe: str, reason: str, runtime: ToolRuntime[RoundContext]) -> str:
    """Propose a new version of your recipe for improving the claim agent. A handler
    reviews it before it's saved.

    Args:
        recipe: The complete new recipe
        reason: What this round showed, and why the new recipe should lead to
            better changes
    """
    improver_api.adopt(runtime.context.round_id, "recipe")
    return "Saved as your recipe for the next round."


TOOLS = [read_results, propose_change, run_evaluation, propose_recipe]


def evaluate_version(round_id: str) -> str:
    """Evaluate the round's new version three times, then ask for the verdict."""
    round_ = improver_api.get_round(round_id)
    version = round_["version_tried"]
    if version is None or round_["kept"] is not None:
        return "There's no new version to evaluate. Propose a change first."
    settings = harness.run_settings(api.get_configuration_version(version))
    refused = ""
    for progress, eval_set in enumerate(EVALUATIONS, 1):
        improver_api.record_stage(round_id, "evaluating", progress)
        try:
            run = improver_api.create_round_evaluation(round_id, eval_set, settings)
        except api.Refused as refusal:
            refused = f"{refusal} "
            break
        work_evaluation(run["run_id"], round_["settings"]["round_concurrency"])
    verdict = improver_api.give_verdict(round_id)
    outcome = "Kept" if verdict["kept"] else "Rolled back"
    scores = {
        "held_out_before": verdict["held_out_before"],
        "held_out_after": verdict["held_out_after"],
    }
    return (
        f"{refused}{outcome} version {version}: {verdict['why']}.\n"
        f"{json.dumps(scores, indent=2)}"
    )


@before_model(can_jump_to=["end"])
def stop_when_stopped(state: AgentState, runtime: Runtime[RoundContext]) -> dict | None:
    """Make no more model calls once a handler or a restart has stopped the round."""
    if improver_api.get_round(runtime.context.round_id)["stage"] == "stopped":
        return {"jump_to": "end"}
    return None


@after_model
def record_usage(state: AgentState, runtime: Runtime[RoundContext]) -> None:
    """Record each of the improver's model calls with its round, for the limit."""
    reply = state["messages"][-1]
    if isinstance(reply, AIMessage) and reply.usage_metadata:
        call = {
            "model": reply.response_metadata["model_name"],
            "input_tokens": reply.usage_metadata["input_tokens"],
            "output_tokens": reply.usage_metadata["output_tokens"],
        }
        improver_api.record_usage(runtime.context.round_id, call)


@after_model(can_jump_to=["model"])
def only_models_allowed(
    state: AgentState, runtime: Runtime[RoundContext]
) -> dict | None:
    """Send a proposal outside the models allowed back to the improver, before it
    reaches a handler."""
    reply = state["messages"][-1]
    if not isinstance(reply, AIMessage):
        return None
    allowed = {m["model"]: m["reasoning_efforts"] for m in improver_api.list_models()}
    refusals = [
        ToolMessage(
            f"{call['args'].get('model')} at {call['args'].get('reasoning_effort')} "
            "isn't allowed. Choose from the models allowed in read_results.",
            tool_call_id=call["id"],
            name=call["name"],
            status="error",
        )
        for call in reply.tool_calls
        if call["name"] == "propose_change"
        and call["args"].get("reasoning_effort")
        not in allowed.get(call["args"].get("model"), [])
    ]
    if not refusals:
        return None
    return {"messages": refusals, "jump_to": "model"}


@wrap_model_call
def one_tool_call_at_a_time(request: ModelRequest, handler) -> ModelResponse:
    """Ask for one tool call in each reply, so a reply never holds two proposals."""
    settings = {**request.model_settings, "parallel_tool_calls": False}
    return handler(request.override(model_settings=settings))


def build(round_id: str):
    """Build the improver for a round, on its recipe, saving its progress."""
    middleware: list[Middleware] = [
        HumanInTheLoopMiddleware(
            interrupt_on={"propose_change": APPROVAL, "propose_recipe": APPROVAL}
        ),
        only_models_allowed,
        record_usage,
        stop_when_stopped,
        ModelCallLimitMiddleware(thread_limit=CALL_LIMIT),
        one_tool_call_at_a_time,
    ]
    return create_agent(
        model=harness.model(CONFIG),
        tools=TOOLS,
        system_prompt=improver_api.get_instructions(round_id),
        middleware=middleware,
        context_schema=RoundContext,
        checkpointer=checkpoints.saver(),
    )


def stretch(round_: dict, start: InputAgentState | Command) -> None:
    """Work the improver until it pauses for a handler or ends, and record which.

    A round stopped meanwhile is left as it is.
    """
    round_id = round_["round_id"]
    if round_["stage"] == "stopped":
        return
    improver_api.record_stage(round_id, "improving", 0)
    config = tracing.round_config(round_id)
    config["configurable"] = {"thread_id": round_["thread_id"]}
    result = build(round_id).invoke(
        start, config=config, context=RoundContext(round_id)
    )
    interrupts = result.get("__interrupt__")
    if not interrupts:
        if improver_api.get_round(round_id)["stage"] != "stopped":
            improver_api.record_stage(round_id, "finished", 0)
        return
    proposal = interrupts[0].value["action_requests"][0]
    args = proposal["args"]
    if proposal["name"] == "propose_change":
        fields = ("instructions", "model", "reasoning_effort", "reason")
        improver_api.record_change(round_id, {k: args[k] for k in fields})
    else:
        improver_api.record_recipe(
            round_id, {"recipe": args["recipe"], "reason": args["reason"]}
        )


def start_round(round_id: str) -> None:
    """Work a round the app has started: the first evaluations the current version
    needs, then the improver's work up to its first proposal."""
    round_ = improver_api.get_round(round_id)
    needed = improver_api.list_first_evaluations(round_id)
    settings = harness.run_settings(api.get_current_configuration())
    already = len(EVALUATIONS) - len(needed)
    for progress, eval_set in enumerate(needed, already + 1):
        improver_api.record_stage(round_id, "first_evaluations", progress)
        try:
            run = improver_api.create_round_evaluation(round_id, eval_set, settings)
        except api.Refused:
            improver_api.record_stage(round_id, "stopped", 0)
            return
        work_evaluation(run["run_id"], round_["settings"]["round_concurrency"])
    stretch(round_, {"messages": [HumanMessage(START)]})


def review(round_: dict, proposal_id: int) -> dict:
    """A handler's review of one of a round's proposals, as the app recorded it."""
    proposal = next(p for p in round_["proposals"] if p["proposal_id"] == proposal_id)
    if proposal["status"] == "approved":
        return {"type": "approve"}
    return {"type": "reject", "message": proposal["rejection"]}


def carry_on(round_id: str, proposal_id: int) -> None:
    """Carry the improver on with a handler's review, which the app has recorded."""
    round_ = improver_api.get_round(round_id)
    stretch(round_, Command(resume={"decisions": [review(round_, proposal_id)]}))
