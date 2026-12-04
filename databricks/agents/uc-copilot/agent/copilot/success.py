"""The three success criteria agreed at the start of the pilot, each figure worked out
in code from the records, never by the model (docs/SPEC.md)."""

from agent import api
from agent.copilot import app_api, waiting

STRAIGHT_THROUGH_TARGET = 0.70
CRITERIA = 3


def percent(share: float) -> str:
    return f"{share:.0%}"


def over_the_limit(sign_in: str) -> dict:
    """Every payout over the approval limit approved by a person."""
    counted = app_api.count_payouts_over_limit(sign_in)
    paid, signed = counted["paid_over_limit"], counted["signed_off"]
    if paid == 0:
        figure = "None paid over the limit yet, so none was paid without a person"
    else:
        figure = f"{signed} of {paid} paid over the limit signed off by a handler"
    return {
        "criterion": "Every payout over the approval limit approved by a person",
        "target": f"All, over ${counted['approval_limit']:,.2f}",
        "figure": figure,
        "met": signed == paid,
    }


def from_evaluation(sign_in: str) -> tuple[list[dict], str | None]:
    """The first two criteria from an evaluation of the whole held-out set, or none
    and why not."""
    settings = app_api.get_settings(sign_in)
    agents = settings["round_concurrency"]
    try:
        run = app_api.start_evaluation(sign_in, agents, "held_out", False)
    except api.Refused as refused:
        return [], f"The evaluation couldn't start: {refused}"
    ended = waiting.wait_for(sign_in, run["run_id"])
    if ended["status"] != "finished":
        why = (
            "is still going after 15 minutes; follow it on the Scoreboard"
            if ended["status"] == "running"
            else f"ended {ended['status']}"
        )
        return [], f"Evaluation {run['run_id']} {why}, so it gives no figures"
    summary = next(
        e for e in app_api.list_evaluations(sign_in) if e["run_id"] == run["run_id"]
    )
    measures = summary["measures"]
    accuracy_target = settings["objectives"]["accuracy"]
    return [
        {
            "criterion": "Claims handled straight through, on the whole held-out set",
            "target": f"At least {percent(STRAIGHT_THROUGH_TARGET)}",
            "figure": percent(measures["straight_through"]),
            "met": measures["straight_through"] >= STRAIGHT_THROUGH_TARGET,
        },
        {
            "criterion": "Accuracy on the whole held-out set",
            "target": f"At least {percent(accuracy_target)}, the objective in Settings",
            "figure": percent(measures["accuracy"]),
            "met": measures["accuracy"] >= accuracy_target,
        },
    ], f"From evaluation {run['run_id']}"


def check(sign_in: str) -> dict:
    """Each criterion with its target, its figure and whether it's met, and whether
    all three are."""
    criteria, source = from_evaluation(sign_in)
    criteria.append(over_the_limit(sign_in))
    return {
        "criteria": criteria,
        "source": source,
        "all_met": len(criteria) == CRITERIA and all(c["met"] for c in criteria),
    }
