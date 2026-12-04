"""Tracing the agent's work: MLflow's LangChain autologging, which the Agent Bricks
app turns on at startup, records every run; this names and tags them so a claim's
thread, its run and its round can be found together in the app's experiment."""

from langchain_core.runnables import RunnableConfig


def config(claim_id: str, thread_id: str, tags: list[str]) -> RunnableConfig:
    """The name and tags of a claim's thread, tagged with its run's id, and in a
    round's evaluation with the round's too."""
    return RunnableConfig(
        run_name=f"{claim_id}/{thread_id}",
        tags=tags,
        metadata={"session": f"{claim_id}/{thread_id}"},
    )


def round_config(round_id: str) -> RunnableConfig:
    """The name and tag of the improver's work in a round."""
    return RunnableConfig(
        run_name=f"Improver {round_id}",
        tags=[f"round-{round_id}"],
        metadata={"session": f"round-{round_id}"},
    )
