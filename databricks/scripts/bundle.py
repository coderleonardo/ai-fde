"""Assemble one app's folder under build/, ready to deploy.

    uv run scripts/bundle.py undercover   # then databricks sync + apps deploy
    uv run scripts/bundle.py uc-agent     # then scripts/deploy_scale_to_zero.py
    uv run scripts/bundle.py uc-copilot

Each bundle holds only what its app runs: its code without tests, its app.yaml with
every ${NAME} filled from the environment, and its dependencies. undercover gets a
requirements.txt from the `app` group, with the built dashboard and data/; an agent
gets a pyproject.toml from the `agent` group and its own uv.lock, as agentbricks
expects. An agent's agent.toml already in its bundle is kept, since agentbricks
writes the deployment's tracing experiment into it.
"""

import os
import shutil
import string
import subprocess
import sys
import tomllib
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1]
SRC = FOLDER / "src"
BUILD = FOLDER / "build"
SKIP = shutil.ignore_patterns("tests", "__pycache__", "*.db", "conftest.py")
APPS = ("undercover", "uc-agent", "uc-copilot")


def filled(template: Path) -> str:
    """A template with each ${NAME} from the environment, or exit naming what's
    missing."""
    text = template.read_text()
    names = {
        m.group("named") or m.group("braced")
        for m in string.Template.pattern.finditer(text)
        if m.group("named") or m.group("braced")
    }
    missing = sorted(name for name in names if not os.getenv(name))
    if missing:
        sys.exit(f"Set {', '.join(missing)} first: {template} needs them")
    return string.Template(text).substitute(os.environ)


def copy_packages(into: Path, *names: str) -> None:
    for name in names:
        shutil.copytree(SRC / name, into / name, ignore=SKIP)


def undercover(into: Path) -> None:
    dist = SRC / "dashboard" / "dist"
    if not (dist / "index.html").is_file():
        sys.exit("Build the dashboard first: npm run build")
    copy_packages(into, "backend", "context", "on_databricks")
    shutil.copytree(dist, into / "dashboard" / "dist")
    shutil.copytree(FOLDER / "data", into / "data")
    shutil.copy(FOLDER / "apps" / "undercover" / "main.py", into / "main.py")
    requirements = subprocess.run(
        [  # noqa: S607  uv, from the PATH, as for every command here
            "uv", "export", "--only-group", "app", "--no-hashes", "--no-emit-project",
            "--no-header", "--no-annotate",
        ],
        cwd=FOLDER, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    (into / "requirements.txt").write_text(requirements)


def agent_project(name: str) -> str:
    """The agent app's pyproject.toml: the `agent` group as its dependencies."""
    ours = tomllib.loads((FOLDER / "pyproject.toml").read_text())
    dependencies = [*ours["dependency-groups"]["agent"], "uvicorn>=0.54.0"]
    constraints = ours["tool"]["uv"]["constraint-dependencies"]
    listed = ",\n".join(f'    "{d}"' for d in dependencies)
    pinned = ", ".join(f'"{c}"' for c in constraints)
    return f"""[project]
name = "{name}"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
{listed},
]

[project.scripts]
start-server = "runtime.main:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["agent", "on_databricks", "runtime"]

[tool.uv]
constraint-dependencies = [{pinned}]
"""


def agent(name: str, into: Path, kept_toml: str | None) -> None:
    source = FOLDER / "apps" / name
    copy_packages(into, "agent", "on_databricks")
    shutil.copytree(source / "runtime", into / "runtime", ignore=SKIP)
    (into / "runtime" / "__init__.py").touch()
    toml = kept_toml or (source / "agent.toml").read_text()
    (into / "agent.toml").write_text(toml)
    (into / "pyproject.toml").write_text(agent_project(name))
    subprocess.run(["uv", "lock", "--quiet"], cwd=into, check=True)  # noqa: S607


def bundle(name: str) -> Path:
    into = BUILD / name
    kept = into / "agent.toml"
    kept_toml = kept.read_text() if kept.is_file() else None
    shutil.rmtree(into, ignore_errors=True)
    into.mkdir(parents=True)
    (into / "app.yaml").write_text(filled(FOLDER / "apps" / name / "app.yaml"))
    if name == "undercover":
        undercover(into)
    else:
        agent(name, into, kept_toml)
    return into


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in APPS:  # noqa: PLR2004
        sys.exit(f"Usage: uv run scripts/bundle.py {{{'|'.join(APPS)}}}")
    print(bundle(sys.argv[1]))  # noqa: T201


if __name__ == "__main__":
    main()
