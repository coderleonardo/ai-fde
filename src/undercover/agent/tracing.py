"""Tracing the agent's work on each claim in Langfuse."""

import os

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables import RunnableConfig
from langfuse import get_client
from langfuse.langchain import CallbackHandler

KEYS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")


def enabled() -> bool:
    """Whether the Langfuse keys are in the environment."""
    return all(os.getenv(key) for key in KEYS)


def callbacks() -> list[BaseCallbackHandler]:
    return [CallbackHandler()] if enabled() else []


def config(claim_id: str, thread_id: str, tags: list[str]) -> RunnableConfig:
    """The callbacks and metadata that put a claim's thread in a Langfuse session.

    A claim worked in a run is tagged with the run's id, and in a round's evaluation
    with the round's too, so they can be found together.
    """
    metadata: dict = {"langfuse_session_id": f"{claim_id}/{thread_id}"}
    if tags:
        metadata["langfuse_tags"] = tags
    return RunnableConfig(callbacks=callbacks(), metadata=metadata)


def round_config(round_id: str) -> RunnableConfig:
    """The callbacks and metadata that put the improver's work in a round's session."""
    return RunnableConfig(
        callbacks=callbacks(),
        metadata={"langfuse_session_id": f"round-{round_id}"},
        run_name=f"Improver {round_id}",
    )


def flush() -> None:
    """Send any traces still waiting to Langfuse."""
    if enabled():
        get_client().flush()
