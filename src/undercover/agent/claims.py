"""UnderCover's rules around a claim: which claims a run works, and how it ends."""

from agent import api


def settle(claim_id: str, error: str) -> str:
    """Leave a worked claim safe, and describe its outcome in one line.

    A claim without a decision is released with the error: back to the queue, or
    left for a handler.
    """
    claim = api.get_claim(claim_id)
    if claim["decision"] is None:
        claim = api.release_claim(claim_id, error)
        if claim["status"] == "waiting":
            return f"{claim_id}: failed and back in the queue to try again."
        return f"{claim_id}: left for a handler. {claim['reasons']}"
    line = f"{claim_id}: {claim['decision']}, ${claim['payout']:,.2f}"
    if claim["status"] == "awaiting_signoff":
        return f"{line}, waiting for a handler's sign-off."
    if claim["payment"] is not None:
        return f"{line}, paid."
    return f"{line}."


def finished_copy(claim: dict) -> bool:
    """Whether an evaluation's copy is held for a sign-off it can never have.

    Nobody signs off a copy, so an approval held for one counts as finished.
    """
    return claim["evaluation_id"] is not None and claim["status"] == "awaiting_signoff"


def to_dispatch(summaries: list[dict]) -> list[str]:
    """The claims a dispatch works: every one in progress or waiting, oldest first.

    A claim waiting for a sign-off is left for the handler.
    """
    chosen = [s for s in summaries if s["status"] in ("in_progress", "waiting")]
    return [
        s["claim_id"]
        for s in sorted(chosen, key=lambda s: (s["submitted_on"], s["claim_id"]))
    ]


def to_evaluate(run: dict) -> list[str]:
    """The copies an evaluation works: those still waiting."""
    return [c["claim_id"] for c in run["claims"] if c["status"] == "waiting"]
