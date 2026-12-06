"""A stub for the judge in the tests, which never call a model."""


def answer(grade: str, grounds: bool = True, section: bool = False) -> dict:
    """The judge's answer to the three questions, as its JSON schema gives it."""
    return {"grade": grade, "same_grounds": grounds, "same_section": section}


# A B, with the same grounds and another section
B = answer("B")


class StubJudge:
    """Gives a canned answer, or raises one, and keeps the states it was sent."""

    def __init__(self) -> None:
        self.reply: dict | Exception = B
        self.states: list[dict] = []

    def decide(self, state: dict) -> dict:
        self.states.append(state)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply
