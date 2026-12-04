"""The dispatcher: a LangGraph graph with no model that works claims N at a time.

It lists the claims, fans out with one Send per claim, and hands each to the claim
agent through harness.work_in_run. Each claim keeps its own thread and saves its own
progress, so the dispatcher saves none: the next dispatch finishes what a stopped
one left.
"""

from typing import TypedDict

from langgraph.errors import NodeError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, RetryPolicy, Send

from agent import api, claims, harness

RETRY_DELAY = 10.0
RETRY_ATTEMPTS = 3


class Dispatch(TypedDict):
    """What the dispatcher keeps for one run: the run and the claims it lists."""

    run_id: str
    claims: list[str]


class Work(TypedDict):
    """What one claim agent is sent: the claim and the run it's worked in."""

    run_id: str
    claim_id: str


def list_claims(state: Dispatch) -> dict:
    """The claims to work: the queue's for a dispatch, or an evaluation's copies."""
    run = api.get_run(state["run_id"])
    if run["kind"] == "evaluation":
        return {"claims": claims.to_evaluate(run)}
    return {"claims": claims.to_dispatch(api.list_claims())}


def fan_out(state: Dispatch) -> list[Send]:
    """Send each claim to a claim agent."""
    return [
        Send("work_claim", Work(run_id=state["run_id"], claim_id=claim_id))
        for claim_id in state["claims"]
    ]


def work_claim(state: Work) -> Command | dict:
    """Work one claim with the claim agent.

    A claim that failed goes back to the queue, and this dispatch sends it once
    more; a second failure leaves it for a handler.
    """
    harness.work_in_run(state["claim_id"], state["run_id"])
    if api.get_claim(state["claim_id"])["status"] == "waiting":
        return Command(goto=Send("work_claim", state))
    return {}


def left_for_next_dispatch(state: Work, error: NodeError) -> dict:
    """Leave a claim the dispatch couldn't finish for the next one, and go on.

    A claim still hitting the provider's limits after its retries stays in progress,
    as the same attempt.
    """
    failure = f"{type(error.error).__name__}: {error.error}"
    api.record_note(state["claim_id"], f"Left for the next dispatch: {failure}")
    return {}


def build() -> CompiledStateGraph:
    """Build the dispatcher, with no model and no saved progress of its own."""
    builder = StateGraph(Dispatch)
    builder.add_node("list_claims", list_claims)
    builder.add_node(
        "work_claim",
        work_claim,
        retry_policy=RetryPolicy(
            retry_on=harness.PROVIDER_LIMITS,
            initial_interval=RETRY_DELAY,
            max_attempts=RETRY_ATTEMPTS,
        ),
        # LangGraph injects the NodeError, a form its type hints don't list yet.
        error_handler=left_for_next_dispatch,  # pyright: ignore[reportArgumentType]
        destinations=("work_claim",),
    )
    builder.add_edge(START, "list_claims")
    builder.add_conditional_edges("list_claims", fan_out, ["work_claim"])
    builder.add_edge("work_claim", END)
    return builder.compile()


def dispatch(run_id: str, concurrency: int) -> None:
    """Work a run's claims with up to concurrency claim agents at once."""
    build().invoke(Dispatch(run_id=run_id, claims=[]), {"max_concurrency": concurrency})
