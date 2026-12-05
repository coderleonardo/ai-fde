import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.signin import as_both, as_handler

client = TestClient(app, headers=as_both())


def line(  # noqa: PLR0913, PLR0917  a line has these fields
    description: str,
    amount: float,
    kind: str,
    quantity: int = 1,
    nights: int = 0,
    hours: float = 0,
) -> dict:
    return {
        "description": description,
        "amount": amount,
        "kind": kind,
        "quantity": quantity,
        "nights": nights,
        "hours": hours,
    }


def payout(policy_id: str, benefit: str, lines: list[dict], paid_by_others=0.0):
    """The payout on the queue's claim under a policy: CLM-10NN is under POL-20NN."""
    response = client.post(
        f"/api/claims/CLM-10{policy_id[-2:]}/payout",
        json={"benefit": benefit, "lines": lines, "paid_by_others": paid_by_others},
    )
    assert response.status_code == 200, response.text
    return response.json()


def steps(result: dict) -> list[tuple[str, float]]:
    return [(s["step"], s["amount"]) for s in result["calculation"]]


def test_the_labs_suitcase_and_t_shirts():
    result = payout(
        "POL-2001",
        "baggage",
        [
            line("Hard-shell suitcase", 239.99, "item"),
            line("Three T-shirts", 74.97, "item", quantity=3),
        ],
        paid_by_others=100,
    )
    assert result["payout"] == 164.96
    assert result["needs_sign_off"] is False
    assert steps(result) == [
        ("Hard-shell suitcase", 239.99),
        ("Three T-shirts", 74.97),
        ("Less what others have paid or refunded", -100),
        ("Less the deductible", -50.0),
    ]


@pytest.mark.parametrize(
    ("policy_id", "expected", "limited"),
    [("POL-2001", 250.0, 300.0), ("POL-2009", 1150.0, 1200.0)],
)
def test_electronics_with_and_without_electronics_plus(policy_id, expected, limited):
    result = payout(policy_id, "baggage", [line("Laptop", 1400, "electronics")])
    assert result["payout"] == expected
    assert steps(result)[0] == (f"Laptop, limited to ${limited:,.2f}", limited)


def test_hotel_nights_are_limited_per_room_and_capped_at_the_maximum():
    result = payout("POL-2015", "trip_delay", [line("Hotel", 5000, "hotel", nights=2)])
    assert steps(result) == [
        ("Hotel, limited to $2,100.00", 2100.0),
        ("Less the amount over the maximum of $1,500", -600.0),
    ]
    assert result["payout"] == 1500.0


def test_meals_without_receipts_per_traveler_per_day():
    lines = [line("Meals", 900, "meals_without_receipts", hours=30)]
    assert payout("POL-2015", "trip_delay", lines)["payout"] == 420.0


def test_cash_is_limited_in_all():
    result = payout("POL-2001", "baggage", [line("Cash", 250, "cash")])
    assert steps(result)[0] == ("Cash, up to $100 in all", 100.0)
    assert result["payout"] == 50.0


def test_the_deductible_is_not_taken_off_baggage_delay():
    lines = [line("Toiletries", 80, "expense")]
    assert steps(payout("POL-2001", "baggage_delay", lines)) == [("Toiletries", 80.0)]


def test_cancellation_is_capped_at_the_trip_cost():
    result = payout("POL-2019", "trip_cancellation", [line("Prepaid", 9000, "expense")])
    assert result["payout"] == 1400.0


def test_a_payout_below_zero_is_zero():
    result = payout(
        "POL-2001", "trip_delay", [line("Taxi", 40, "expense")], paid_by_others=100
    )
    assert result["payout"] == 0.0
    assert steps(result)[-1] == ("Nothing is left to pay", 60.0)


@pytest.mark.parametrize(("amount", "needs"), [(1000, False), (1000.01, True)])
def test_needs_sign_off_over_the_approval_limit(amount, needs):
    lines = [line("Hospital", amount, "expense")]
    assert payout("POL-2006", "emergency_medical", lines)["needs_sign_off"] is needs


def test_the_approval_limit_comes_from_the_settings():
    current = client.get("/api/settings").json()
    changed = client.put(
        "/api/settings", headers=as_handler(), json={**current, "approval_limit": 500}
    )
    assert changed.status_code == 200
    lines = [line("Hospital", 600, "expense")]
    assert payout("POL-2006", "emergency_medical", lines)["needs_sign_off"] is True


def test_an_unknown_claim_is_a_404():
    response = client.post(
        "/api/claims/CLM-0000/payout",
        json={"benefit": "baggage", "lines": [], "paid_by_others": 0},
    )
    assert response.status_code == 404
