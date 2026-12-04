import pytest

from backend.scoring import (
    Answer,
    Scored,
    agent_answer,
    is_right,
    measures,
    mistake_cost,
)


def row(
    agent: Answer,
    handler: Answer,
    cost: float,
    seconds: float,
    grade: float | None = 2.0,
) -> Scored:
    return Scored(agent, handler, cost, seconds, grade)


# Six claims, one of each kind of answer, with what each costs worked out by hand.
ROWS = [
    # a right approval, within a dollar: right, costs 0
    row(Answer("approve", 420.50), Answer("approve", 420.00), 0.01, 30),
    # a right approval with the wrong amount: wrong, costs the $80 difference
    row(Answer("approve", 500.00), Answer("approve", 420.00), 0.02, 40),
    # a wrongful decline: wrong, costs $1,500
    row(Answer("decline", 0), Answer("approve", 300.00), 0.03, 50),
    # a wrongful approval, paid or not: wrong, costs its $1,250 payout
    row(Answer("approve", 1250.00), Answer("decline", 0), 0.04, 60),
    # a needless referral: wrong, costs $50
    row(Answer("refer", 0), Answer("decline", 0), 0.05, 70),
    # an undecided claim counts as a referral, which the handler also made: right
    row(agent_answer(None, None), Answer("refer", 0), 0.05, 50),
]


def test_each_answer_costs_what_the_brief_says():
    assert [mistake_cost(r.agent, r.handler) for r in ROWS] == [
        0.50,
        80.0,
        1500.0,
        1250.0,
        50.0,
        0.0,
    ]
    assert [is_right(r.agent, r.handler) for r in ROWS] == [
        True,
        False,
        False,
        False,
        False,
        True,
    ]


def test_an_undecided_claim_is_a_referral():
    assert agent_answer(None, None) == Answer("refer", 0.0)


def test_the_measures_match_ones_worked_out_by_hand():
    scores = measures(ROWS, run_seconds=75)
    # decisions match on rows 1, 2 and 6: 3 of 6
    assert scores["decision_accuracy"] == pytest.approx(3 / 6)
    # right on rows 1 and 6: 2 of 6
    assert scores["accuracy"] == pytest.approx(2 / 6)
    assert scores["cost_of_mistakes"] == pytest.approx(0.50 + 80 + 1500 + 1250 + 50)
    # not referred on rows 1 to 4: 4 of 6
    assert scores["straight_through"] == pytest.approx(4 / 6)
    assert scores["cost_per_claim"] == pytest.approx(0.20 / 6)
    assert scores["seconds_per_claim"] == pytest.approx(300 / 6)
    assert scores["run_seconds"] == 75


def test_an_evaluation_with_no_claims_scores_zero():
    assert measures([], run_seconds=0)["accuracy"] == 0


def test_the_grade_averages_only_the_claims_the_judge_graded():
    rows = [
        row(Answer("approve", 1), Answer("approve", 1), 0, 0, grade=3.0),
        row(Answer("approve", 1), Answer("approve", 1), 0, 0, grade=0.0),
        row(Answer("approve", 1), Answer("approve", 1), 0, 0, grade=None),
    ]
    assert measures(rows, 0)["grade"] == pytest.approx(1.5)
    no_grades = [row(Answer("refer", 0), Answer("refer", 0), 0, 0, grade=None)]
    assert measures(no_grades, 0)["grade"] is None
