"""The platform's settings, which senior handlers change, and the models allowed."""

import json
import os

from fastapi import APIRouter
from sqlalchemy import Connection, insert, select, update

from backend.auth import AGENT_OR_HANDLER, SIGNED_IN, Senior
from backend.db import Db, now, setting
from backend.models import AllowedModel, SettingChange, Settings, SettingsIn
from backend.tables import setting_changes, settings

router = APIRouter()

PLATFORM = "platform"
MODELS = "models"
CHECK_MODEL = "check_model"
FREE_EFFORT = "default"


def read_settings(db: Connection) -> Settings:
    """The platform's settings as they stand."""
    return Settings.model_validate_json(setting(db, PLATFORM))


def approval_limit(db: Connection) -> float:
    """The payout above which a handler must sign off."""
    return read_settings(db).approval_limit


def models_allowed(db: Connection) -> list[AllowedModel]:
    """The models the claim agent may use, with their efforts and prices.

    With MODEL_NAME set, as on the free route, that model is the only one, at no cost.
    """
    free = os.getenv("MODEL_NAME")
    if free:
        return [
            AllowedModel(
                model=free,
                reasoning_efforts=[FREE_EFFORT],
                input_price=0,
                output_price=0,
            )
        ]
    return [AllowedModel(**model) for model in json.loads(setting(db, MODELS))]


def check_model(db: Connection) -> AllowedModel:
    """The model of the check for instructions hidden in a claim, with its price."""
    return AllowedModel.model_validate_json(setting(db, CHECK_MODEL))


def price(db: Connection, model: str, input_tokens: int, output_tokens: int) -> float:
    """What a model call cost, from its tokens: a model allowed or the check's model,
    and nothing for any other."""
    for allowed in [*models_allowed(db), check_model(db)]:
        if allowed.model == model:
            return (
                input_tokens * allowed.input_price
                + output_tokens * allowed.output_price
            ) / 1_000_000
    return 0.0


@router.get("/api/settings", operation_id="get_settings", dependencies=[SIGNED_IN])
def get_settings(db: Db) -> Settings:
    """Read the platform's settings."""
    return read_settings(db)


@router.put("/api/settings", operation_id="change_settings")
def change_settings(new: SettingsIn, handler: Senior, db: Db) -> Settings:
    """Change the platform's settings, recording who changed each one and when."""
    old = read_settings(db).model_dump()
    values = Settings(**new.model_dump())
    changed = {k: v for k, v in values.model_dump().items() if old[k] != v}
    at = now()
    for name, value in changed.items():
        db.execute(
            insert(setting_changes).values(
                setting=name,
                value=json.dumps(value),
                handler_id=handler.handler_id,
                handler_name=handler.name,
                at=at,
            )
        )
    db.execute(
        update(settings)
        .where(settings.c.key == PLATFORM)
        .values(value=values.model_dump_json())
    )
    db.commit()
    return read_settings(db)


@router.get(
    "/api/settings/changes",
    operation_id="list_setting_changes",
    dependencies=[SIGNED_IN],
)
def list_setting_changes(db: Db) -> list[SettingChange]:
    """List the changes to the settings, newest first, with who made them."""
    rows = db.execute(
        select(setting_changes).order_by(setting_changes.c.change_id.desc())
    ).all()
    return [
        SettingChange(**{k: v for k, v in row._asdict().items() if k != "change_id"})
        for row in rows
    ]


@router.get("/api/models", operation_id="list_models", dependencies=[AGENT_OR_HANDLER])
def list_models(db: Db) -> list[AllowedModel]:
    """List the models the claim agent may use, with their efforts and prices."""
    return models_allowed(db)
