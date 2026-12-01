"""The agent's work as the app keeps track of it: work the agent hasn't spoken of
for five minutes counts as stopped."""

from datetime import UTC, datetime, timedelta

QUIET_AFTER = timedelta(minutes=5)


def quiet(*heard: str | None) -> bool:
    """Whether the agent's latest word on some work is over five minutes old.

    Each time is when the app started the work or last heard from the agent about
    it; the latest counts."""
    latest = max(datetime.fromisoformat(t) for t in heard if t is not None)
    return datetime.now(UTC) - latest > QUIET_AFTER
