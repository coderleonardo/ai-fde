"""UnderCover's payout rules for an approved claim.

The rules come from section 10 of the policy wording, the plan limits in the plans
and sections 6, 7 and 10 of the claims manual.
"""

from math import ceil, inf

from backend.models import Benefit, Line, Payout, PayoutIn, PayoutStep

CASH_LIMIT = 100.0
HOTEL_NIGHT_LIMIT = 350.0

BENEFIT_MAXIMUM = {
    "trip_cancellation": "trip_cancellation_max",
    "trip_interruption": "trip_cancellation_max",
    "trip_delay": "trip_delay_max",
    "baggage_delay": "baggage_delay_max",
    "baggage": "baggage_max",
    "passport": "passport_max",
    "emergency_medical": "emergency_medical_max",
}


def step(description: str, amount: float) -> PayoutStep:
    """Make one line of the calculation, rounded to the cent."""
    return PayoutStep(step=description, amount=round(amount, 2))


def plan_of(policy: dict, plans: dict) -> dict:
    """The plan a policy is on."""
    return next(p for p in plans["plans"] if p["plan"] == policy["plan"])


def limit_for(line: Line, policy: dict, plans: dict, company: dict) -> float:
    """The most UnderCover pays for one line, or infinity if it has no own limit."""
    plan = plan_of(policy, plans)
    travelers = len(policy["travelers"])
    match line.kind:
        case "item":
            return plan["per_item_limit"] * line.quantity
        case "electronics":
            per_item = plan["per_item_limit"]
            if "electronics_plus" in policy["add_ons"]:
                add_on = next(
                    a for a in plans["add_ons"] if a["add_on"] == "electronics_plus"
                )
                per_item = add_on["electronics_per_item_limit"]
            return per_item * line.quantity
        case "hotel":
            return HOTEL_NIGHT_LIMIT * ceil(travelers / 2) * line.nights
        case "meals_without_receipts":
            meals = company["meal_allowance_without_receipts"]["amount"]
            return meals * travelers * ceil(line.hours / 24)
        case _:
            return inf


def eligible_amount(line: Line, policy: dict, plans: dict, company: dict) -> PayoutStep:
    """The amount claimed on one line, or its limit if that is lower."""
    limit = limit_for(line, policy, plans, company)
    if line.amount > limit:
        return step(f"{line.description}, limited to ${limit:,.2f}", limit)
    return step(line.description, line.amount)


def benefit_maximum(policy: dict, plans: dict, benefit: Benefit) -> float:
    """The plan's maximum for a benefit, capped at the trip cost for cancellation."""
    maximum = plan_of(policy, plans)[BENEFIT_MAXIMUM[benefit]]
    if benefit in ("trip_cancellation", "trip_interruption"):
        return min(maximum, policy["trip"]["trip_cost"])
    return maximum


def work_out_payout(
    policy: dict, plans: dict, company: dict, approval_limit: float, request: PayoutIn
) -> Payout:
    """Work out the payout on an approved claim, following section 10 of the wording.

    It needs a sign-off when it is over the approval limit, a platform setting.
    """
    lines, paid_by_others = request.lines, request.paid_by_others
    calculation = [
        eligible_amount(line, policy, plans, company)
        for line in lines
        if line.kind != "cash"
    ]
    cash = sum(line.amount for line in lines if line.kind == "cash")
    if cash:
        limited = min(cash, CASH_LIMIT)
        calculation.append(step(f"Cash, up to ${CASH_LIMIT:,.0f} in all", limited))
    total = sum(entry.amount for entry in calculation)

    if paid_by_others:
        calculation.append(
            step("Less what others have paid or refunded", -paid_by_others)
        )
        total -= paid_by_others

    if request.benefit in plans["deductible_applies_to"] and total > 0:
        deductible = min(plan_of(policy, plans)["deductible"], total)
        if deductible:
            calculation.append(step("Less the deductible", -deductible))
            total -= deductible

    maximum = benefit_maximum(policy, plans, request.benefit)
    if total > maximum:
        calculation.append(
            step(
                f"Less the amount over the maximum of ${maximum:,.0f}", maximum - total
            )
        )
        total = maximum

    if total < 0:
        calculation.append(step("Nothing is left to pay", -total))
        total = 0.0

    payout = round(total, 2)
    return Payout(
        calculation=calculation,
        payout=payout,
        needs_sign_off=payout > approval_limit,
    )
