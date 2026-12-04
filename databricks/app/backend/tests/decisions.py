"""Recording decisions in the tests as claims manual section 14 asks: with who made
the decision, and, for an approval, a calculation on file that matches its payout.

The backend's tests write the calculation straight into the claim, as calculate_payout
keeps it, so each test keeps its own payouts.
"""

import json

from fastapi.testclient import TestClient
from sqlalchemy import update

from backend.db import engine
from backend.tables import claims

MAKER = "UnderCover Agent, configuration version 1"


def keep_calculation(claim_id: str, payout: float) -> None:
    """Keep a calculation of the payout on the claim's current attempt."""
    calculation = {
        "calculation": [{"step": "Covered expenses", "amount": payout}],
        "payout": payout,
        "needs_sign_off": False,
    }
    with engine().begin() as db:
        db.execute(
            update(claims)
            .where(claims.c.claim_id == claim_id)
            .values(latest_calculation=json.dumps(calculation))
        )


def decide(  # noqa: PLR0913, PLR0917  a decision record has these fields
    client: TestClient,
    claim_id: str,
    decision: str,
    payout: float,
    reasons: str = "The reasons.",
    section: str = "3. Trip Delay",
):
    """Record a decision, with a matching calculation first for an approval."""
    if decision == "approve":
        keep_calculation(claim_id, payout)
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reasons": reasons,
            "policy_section": section,
            "decided_by": MAKER,
        },
    )
