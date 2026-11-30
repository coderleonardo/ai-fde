"""A claim's lifecycle: from waiting, through the agent's work, to decided and paid."""

import json

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import Connection, insert, select, update

from backend import agent_service
from backend.auth import AGENT, AGENT_OR_HANDLER, SIGNED_IN, SignedIn
from backend.db import Db, now, setting
from backend.models import (
    Claim,
    ClaimSummary,
    DecisionIn,
    Payment,
    PaymentIn,
    Read,
    ReleaseIn,
    StartIn,
    Status,
    Step,
    StepIn,
)
from backend.settings import approval_limit
from backend.tables import claims, customers, payments, reads, steps

router = APIRouter()

MAX_FAILURES = 2
PLATFORM = "UnderCover claims platform"
SECTION_14 = "Claims manual section 14"


def load_claim(db: Connection, claim_id: str) -> Claim:
    """Read a claim with its payment, or raise a 404."""
    row = db.execute(select(claims).where(claims.c.claim_id == claim_id)).first()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    paid = db.execute(
        select(
            payments.c.amount,
            payments.c.paid_at,
            payments.c.signed_off_by,
            payments.c.signed_off_at,
        ).where(payments.c.claim_id == claim_id)
    ).first()
    return Claim(
        **{
            **row._asdict(),
            "items": json.loads(row.items),
            "documents": json.loads(row.documents),
            "calculation": json.loads(row.calculation) if row.calculation else None,
        },
        payment=Payment(**paid._asdict()) if paid else None,
    )


def set_claim(db: Connection, claim_id: str, **values: object) -> None:
    """Change some of a claim's columns."""
    db.execute(update(claims).where(claims.c.claim_id == claim_id).values(**values))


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


def require_status(claim: Claim, status: Status) -> None:
    """Raise a 409 unless the claim is in the given state."""
    if claim.status != status:
        raise HTTPException(409, f"{claim.claim_id} is {claim.status}, not {status}")


def require_not_a_copy(claim: Claim) -> None:
    """Raise a 409 for an evaluation's copy, which only its evaluation works."""
    if claim.evaluation_id is not None:
        raise HTTPException(409, f"{claim.claim_id} is a copy in an evaluation")


def add_step(db: Connection, claim_id: str, text: str) -> Step:
    """Add a step to a claim's record."""
    at = now()
    step_id = db.execute(
        insert(steps)
        .values(claim_id=claim_id, at=at, text=text)
        .returning(steps.c.step_id)
    ).scalar_one()
    return Step(step_id=step_id, at=at, text=text)


def pay(db: Connection, claim: Claim) -> None:
    """Record the payment of an approved claim's payout, with any sign-off, and decide
    it. The caller commits."""
    db.execute(
        insert(payments).values(
            claim_id=claim.claim_id,
            amount=claim.payout,
            paid_at=now(),
            signed_off_by=claim.signed_off_by,
            signed_off_at=claim.signed_off_at,
        )
    )
    set_claim(db, claim.claim_id, status="decided")


def start(db: Connection, claim_id: str, thread_id: str) -> Claim:
    """Mark a waiting claim as in progress on the agent's thread, or raise a 409."""
    require_status(load_claim(db, claim_id), "waiting")
    set_claim(
        db,
        claim_id,
        status="in_progress",
        thread_id=thread_id,
        latest_calculation=None,
    )
    db.commit()
    return load_claim(db, claim_id)


@router.get("/api/claims", operation_id="list_claims", dependencies=[AGENT_OR_HANDLER])
def list_claims(db: Db) -> list[ClaimSummary]:
    """List the claims queue with where each claim stands, without any copies."""
    rows = db.execute(
        select(claims, customers.c.data.label("customer"))
        .join(customers, claims.c.customer_id == customers.c.customer_id)
        .where(claims.c.evaluation_id.is_(None))
        .order_by(claims.c.claim_id)
    ).all()
    return [
        ClaimSummary(**row._asdict(), customer_name=json.loads(row.customer)["name"])
        for row in rows
    ]


@router.get(
    "/api/claims/{claim_id}", operation_id="get_claim", dependencies=[AGENT_OR_HANDLER]
)
def get_claim(claim_id: str, db: Db) -> Claim:
    """Read one claim in full, with its decision and payment."""
    return load_claim(db, claim_id)


@router.get(
    "/api/claims/{claim_id}/steps", operation_id="list_steps", dependencies=[SIGNED_IN]
)
def list_steps(claim_id: str, db: Db) -> list[Step]:
    """List the agent's steps on a claim, in order."""
    load_claim(db, claim_id)
    rows = db.execute(
        select(steps.c.step_id, steps.c.at, steps.c.text)
        .where(steps.c.claim_id == claim_id)
        .order_by(steps.c.step_id)
    ).all()
    return [Step(**row._asdict()) for row in rows]


@router.post(
    "/api/claims/{claim_id}/start", operation_id="start_claim", dependencies=[AGENT]
)
def start_claim(claim_id: str, start_in: StartIn, db: Db) -> Claim:
    """Mark a waiting claim as in progress, on the agent's thread."""
    return start(db, claim_id, start_in.thread_id)


