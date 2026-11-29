"""The UnderCover Agent's harness: the model, and running the claim agent on a claim."""

import contextvars
import json
import os
import time
from datetime import UTC, datetime
from threading import Lock
from uuid import uuid4

from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.types import Command
from pydantic import SecretStr

from agent import api, checkpoints, claims, graph, tracing
from agent.tools import ClaimContext

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_URL = "https://openrouter.ai"  # the judge's setting, OPENROUTER_URL
CHECK_MODEL = "openai/gpt-6-luna"
CHECK_EFFORT = "none"
DEFAULT_EFFORT = "default"  # no reasoning effort is sent
STEP_RESULT_LENGTH = 120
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


def model(config: dict) -> ChatOpenAI:
    """Return the model on Groq for a version of the configuration."""
    name, effort = model_settings(config)
    return ChatOpenAI(
        model=name,
        base_url=GROQ_BASE_URL,
        api_key=SecretStr(os.environ["GROQ_API_KEY"]),
        timeout=120,
        max_retries=5,
        reasoning_effort=None if effort == DEFAULT_EFFORT else effort,
    )


def check_model() -> ChatOpenAI:
    """The model of the check for hidden instructions: GPT-6 Luna on OpenRouter with
    no reasoning, or with MODEL_NAME set, that model with no reasoning effort set."""
    free = free_model()
    if free:
        return ChatOpenAI(
            model=free,
            base_url=GROQ_BASE_URL,
            api_key=SecretStr(os.environ["GROQ_API_KEY"]),
            timeout=120,
            max_retries=5,
        )
    return ChatOpenAI(
        model=CHECK_MODEL,
        base_url=f"{os.getenv('OPENROUTER_URL', OPENROUTER_URL)}/api/v1",
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=CHECK_EFFORT,
        timeout=120,
        max_retries=5,
    )


def configuration(run_id: str | None) -> tuple[dict, list[str]]:
    """The version a claim is worked with, its run's or the current one, and the
    tags that find its run and its round in Langfuse."""
    if run_id is None:
        return api.get_current_configuration(), []
    run = api.get_run(run_id)
    tags = [run_id] + ([run["round_id"]] if run["round_id"] else [])
    return api.get_configuration_version(run["config_version"]), tags


def describe(message: AnyMessage) -> list[str]:
    """Describe a message from the claim agent as steps for the dashboard."""
    if isinstance(message, ToolMessage):
        return [f"{message.name} returned: {message.text[:STEP_RESULT_LENGTH]}"]
    if isinstance(message, AIMessage) and message.tool_calls:
        return [
            f"Calling {call['name']}({json.dumps(call['args'])})"
            for call in message.tool_calls
        ]
    return [f"Finished: {message.text}"]


def advance(
    claim_id: str,
    thread_id: str,
    run_id: str | None,
    start: graph.ClaimState | Command | None,
) -> None:
    """Run the claim's graph on its thread from start, recording each step.

    start is the opening for a new thread, a resume after a sign-off, or None to
    carry on from the last saved step. It runs in a fresh context, so a claim worked
    by the dispatcher is its own trace, in its own session, and not a child of the
    dispatch.
    """
    version, tags = configuration(run_id)
    worker = graph.build(
        model(version), check_model(), version["instructions"], checkpoints.saver()
    )
    config = tracing.config(claim_id, thread_id, tags)
    config["configurable"] = {"thread_id": thread_id}

    def steps() -> None:
        for update in worker.stream(
            start,
            config=config,
            context=ClaimContext(claim_id, run_id),
            stream_mode="updates",
            durability="sync",
        ):
            for node, values in update.items():
                if node == "__interrupt__":
                    api.record_step(claim_id, WAITING)
                for message in (values or {}).get("messages", []):
                    for text in describe(message):
                        api.record_step(claim_id, text)

    contextvars.Context().run(steps)


def work(
    claim_id: str,
    thread_id: str,
    run_id: str | None,
    start: graph.ClaimState | Command | None,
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
        advance(claim_id, thread_id, run_id, start)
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


def resume(claim: dict, run_id: str | None) -> str:
    """Pick up a signed-off claim on its thread, pay it, and report in one line."""
    signed_off = Command(resume={"handler_id": claim["signed_off_by"]})
    return work(claim["claim_id"], claim["thread_id"], run_id, signed_off)


def resume_claim(claim_id: str) -> str:
    """Pick up a claim signed off on the dashboard and pay it, outside any run."""
    return resume(api.get_claim(claim_id), None)


def carry_on(claim: dict, run_id: str | None) -> str:
    """Carry on with a claim left in progress, on its own thread, and report."""
    if claim["signed_off_by"] and claim["payment"] is None:
        return resume(claim, run_id)
    claim_id = claim["claim_id"]
    thread_id = claim["thread_id"]
    saved = checkpoints.saver().get_tuple({"configurable": {"thread_id": thread_id}})
    return work(claim_id, thread_id, run_id, None if saved else graph.opening(claim_id))


def recover() -> list[str]:
    """Carry on with claims stopped partway or signed off while the agent was away.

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
    progress, or starts a waiting one on a new thread. An evaluation's copy held for
    a sign-off is finished, so its saved progress is cleared.
    """
    api.add_run_claim(run_id, claim_id)
    claim = api.get_claim(claim_id)
    if claim["status"] == "waiting":
        thread_id = str(uuid4())
        api.start_claim(claim_id, thread_id)
        line = work_claim(claim_id, thread_id, run_id)
    else:
        line = carry_on(claim, run_id)
    worked = api.get_claim(claim_id)
    if claims.finished_copy(worked):
        checkpoints.clear(worked["thread_id"])
    return line
