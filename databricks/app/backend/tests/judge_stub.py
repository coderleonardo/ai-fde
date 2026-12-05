"""A stub for the judge in the tests, which never call OpenRouter."""

from openrouter.components import DecisionsResponse


def response(
    probabilities: dict[str, float],
    score: float,
    grounds: float = 0.9,
    section: float = 0.8,
    cost: float = 0.00002,
) -> DecisionsResponse:
    """A Decisions reply as OpenRouter gives one, for the three questions."""
    return DecisionsResponse.model_validate(
        {
            "answers": {
                "grade": {
                    "type": "score",
                    "score": score,
                    "probabilities": probabilities,
                },
                "same_grounds": {"type": "noul", "noul": grounds},
                "same_section": {"type": "noul", "noul": section},
            },
            "model": "typesafe/jev-1.13",
            "usage": {"input_tokens": 200, "output_tokens": 3, "cost": cost},
        }
    )


# Mostly a B, with a score of 2.1
B = response({"0": 0.05, "1": 0.15, "2": 0.45, "3": 0.35}, score=2.1)


class StubJudge:
    """Gives a canned reply, or raises one, and keeps the states it was sent."""

    def __init__(self) -> None:
        self.reply: DecisionsResponse | Exception = B
        self.states: list[dict] = []

    def decide(self, state: dict) -> DecisionsResponse:
        self.states.append(state)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply
