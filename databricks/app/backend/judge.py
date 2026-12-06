"""The judge: a Databricks-served model, through the workspace's AI Gateway, grading
the agent's reasons against the handler's.

It is a different model from the claim agent's (JUDGE_MODEL, not MODEL_NAME), so it
doesn't favour wording like its own. It answers one grade per claim, in a JSON schema:
a letter from the rubric and yes or no for the two checks. The call goes where the
agents' ChatDatabricks(use_ai_gateway=True) sends theirs, as whoever runs the app: the
developer's profile on a laptop, the app's service principal once deployed.
"""

import json
import os
import time
from dataclasses import dataclass

import httpx

from on_databricks import app_auth, workspace

GATEWAY_PATH = "/ai-gateway/mlflow/v1/chat/completions"
# Each try within 10 seconds: grading runs while the agent waits 30 for finish_run
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
# The Gateway rate-limits a burst of calls (429), so a refused or failed call is
# tried again after these waits, or the Retry-After it asks for, up to MAX_WAIT
WAITS = (1.0, 2.0, 4.0)
MAX_WAIT = 5.0
RETRY = {429, 500, 502, 503, 504}

# A grade's level is its position in the list, so F is 0 and A is 3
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
        "instructions": "An expert claims handler decided a travel insurance claim "
        "and gave `handler.reason`, resting on `handler.reference`. Grade how well "
        "`agent.rationale` explains the same decision.",
        "criteria": [f"{letter}: {text}" for letter, text in RUBRIC.items()],
    },
    "same_grounds": {
        "instructions": "`agent.rationale` gives the same main grounds for the "
        "decision as `handler.reason`",
    },
    "same_section": {
        "instructions": "`agent.rationale` refers to the same section of the policy "
        "wording as `handler.reference`",
    },
}


@dataclass(frozen=True)
class Grade:
    """The judge's grade of one explanation: a score from 0 (F) to 3 (A), its letter,
    the two checks as 1 (yes) or 0 (no), and what the call cost: nothing, since the
    workspace serves the model."""

    score: float
    letter: str
    same_grounds: float
    same_section: float
    cost: float


FAIL = Grade(score=0.0, letter="F", same_grounds=0.0, same_section=0.0, cost=0.0)

ANSWER = {
    "type": "object",
    "properties": {
        "grade": {"type": "string", "enum": GRADES},
        "same_grounds": {"type": "boolean"},
        "same_section": {"type": "boolean"},
    },
    "required": ["grade", "same_grounds", "same_section"],
    "additionalProperties": False,
}

INSTRUCTIONS = "\n".join(
    [
        QUESTIONS["grade"]["instructions"],
        "",
        "Grades:",
        *QUESTIONS["grade"]["criteria"],
        "",
        "Also answer:",
        f"- same_grounds: {QUESTIONS['same_grounds']['instructions']}",
        f"- same_section: {QUESTIONS['same_section']['instructions']}",
    ]
)


def model() -> str:
    """The judge's model, from JUDGE_MODEL."""
    return os.environ["JUDGE_MODEL"]


def decide(state: dict) -> dict:
    """Ask the judge the three questions about one claim and return its answer,
    trying again while the Gateway is busy."""
    body = {
        "model": model(),
        "temperature": 0,
        "messages": [
            {"role": "system", "content": INSTRUCTIONS},
            {"role": "user", "content": json.dumps(state)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "grade", "schema": ANSWER, "strict": True},
        },
    }
    url = workspace.client().config.host + GATEWAY_PATH

    def ask() -> httpx.Response:
        return httpx.post(url, headers=app_auth.headers(), timeout=TIMEOUT, json=body)

    response = ask()
    for wait in WAITS:
        if response.status_code not in RETRY:
            break
        time.sleep(wait_for(response, wait))
        response = ask()
    response.raise_for_status()
    return json.loads(response.json()["choices"][0]["message"]["content"])


def wait_for(response: httpx.Response, default: float) -> float:
    """How long to wait before trying again: the Retry-After the Gateway asks for,
    in seconds and no longer than MAX_WAIT, or the default."""
    try:
        return min(float(response.headers["Retry-After"]), MAX_WAIT)
    except (KeyError, ValueError):
        return default


def grade(state: dict) -> Grade:
    """Grade the agent's explanation in a state against the handler's reason.

    An answer outside the rubric raises, so the claim is left ungraded.
    """
    answer = decide(state)
    letter = answer["grade"]
    if letter not in GRADES:
        raise ValueError(f"The judge answered {letter!r}, which isn't a grade")
    return Grade(
        score=float(GRADES.index(letter)),
        letter=letter,
        same_grounds=float(answer["same_grounds"] is True),
        same_section=float(answer["same_section"] is True),
        cost=0.0,
    )
