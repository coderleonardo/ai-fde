"""Reading the versions of the claim agent's configuration and the improver's recipe,
and which of each is current."""

from fastapi import HTTPException
from sqlalchemy import Connection, select, update

from backend.db import setting
from backend.models import Recipe, VersionRecord
from backend.tables import config_versions, recipes, settings

CURRENT_CONFIG = "current_config_version"
CURRENT_RECIPE = "current_recipe_version"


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
