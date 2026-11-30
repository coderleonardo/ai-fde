"""Working out the payout on an approved claim."""

import json

from fastapi import APIRouter

from backend.auth import AGENT
from backend.claims import load_claim
from backend.db import Db, record, setting
from backend.decision_record import keep_calculation
from backend.models import Payout, PayoutIn
from backend.payout_rules import work_out_payout
from backend.settings import approval_limit
from backend.tables import policies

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
