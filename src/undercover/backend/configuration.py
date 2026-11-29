"""The claim agent's configuration and the improver's recipe, each kept in versions."""

import difflib

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, select, update

from backend.auth import AGENT, SIGNED_IN
from backend.db import Db, setting
from backend.models import (
    ConfigDiff,
    ConfigVersion,
    DiffLine,
    Recipe,
    RecipeDiff,
    VersionRecord,
    VersionWithScores,
)
from backend.tables import config_versions, recipes, settings
from backend.version_scores import scores

router = APIRouter()

CURRENT_CONFIG = "current_config_version"
CURRENT_RECIPE = "current_recipe_version"
CONTEXT_LINES = 3


def current_version(db: Connection) -> int:
    """The version of the configuration the claim agent works from now."""
    return int(setting(db, CURRENT_CONFIG))


def current_recipe_version(db: Connection) -> int:
    """The version of the recipe the improver follows now."""
    return int(setting(db, CURRENT_RECIPE))


def make_current(db: Connection, key: str, version: int) -> None:
    """Make a version the current one. Uncommitted."""
    db.execute(update(settings).where(settings.c.key == key).values(value=str(version)))


def load_version(db: Connection, version: int) -> VersionRecord:
    """Read one version of the configuration, or raise a 404."""
    row = db.execute(
        select(config_versions).where(config_versions.c.version == version)
    ).first()
    if row is None:
        raise HTTPException(404, f"No configuration version {version}")
    return VersionRecord(**row._asdict(), current=version == current_version(db))


def load_recipe(db: Connection, version: int) -> Recipe:
    """Read one version of the recipe, or raise a 404."""
    row = db.execute(select(recipes).where(recipes.c.version == version)).first()
    if row is None:
        raise HTTPException(404, f"No recipe version {version}")
    return Recipe(**row._asdict(), current=version == current_recipe_version(db))


def diff(old: str, new: str) -> list[DiffLine]:
    """The lines that changed between two texts, with a little context, as difflib
    gives them; a gap stands for unchanged lines left out."""
    lines: list[DiffLine] = []
    for line in difflib.unified_diff(
        old.splitlines(), new.splitlines(), lineterm="", n=CONTEXT_LINES
    ):
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("@@"):
            lines.append(DiffLine(kind="gap", text=line))
        elif line.startswith("+"):
            lines.append(DiffLine(kind="added", text=line[1:]))
        elif line.startswith("-"):
            lines.append(DiffLine(kind="removed", text=line[1:]))
        else:
            lines.append(DiffLine(kind="same", text=line[1:]))
    return lines


def agent_view(record: VersionRecord) -> ConfigVersion:
    """A version as the claim agent sees it: what to work from, and nothing else."""
    return ConfigVersion(**record.model_dump(include=set(ConfigVersion.model_fields)))


@router.get(
    "/api/configuration/current",
    operation_id="get_current_configuration",
    dependencies=[AGENT],
)
def get_current_configuration(db: Db) -> ConfigVersion:
    """Read the version of the configuration the claim agent works from now."""
    return agent_view(load_version(db, current_version(db)))


@router.get(
    "/api/configuration/versions/{version}",
    operation_id="get_configuration_version",
    dependencies=[AGENT],
)
def get_configuration_version(version: int, db: Db) -> ConfigVersion:
    """Read one version of the claim agent's configuration, to work from."""
    return agent_view(load_version(db, version))


@router.get(
    "/api/configuration/versions",
    operation_id="list_configuration_versions",
    dependencies=[SIGNED_IN],
)
def list_configuration_versions(db: Db) -> list[VersionWithScores]:
    """List every version of the configuration, newest first, with its scores."""
    versions = db.scalars(
        select(config_versions.c.version).order_by(config_versions.c.version.desc())
    ).all()
    return [
        VersionWithScores(
            **load_version(db, version).model_dump(),
            held_out=scores(db, version, "held_out"),
            evaluation=scores(db, version, "evaluation"),
        )
        for version in versions
    ]


@router.get(
    "/api/configuration/versions/{version}/diff",
    operation_id="get_configuration_diff",
    dependencies=[SIGNED_IN],
)
def get_configuration_diff(version: int, db: Db) -> ConfigDiff:
    """Read what a version of the configuration changed from the one before it."""
    after = agent_view(load_version(db, version))
    before = agent_view(load_version(db, version - 1)) if version > 1 else None
    return ConfigDiff(
        version=version,
        before=before,
        after=after,
        lines=diff(before.instructions if before else "", after.instructions),
    )


@router.get("/api/recipes", operation_id="list_recipes", dependencies=[SIGNED_IN])
def list_recipes(db: Db) -> list[Recipe]:
    """List every version of the improver's recipe, newest first."""
    versions = db.scalars(
        select(recipes.c.version).order_by(recipes.c.version.desc())
    ).all()
    return [load_recipe(db, version) for version in versions]


@router.get(
    "/api/recipes/{version}/diff",
    operation_id="get_recipe_diff",
    dependencies=[SIGNED_IN],
)
def get_recipe_diff(version: int, db: Db) -> RecipeDiff:
    """Read what a version of the recipe changed from the one before it."""
    after = load_recipe(db, version).recipe
    before = load_recipe(db, version - 1).recipe if version > 1 else ""
    return RecipeDiff(version=version, lines=diff(before, after))