@router.post(
    "/api/claims/{claim_id}/release", operation_id="release_claim", dependencies=[AGENT]
)
def release_claim(claim_id: str, release: ReleaseIn, db: Db) -> Claim:
    """Return a failed claim to the queue, or leave it for a handler after two."""
    claim = load_claim(db, claim_id)
    require_status(claim, "in_progress")
    if claim.decision is not None:
        raise HTTPException(409, f"{claim_id} already has a decision")
    failures = claim.failures + 1
    add_step(
        db, claim_id, f"Failed (try {failures} of {MAX_FAILURES}): {release.error}"
    )
    if failures < MAX_FAILURES:
        set_claim(
            db, claim_id, status="waiting", failures=failures, latest_calculation=None
        )
    else:
        reasons = (
            f"The agent could not decide this claim after {MAX_FAILURES} tries "
            f"(last error: {release.error}). A handler needs to decide it."
        )
        set_claim(
            db,
            claim_id,
            status="decided",
            decision="refer",
            payout=0,
            reasons=reasons,
            policy_section="Not decided by the agent",
            failures=failures,
            decided_by=PLATFORM,
            **decided(db),
        )
    db.commit()
    return load_claim(db, claim_id)


@router.get(
    "/api/claims/{claim_id}/reads", operation_id="list_reads", dependencies=[SIGNED_IN]
)
def list_reads(claim_id: str, db: Db) -> list[Read]:
    """List the sections of the wording and the manual read on a claim, in order."""
    load_claim(db, claim_id)
    rows = db.execute(
        select(reads.c.document, reads.c.number, reads.c.title, reads.c.at)
        .where(reads.c.claim_id == claim_id)
        .order_by(reads.c.read_id)
    ).all()
    return [Read(**row._asdict()) for row in rows]


@router.post(
    "/api/claims/{claim_id}/steps", operation_id="record_step", dependencies=[AGENT]
)
def record_step(claim_id: str, step: StepIn, db: Db) -> Step:
    """Add a step to the agent's record of its work on a claim."""
    load_claim(db, claim_id)
    recorded = add_step(db, claim_id, step.text)
    db.commit()
    return recorded


@router.post(
    "/api/claims/{claim_id}/decision",
    operation_id="record_decision",
    dependencies=[AGENT],
)
def record_decision(claim_id: str, decision: DecisionIn, db: Db) -> Claim:
    """Record a complete decision on a claim in progress. A repeat counts as done."""
    require_complete(decision)
    claim = load_claim(db, claim_id)
    if (claim.decision, claim.payout) == (decision.decision, decision.payout):
        return claim
    require_status(claim, "in_progress")
    if claim.decision is not None:
        raise HTTPException(409, f"{claim_id} already has a decision")
    calculation = calculation_on_record(decision, latest_calculation(db, claim_id))
    status = "decided"
    if decision.decision == "approve":
        over = decision.payout > approval_limit(db)
        status = "awaiting_signoff" if over else "in_progress"
    set_claim(
        db,
        claim_id,
        status=status,
        **decision.model_dump(),
        calculation=calculation,
        **decided(db),
    )
    db.commit()
    return load_claim(db, claim_id)


@router.post(
    "/api/claims/{claim_id}/pay", operation_id="pay_claim", dependencies=[AGENT]
)
def pay_claim(claim_id: str, payment: PaymentIn, db: Db) -> Claim:
    """Pay an approved claim the approved amount. A repeat of it counts as done."""
    limit = approval_limit(db)
    if payment.amount > limit:
        raise HTTPException(
            403,
            f"Payments over the approval limit of ${limit:,.2f} are paid on a "
            "handler's sign-off",
        )
    claim = load_claim(db, claim_id)
    if claim.payment is not None and claim.payment.amount == payment.amount:
        return claim
    if claim.decision != "approve" or claim.payment is not None:
        raise HTTPException(409, f"{claim_id} is not an approved, unpaid claim")
    if payment.amount != claim.payout:
        raise HTTPException(422, f"The approved payout is {claim.payout}")
    pay(db, claim)
    db.commit()
    return load_claim(db, claim_id)


@router.post(
    "/api/claims/{claim_id}/hold", operation_id="hold_payment", dependencies=[AGENT]
)
def hold_payment(claim_id: str, db: Db) -> Claim:
    """Hold an approved, unpaid claim for a handler's sign-off, after the Gateway
    refused its payment."""
    claim = load_claim(db, claim_id)
    require_status(claim, "in_progress")
    if claim.decision != "approve" or claim.payment is not None:
        raise HTTPException(409, f"{claim_id} is not an approved, unpaid claim")
    set_claim(db, claim_id, status="awaiting_signoff", payment_refused_by_gateway=True)
    db.commit()
    return load_claim(db, claim_id)


@router.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(
    claim_id: str, handler: SignedIn, tasks: BackgroundTasks, db: Db
) -> Claim:
    """Sign off and pay an approved claim over the approval limit, as the signed-in
    handler. The agent is then told, so it can finish its work on the claim."""
    claim = load_claim(db, claim_id)
    require_not_a_copy(claim)
    require_status(claim, "awaiting_signoff")
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403, f"{handler.name} can't sign off payouts over the approval limit"
        )
    set_claim(db, claim_id, signed_off_by=handler.handler_id, signed_off_at=now())
    pay(db, load_claim(db, claim_id))
    add_step(
        db, claim_id, f"Signed off by {handler.name} and paid ${claim.payout:,.2f}"
    )
    db.commit()
    tasks.add_task(agent_service.resume_claim, claim_id)
    return load_claim(db, claim_id)


@router.post(
    "/api/claims/{claim_id}/run",
    operation_id="run_agent",
    status_code=202,
    dependencies=[SIGNED_IN],
)
def run_agent(claim_id: str, tasks: BackgroundTasks, db: Db) -> Claim:
    """Start the UnderCover Agent on a waiting claim."""
    claim = load_claim(db, claim_id)
    require_not_a_copy(claim)
    require_status(claim, "waiting")
    tasks.add_task(agent_service.run_claim, claim_id)
    return claim
