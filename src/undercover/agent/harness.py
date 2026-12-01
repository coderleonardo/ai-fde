"""The UnderCover Agent's harness: the model, and running the claim agent on a claim."""

import contextvars
import os
import time
from datetime import UTC, datetime
from threading import Lock
from typing import NamedTuple
from uuid import uuid4

from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_core.messages import AIMessage, AnyMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langgraph.types import Command
from pydantic import SecretStr

from agent import api, checkpoints, claims, graph, memory, routes, tracing
from agent.heartbeat import heartbeat
from agent.tools import ClaimContext

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_URL = "https://openrouter.ai"  # the judge's setting, OPENROUTER_URL
CHECK_MODEL = "openai/gpt-6-luna"
CHECK_EFFORT = "none"
DEFAULT_EFFORT = "default"  # no reasoning effort is sent
WAITING = "Waiting for a handler's sign-off"
# A provider's limits: the dispatcher waits these out and carries the claim on.
PROVIDER_LIMITS = (ModelRateLimitError, ModelTimeoutError)

working: set[str] = set()
working_lock = Lock()


def free_model() -> str | None:
    """The one model everything runs on when MODEL_NAME is set, as on the free route."""
    return os.getenv("MODEL_NAME")


def model_settings(config: dict) -> tuple[str, str]:
    """The model and reasoning effort a version runs on: its own, or with MODEL_NAME
    set, that model at the default effort."""
    free = free_model()
    if free:
        return free, DEFAULT_EFFORT
    return config["model"], config["reasoning_effort"]


def run_settings(config: dict) -> dict:
    """What a run records about the version it works with."""
    name, effort = model_settings(config)
    return {
        "config_version": config["version"],
        "model": name,
        "reasoning_effort": effort,
    }


def on_groq(name: str, effort: str | None) -> ChatOpenAI:
    """A model on Groq, with no reasoning effort sent when effort is None."""
    return ChatOpenAI(
        model=name,
        base_url=GROQ_BASE_URL,
        api_key=SecretStr(os.environ["GROQ_API_KEY"]),
        timeout=120,
        max_retries=5,
        reasoning_effort=effort,
    )


def model(config: dict) -> ChatOpenAI:
    """Return the model on Groq for a version of the configuration."""
    name, effort = model_settings(config)
    return on_groq(name, None if effort == DEFAULT_EFFORT else effort)


def check_model() -> ChatOpenAI:
    """The model of the check for hidden instructions: GPT-6 Luna on OpenRouter with
    no reasoning, or with MODEL_NAME set, that model with no reasoning effort set."""
    free = free_model()
    if free:
        return on_groq(free, None)
    return ChatOpenAI(
        model=CHECK_MODEL,
        base_url=f"{os.getenv('OPENROUTER_URL', OPENROUTER_URL)}/api/v1",
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=CHECK_EFFORT,
        timeout=120,
        max_retries=5,
    )


def configuration(run_id: str | None) -> tuple[dict, list[str], bool]:
    """The version a claim is worked with, its run's or the current one, the tags
    that find its run and its round in Langfuse, and whether the run is an
    evaluation, which works without memory so its scores never depend on it."""
    if run_id is None:
        return api.get_current_configuration(), [], False
    run = api.get_run(run_id)
    tags = [run_id] + ([run["round_id"]] if run["round_id"] else [])
    version = api.get_configuration_version(run["config_version"])
    return version, tags, run["kind"] == "evaluation"


def describe(message: AnyMessage) -> str | None:
    """The model's final line as a step. The tools node records the tool calls."""
    if isinstance(message, AIMessage) and not message.tool_calls:
        return f"Finished: {message.text}"
    return None


class ClaimWorker(NamedTuple):
    """A claim graph built for a run, with its version and its tags in Langfuse."""

    graph: graph.ClaimGraph
    version: dict
    tags: list[str]


class NotPaused(Exception):
    """A claim has no handler's answer for its paused thread to resume with."""


def claim_worker(run_id: str | None) -> ClaimWorker:
    """Build the claim graph for a run, or for the current version outside any run."""
    version, tags, evaluation = configuration(run_id)
    worker = graph.build(
        model(version),
        check_model(),
        version["instructions"],
        checkpoints.saver(),
        None if evaluation else memory.store(),
    )
    return ClaimWorker(worker, version, tags)


def thread_config(thread_id: str) -> RunnableConfig:
    return RunnableConfig(configurable={"thread_id": thread_id})


def paused(worker: ClaimWorker, thread_id: str) -> bool:
    """Whether a claim's thread has an interrupt waiting for a handler's answer."""
    return bool(worker.graph.get_state(thread_config(thread_id)).interrupts)


def carrying_on(
    worker: ClaimWorker, claim_id: str, thread_id: str
) -> graph.ClaimState | Command | None:
    """Where a claim in progress carries on: a resume with the handler's answer if
    it's paused, its last saved step, or the opening when nothing was saved."""
    if paused(worker, thread_id):
        return Command(resume=True)
    if checkpoints.saver().get_tuple(thread_config(thread_id)):
        return None
    return graph.opening(claim_id)


