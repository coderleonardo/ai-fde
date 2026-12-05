"""Each Agent Bricks project is a folder of its own, so the Copilot keeps copies of
the code it shares with the claim agent and the app. A change to one copy is made to
each: these fail until the copies are the same again."""

from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]  # agents/uc-copilot
AGENT = HERE.parent / "uc-agent"
APP = HERE.parents[1] / "app"


def files(folder: Path, skip: tuple[str, ...] = ()) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and "tests" not in path.parts
        and not any(part in skip for part in path.relative_to(folder).parts)
    }


@pytest.mark.parametrize("shared", ["agent", "on_databricks", "scripts"])
def test_the_code_shared_with_the_claim_agent_is_the_same(shared):
    theirs = files(AGENT / shared)
    ours = files(HERE / shared, skip=("copilot",))
    assert ours == theirs, "copy the claim agent's change here, or this one there"


@pytest.mark.parametrize("project", [HERE, AGENT])
def test_the_code_shared_with_the_app_is_the_same(project):
    assert files(project / "on_databricks") == files(APP / "on_databricks")
