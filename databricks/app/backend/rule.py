"""Our rule for keeping a new version of the claim agent or rolling it back.

A new version is kept when it meets the objectives, at least one measure improves by
more than its noise and none gets worse by more than its tolerance. Accuracy and the
grade are compared as differences, cost and time as fractions of the old value.
"""

from backend.models import Settings

RULE = (
    "A new version is kept when it meets the objectives on the held-out set, at "
    "least one measure improves by more than its noise and none gets worse by more "
    "than its tolerance. Accuracy and the grade are compared as differences, cost "
    "and time as fractions of the old value. A version without a grade, or whose "
    "evaluations were stopped, is rolled back."
)
DIFFERENCES = ("accuracy", "grade")
FRACTIONS = ("cost_per_claim", "seconds_per_claim")
EPSILON = 1e-9


def above(value: float, limit: float) -> bool:
    """Whether a value is above a limit by more than float rounding, so a measure
    exactly at its noise or tolerance doesn't count."""
    return value - limit > EPSILON


def compare(new: dict, old: dict, settings: Settings) -> tuple[list[str], list[str]]:
    """Which measures got better by more than the noise, and which got worse by more
    than the tolerance. A measure either side lacks is left out."""
    noise, tolerance = settings.noise.model_dump(), settings.tolerance.model_dump()
    better, worse = [], []
    for name in DIFFERENCES:
        if new[name] is None or old[name] is None:
            continue
        if above(new[name], old[name] + noise[name]):
            better.append(name)
        if above(old[name] - tolerance[name], new[name]):
            worse.append(name)
    for name in FRACTIONS:
        if above(old[name] * (1 - noise[name]), new[name]):
            better.append(name)
        if above(new[name], old[name] * (1 + tolerance[name])):
            worse.append(name)
    return better, worse


def keep_or_roll_back(new: dict, old: dict, settings: Settings) -> tuple[bool, str]:
    """Whether to keep a new version from its held-out scores and the current
    version's, and why."""
    if new["grade"] is None:
        return False, "it has no grade from the judge"
    floors = settings.objectives.model_dump()
    missed = [name for name, floor in floors.items() if new[name] < floor]
    if missed:
        return False, f"it missed the objectives on {', '.join(missed)}"
    better, worse = compare(new, old, settings)
    if worse:
        return False, f"{', '.join(worse)} got worse by more than the tolerance"
    if not better:
        return False, "no measure improved by more than the noise"
    return True, f"{', '.join(better)} improved by more than the noise"
