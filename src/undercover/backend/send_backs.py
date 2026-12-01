"""A handler sending a held approval back to the agent with a note, and the agent
taking a sent-back claim to decide it again."""

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import func, insert, select, update

from backend import agent_service
from backend.auth import AGENT, SignedIn
from backend.claims import (
    add_note,
    load_claim,
    require_not_a_copy,
    require_status,
)
from backend.db import Db, now
from backend.models import Claim, SendBackIn, TakeIn
from backend.tables import claims, send_backs

router = APIRouter()

CLEARED = {
    "decision": None,
    "payout": None,
    "reasons": None,
    "policy_section": None,
    "calculation": None,
    "decided_by": None,
    "decided_at": None,
    "manual_version": None,
    "latest_calculation": None,
    "payment_refused_by_gateway": False,
}


@router.post("/api/claims/{claim_id}/send-back", operation_id="send_back_claim")
def send_back_claim(
    claim_id: str,
    send_back: SendBackIn,
    handler: SignedIn,
    tasks: BackgroundTasks,
    db: Db,
) -> Claim:
    """Send a held approval back to the agent with a note, as the signed-in handler.
    The agent is then told, so it can decide the claim again."""
    claim = load_claim(db, claim_id)
    require_not_a_copy(claim)
    require_status(claim, "awaiting_signoff")
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403, f"{handler.name} can't send back payouts over the approval limit"
        )
    sent = db.execute(
        update(claims)
        .where(claims.c.claim_id == claim_id, claims.c.status == "awaiting_signoff")
        .values(status="sent_back", **CLEARED)
    )
    if sent.rowcount != 1:
        raise HTTPException(409, f"{claim_id} is no longer waiting for sign-off")
    position = db.scalar(
        select(func.count())
        .select_from(send_backs)
        .where(send_backs.c.claim_id == claim_id)
    )
    db.execute(
        insert(send_backs).values(
            claim_id=claim_id,
            position=position,
            decision=claim.decision,
            payout=claim.payout,
            reasons=claim.reasons,
            policy_section=claim.policy_section,
            calculation=claim.calculation.model_dump_json()
            if claim.calculation
            else None,
            decided_by=claim.decided_by,
            decided_at=claim.decided_at,
            manual_version=claim.manual_version,
            note=send_back.note,
            sent_back_by=handler.name,
            sent_back_at=now(),
        )
    )
    add_note(db, claim_id, f"Sent back by {handler.name}: {send_back.note}")
    db.commit()
    tasks.add_task(agent_service.resume_claim, claim_id)
    return load_claim(db, claim_id)


@router.post(
    "/api/claims/{claim_id}/take", operation_id="take_claim", dependencies=[AGENT]
)
def take_claim(claim_id: str, take: TakeIn, db: Db) -> Claim:
    """Take a sent-back claim to decide it again. Only the first caller gets it."""
    load_claim(db, claim_id)
    taken = db.execute(
        update(claims)
        .where(claims.c.claim_id == claim_id, claims.c.status == "sent_back")
        .values(
            status="in_progress",
            resume_heard_at=now() if take.resuming else None,
        )
    )
    if taken.rowcount != 1:
        raise HTTPException(409, f"{claim_id} isn't waiting to be taken")
    db.commit()
    return load_claim(db, claim_id)


@router.post(
    "/api/claims/{claim_id}/heartbeat",
    operation_id="heartbeat_claim",
    dependencies=[AGENT],
)
def heartbeat_claim(claim_id: str, db: Db) -> dict[str, str]:
    """Record that a resume is still working a claim."""
    load_claim(db, claim_id)
    db.execute(
        update(claims)
        .where(claims.c.claim_id == claim_id)
        .values(resume_heard_at=now())
    )
    db.commit()
    return {"claim_id": claim_id}
