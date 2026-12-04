"""The Copilot's operations: each payload the app sends, checked, and the work it
starts. Each carries the sign-in of the handler the Copilot works for."""

from collections.abc import Callable
from functools import partial
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from agent import api
from agent.copilot import app_api, turns

Work = Callable[[], object]


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(Operation):
    operation: Literal["health"]


class TakeTurn(Operation):
    operation: Literal["turn"]
    conversation_id: str
    turn_id: str
    sign_in: str = Field(repr=False)


class Answer(Operation):
    operation: Literal["answer"]
    conversation_id: str
    turn_id: str
    answer: Literal["sign_off", "cancel"]
    sign_in: str = Field(repr=False)


WorkOrder = TakeTurn | Answer
Payload = Annotated[Health | WorkOrder, Field(discriminator="operation")]
PAYLOAD: TypeAdapter[Payload] = TypeAdapter(Payload)


class Refused(Exception):
    """The Copilot won't take the work, for the reason given."""


def working(order: WorkOrder) -> None:
    """Refuse a turn that isn't working, as the app has it."""
    try:
        conversation = app_api.get_conversation(order.sign_in, order.conversation_id)
    except api.Refused as refused:
        raise Refused(str(refused)) from refused
    status = next(
        (t["status"] for t in conversation["turns"] if t["turn_id"] == order.turn_id),
        None,
    )
    if status != "working":
        raise Refused(f"Turn {order.turn_id} isn't working")


def take(order: WorkOrder) -> Work:
    """Check an operation and take its work, or raise Refused."""
    working(order)
    match order:
        case TakeTurn():
            return partial(
                turns.take_turn, order.conversation_id, order.turn_id, order.sign_in
            )
        case Answer():
            return partial(
                turns.answer,
                order.conversation_id,
                order.turn_id,
                order.answer,
                order.sign_in,
            )
