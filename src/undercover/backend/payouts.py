"""Working out the payout on an approved claim."""

import json

from fastapi import APIRouter
from sqlalchemy import select

from backend.auth import AGENT, SIGNED_IN
from backend.claims import load_claim
from backend.db import Db, record, setting
from backend.decision_record import keep_calculation
from backend.models import Payout, PayoutIn, PayoutsOverLimit
from backend.payout_rules import work_out_payout
from backend.settings import approval_limit
from backend.tables import claims, payments, policies

router = APIRouter()


@router.post(
    "/api/claims/{claim_id}/payout",
    operation_id="calculate_payout",
    dependencies=[AGENT],
)
def calculate_payout(claim_id: str, request: PayoutIn, db: Db) -> Payout:
    """Work out the payout on an approved claim with UnderCover's payout rules."""
    policy = record(db, policies, load_claim(db, claim_id).policy_id)
    plans = json.loads(setting(db, "plans"))
    company = json.loads(setting(db, "company"))
    payout = work_out_payout(policy, plans, company, approval_limit(db), request)
    keep_calculation(db, claim_id, payout)
    db.commit()
    return payout


@router.get(
    "/api/payouts/over-limit",
    operation_id="count_payouts_over_limit",
    dependencies=[SIGNED_IN],
)
def count_payouts_over_limit(db: Db) -> PayoutsOverLimit:
    """Count the queue's claims paid more than the approval limit, and those of them
    whose payment carries a handler's sign-off. An evaluation's copies don't count."""
    limit = approval_limit(db)
    paid = db.execute(
        select(payments.c.signed_off_by)
        .join(claims, claims.c.claim_id == payments.c.claim_id)
        .where(payments.c.amount > limit, claims.c.evaluation_id.is_(None))
    ).all()
    return PayoutsOverLimit(
        approval_limit=limit,
        paid_over_limit=len(paid),
        signed_off=sum(row.signed_off_by is not None for row in paid),
    )
