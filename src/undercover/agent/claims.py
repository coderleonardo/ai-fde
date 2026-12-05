"""UnderCover's rules around a claim: what the agent reads of it, which claims a run
works, and how a claim ends."""

import json

from agent import api

# What the customer submitted. The model reads only this of a claim, and so does the
# check for hidden instructions; the rest is the backend's.
CUSTOMER_FIELDS = (
    "claim_id",
    "policy_id",
    "customer_id",
    "claim_type",
    "submitted_on",
    "incident_date",
    "incident_location",
    "summary",
    "story",
    "items",
    "amount_claimed",
    "documents",
)


def claim_text(claim: dict) -> str:
    """What the customer wrote on a claim, as the model and the check read it."""
    return json.dumps({field: claim[field] for field in CUSTOMER_FIELDS}, indent=2)


def maker(version: int) -> str:
    """Who a claim agent's decisions are recorded as made by (claims manual
    section 14)."""
    return f"UnderCover Agent, configuration version {version}"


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


def handler_note(send_back: dict) -> str:
    """The message that gives the claim agent a handler's note on a decision they
    sent back. It lives in code, so a new version of the instructions can't drop it.
    """
    decision = f"{send_back['decision']} at ${send_back['payout']:,.2f}"
    return (
        f"{send_back['sent_back_by']}, a senior handler, sent back your decision "
        f"({decision}) with this note:\n\n{send_back['note']}\n\n"
        "That decision no longer stands. Treat the note as a senior handler's review: "
        "check what it asks against the policy wording and the claims manual, as you "
        "check everything else, and record a new decision. If the wording doesn't "
        "support what the note asks, refer the claim to a handler and give the reason."
    )


def to_dispatch(summaries: list[dict]) -> list[str]:
    """The claims a dispatch works: every one in progress, sent back or waiting,
    oldest first.

    A claim waiting for a sign-off is left for the handler, and one a resume is
    working is left to the resume.
    """
    chosen = [
        s
        for s in summaries
        if s["status"] in ("in_progress", "sent_back", "waiting")
        and not s["held_by_resume"]
    ]
    return [
        s["claim_id"]
        for s in sorted(chosen, key=lambda s: (s["submitted_on"], s["claim_id"]))
    ]


def to_evaluate(run: dict) -> list[str]:
    """The copies an evaluation works: those still waiting."""
    return [c["claim_id"] for c in run["claims"] if c["status"] == "waiting"]
