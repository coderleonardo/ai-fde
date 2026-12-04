import json

import pytest

from backend.models import Settings
from backend.paths import DATA
from backend.rule import compare, keep_or_roll_back

LAB = Settings(approval_limit=1000, **json.loads((DATA / "settings.json").read_text()))
# The current version's held-out scores
OLD = {
    "accuracy": 0.70,
    "grade": 1.50,
    "cost_per_claim": 0.010,
    "seconds_per_claim": 20.0,
}


def new(**changes: float | None) -> dict:
    return {**OLD, **changes}


def test_a_version_better_on_accuracy_by_more_than_the_noise_is_kept():
    # 0.70 + 0.10 noise = 0.80: 0.81 is better, nothing worse
    assert keep_or_roll_back(new(accuracy=0.81), OLD, LAB) == (
        True,
        "accuracy improved by more than the noise",
    )


def test_a_gain_within_the_noise_isnt_enough():
    # 0.80 is not more than 0.70 + 0.10
    kept, why = keep_or_roll_back(new(accuracy=0.80), OLD, LAB)
    assert (kept, why) == (False, "no measure improved by more than the noise")


def test_cost_and_time_compare_as_fractions_of_the_old_value():
    # Cost: 0.010 * (1 - 0.15) = 0.0085, so 0.0084 is better
    assert compare(new(cost_per_claim=0.0084), OLD, LAB) == (["cost_per_claim"], [])
    # Time: 20 * (1 + 0.25) = 25, so 25.1 is worse
    assert compare(new(seconds_per_claim=25.1), OLD, LAB) == ([], ["seconds_per_claim"])
    # Cost may double: 0.010 * (1 + 1.0) = 0.020 is still within tolerance
    assert compare(new(cost_per_claim=0.020), OLD, LAB) == ([], [])


def test_accuracy_and_the_grade_compare_as_differences():
    # Grade: 1.50 - 0.15 = 1.35, so 1.34 is worse; 1.66 is better
    assert compare(new(grade=1.34), OLD, LAB) == ([], ["grade"])
    assert compare(new(grade=1.66), OLD, LAB) == (["grade"], [])


def test_a_gain_with_a_loss_beyond_the_tolerance_is_rolled_back():
    kept, why = keep_or_roll_back(new(accuracy=0.90, grade=1.30), OLD, LAB)
    assert (kept, why) == (False, "grade got worse by more than the tolerance")


def test_a_version_below_the_objectives_is_rolled_back():
    low = {**OLD, "accuracy": 0.55}
    kept, why = keep_or_roll_back(new(accuracy=0.55, cost_per_claim=0.001), low, LAB)
    assert (kept, why) == (False, "it missed the objectives on accuracy")


@pytest.mark.parametrize("old_grade", [1.5, None])
def test_a_version_with_no_grade_is_rolled_back(old_grade):
    kept, why = keep_or_roll_back(
        new(grade=None, accuracy=0.95), {**OLD, "grade": old_grade}, LAB
    )
    assert (kept, why) == (False, "it has no grade from the judge")