def advance(
    claim_id: str,
    thread_id: str,
    run_id: str | None,
    start: graph.ClaimState | Command | None,
    worker: ClaimWorker,
) -> None:
    """Run the claim's graph on its thread from start, recording each step.

    start is the opening for a new thread, a resume with a handler's answer, or None
    to carry on as carrying_on says. It runs in a fresh context, so a claim worked by
    the dispatcher is its own trace, in its own session, and not a child of the
    dispatch.
    """
    if start is None:
        start = carrying_on(worker, claim_id, thread_id)
    config = tracing.config(claim_id, thread_id, worker.tags)
    config["configurable"] = {"thread_id": thread_id}
    claim = api.get_claim(claim_id)
    context = ClaimContext(
        claim_id,
        run_id,
        claim["policy_id"],
        claim["customer_id"],
        claims.maker(worker.version["version"]),
        routes.current(),
    )

    def steps() -> None:
        for update in worker.graph.stream(
            start,
            config=config,
            context=context,
            stream_mode="updates",
            durability="sync",
        ):
            for node, values in update.items():
                if node == "__interrupt__":
                    api.record_note(claim_id, WAITING)
                for message in (values or {}).get("messages", []):
                    text = describe(message)
                    if text:
                        api.record_note(claim_id, text)

    contextvars.Context().run(steps)


def work(
    claim_id: str,
    thread_id: str,
    run_id: str | None,
    start: graph.ClaimState | Command | None,
    worker: ClaimWorker | None = None,
) -> str:
    """Work a claim in progress and report in one line.

    A claim this process is already working is left alone. A failure leaves the
    claim safe; a provider's limits are let through unsettled, so the dispatcher can
    carry the claim on as the same attempt. A stop (Ctrl-C, a restart) is not a
    failure: it leaves the claim in progress for the next run. The time spent is
    recorded with the run; a pass ends when the claim waits for a sign-off, so the
    wait is never counted.
    """
    with working_lock:
        if claim_id in working:
            return f"{claim_id}: already being worked."
        working.add(claim_id)
    error = "The worker finished without recording a decision"
    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    began = time.monotonic()
    try:
        advance(claim_id, thread_id, run_id, start, worker or claim_worker(run_id))
    except PROVIDER_LIMITS:
        raise
    except Exception as failure:  # noqa: BLE001  any failure must leave the claim safe
        error = f"{type(failure).__name__}: {failure}"
    finally:
        with working_lock:
            working.discard(claim_id)
        api.record_work(claim_id, run_id, started_at, time.monotonic() - began)
    return claims.settle(claim_id, error)


def work_claim(claim_id: str, thread_id: str, run_id: str | None) -> str:
    """Work a claim just started on a new thread, and report in one line."""
    return work(claim_id, thread_id, run_id, graph.opening(claim_id))


def take_paused(claim_id: str) -> tuple[dict, ClaimWorker]:
    """Take a paused claim with a handler's answer on record, and build the graph to
    resume it on, the current version's; or raise NotPaused with the reason.

    A sent-back claim is taken through the app, which lets only the first caller
    have it."""
    claim = api.get_claim(claim_id)
    sent_back = claim["status"] == "sent_back"
    if claim["signed_off_by"] is None and not sent_back:
        raise NotPaused(f"{claim_id} has no handler's answer to resume with")
    worker = claim_worker(None)
    if not paused(worker, claim["thread_id"]):
        raise NotPaused(f"{claim_id} isn't paused for a handler's answer")
    if sent_back:
        try:
            api.take_claim(claim_id, resuming=True)
        except api.Refused as refused:
            raise NotPaused(str(refused)) from refused
    return claim, worker


def resume(claim: dict, worker: ClaimWorker) -> str:
    """Resume a claim taken with take_paused, outside any run, telling the app every
    minute that the resume holds it, and report in one line."""
    claim_id = claim["claim_id"]
    with heartbeat(lambda: api.heartbeat_claim(claim_id)):
        return work(claim_id, claim["thread_id"], None, Command(resume=True), worker)


def resume_claim(claim_id: str) -> str:
    """Take a paused claim and resume it with the handler's answer, and report in one
    line. Raises NotPaused for a claim it can't resume."""
    return resume(*take_paused(claim_id))


def carry_on(claim: dict, run_id: str | None) -> str:
    """Carry on with a claim in progress on its own thread, and report."""
    return work(claim["claim_id"], claim["thread_id"], run_id, None)


def recover() -> list[str]:
    """Carry on with claims stopped partway.

    Claims this process is working now are left alone.
    """
    with working_lock:
        busy = set(working)
    return [
        carry_on(api.get_claim(summary["claim_id"]), None)
        for summary in api.list_claims()
        if summary["status"] == "in_progress" and summary["claim_id"] not in busy
    ]


def run_claim(claim_id: str, thread_id: str) -> str:
    """Run the agent on one named claim, after any claim it left, in one line."""
    recover()
    api.start_claim(claim_id, thread_id)
    return work_claim(claim_id, thread_id, None)


def work_in_run(claim_id: str, run_id: str) -> str:
    """Work one claim for a dispatch or evaluation, and report in one line.

    The dispatcher's only way into the claim agent: it carries on a claim in
    progress or sent back, or starts a waiting one on a new thread.
    """
    api.add_run_claim(run_id, claim_id)
    claim = api.get_claim(claim_id)
    if claim["status"] == "sent_back":
        try:
            claim = api.take_claim(claim_id, resuming=False)
        except api.Refused:
            return f"{claim_id}: already taken."
    if claim["status"] == "waiting":
        thread_id = str(uuid4())
        api.start_claim(claim_id, thread_id)
        return work_claim(claim_id, thread_id, run_id)
    return carry_on(claim, run_id)
