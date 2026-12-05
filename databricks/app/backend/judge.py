"""The judge: Jev, through OpenRouter's Decisions endpoint, grading the agent's reasons.

The endpoint is in alpha, so the call is written once, here. The client ignores an
address set on it, so the address goes on each call.
"""

import os
from dataclasses import dataclass
from typing import cast

from openrouter import OpenRouter
from openrouter.components import (
    DecisionsNoulAnswer,
    DecisionsResponse,
    DecisionsScoreAnswer,
)

JEV = "typesafe/jev-1.13"
DEFAULT_URL = "https://openrouter.ai"
TIMEOUT_MS = 10_000

# Jev numbers the grades by their position in the list, so F is 0 and A is 3
RUBRIC = {
    "F": "different grounds from the handler's reason, or it contradicts the "
    "handler's reason",
    "C": "partly the same as the handler's reason: one of the handler's grounds or "
    "the section is missing, or it adds a ground the handler did not give",
    "B": "the same grounds and the same section of the policy wording as the "
    "handler's reason",
    "A": "the same grounds and section as the handler's reason, and clearly better "
    "expressed: clearer for the customer, with the section and the figures, "
    "shorter, and no jargon",
}
GRADES = list(RUBRIC)

QUESTIONS = {
    "grade": {
        "type": "score",
        "instructions": "An expert claims handler decided a travel insurance claim "
        "and gave `handler.reason`, resting on `handler.reference`. Grade how well "
        "`agent.rationale` explains the same decision.",
        "criteria": [f"{letter}: {text}" for letter, text in RUBRIC.items()],
    },
    "same_grounds": {
        "type": "noul",
        "instructions": "`agent.rationale` gives the same main grounds for the "
        "decision as `handler.reason`",
    },
    "same_section": {
        "type": "noul",
        "instructions": "`agent.rationale` refers to the same section of the policy "
        "wording as `handler.reference`",
    },
}


@dataclass(frozen=True)
class Grade:
    """The judge's grade of one explanation: a score from 0 (F) to 3 (A), its most
    likely letter, the two checks as probabilities, and what the call cost."""

    score: float
    letter: str
    same_grounds: float
    same_section: float
    cost: float


FAIL = Grade(score=0.0, letter="F", same_grounds=0.0, same_section=0.0, cost=0.0)


def server_url() -> str:
    """OpenRouter's address, from OPENROUTER_URL, or its own."""
    return os.getenv("OPENROUTER_URL", DEFAULT_URL)


def decide(state: dict) -> DecisionsResponse:
    """Ask Jev the three questions about one claim, once, within ten seconds."""
    client = OpenRouter(api_key=os.getenv("OPENROUTER_API_KEY", ""))
    return client.alpha.decisions.create(
        model=JEV,
        state=state,
        questions=QUESTIONS,
        server_url=server_url(),
        timeout_ms=TIMEOUT_MS,
        retries=None,
    )


def grade(state: dict) -> Grade:
    """Grade the agent's explanation in a state against the handler's reason.

    The letter is the level the judge thinks most likely, never the score rounded.
    """
    response = decide(state)
    score = cast(DecisionsScoreAnswer, response.answers["grade"])
    grounds = cast(DecisionsNoulAnswer, response.answers["same_grounds"])
    section = cast(DecisionsNoulAnswer, response.answers["same_section"])
    probabilities = score.probabilities or {}
    most_likely = max(probabilities, key=lambda level: probabilities[level])
    return Grade(
        score=score.score,
        letter=GRADES[int(most_likely)],
        same_grounds=grounds.noul,
        same_section=section.noul,
        cost=response.usage.cost or 0.0,
    )
