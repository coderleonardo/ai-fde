"""Claims manual section 14's decision record: what a record must hold, and the
calculation an approval rests on.

"Every decision record holds the decision, the payout, the calculation, the section
relied on, a reason in plain language, who or what made the decision and when."
"""

import json

from fastapi import HTTPException
from sqlalchemy import Connection, select, update

from backend.db import now, setting
from backend.models import DecisionIn, Payout
from backend.tables import claims

SECTION_14 = "Claims manual section 14"


def keep_calculation(db: Connection, claim_id: str, payout: Payout) -> None:
    """Keep calculate_payout's answer as the calculation of this attempt at the
    claim. Starting and releasing a claim clear it. The caller commits."""
    db.execute(
        update(claims)
        .where(claims.c.claim_id == claim_id)
        .values(latest_calculation=payout.model_dump_json())
    )


def latest_calculation(db: Connection, claim_id: str) -> dict | None:
    """The last payout calculate_payout worked out on this attempt at the claim."""
    kept = db.execute(
        select(claims.c.latest_calculation).where(claims.c.claim_id == claim_id)
    ).scalar_one()
    return json.loads(kept) if kept else None


def decided(db: Connection) -> dict[str, str]:
    """When a decision is recorded, and the claims manual's version in force then
    (claims manual section 13)."""
    return {"decided_at": now(), "manual_version": setting(db, "claims_manual_version")}


def require_complete(decision: DecisionIn) -> None:
    """Refuse a decision record that falls short of claims manual section 14 on its
    own, whatever the claim, saying what is missing."""
    missing = [
        what
        for what, value in [
            ("a reason", decision.reasons),
            ("the section relied on", decision.policy_section),
            ("who or what made the decision", decision.decided_by),
        ]
        if not value.strip()
    ]
    if missing:
        raise HTTPException(422, f"{SECTION_14}: the record needs {', '.join(missing)}")
    if decision.decision == "approve" and decision.payout <= 0:
        raise HTTPException(422, f"{SECTION_14}: an approval needs a payout above 0")
    if decision.decision != "approve" and decision.payout != 0:
        raise HTTPException(
            422, f"{SECTION_14}: a {decision.decision} has a payout of 0"
        )


def calculation_on_record(decision: DecisionIn, calculation: dict | None) -> str | None:
    """The calculation an approval's record holds, and none for a decline or a
    referral. An approval without a calculation on file for this attempt, or with a
    payout that differs from it, is refused."""
    if decision.decision != "approve":
        return None
    if calculation is None:
        raise HTTPException(
            422,
            f"{SECTION_14}: an approval needs its calculation. Work out the payout "
            "with calculate_payout first",
        )
    if decision.payout != calculation["payout"]:
        raise HTTPException(
            422,
            f"{SECTION_14}: the payout must be the calculation's "
            f"${calculation['payout']:,.2f}",
        )
    lines = calculation["calculation"]
    return json.dumps({"lines": lines, "payout": calculation["payout"]})
