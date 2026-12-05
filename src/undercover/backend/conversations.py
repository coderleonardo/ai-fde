"""The Copilot's conversations with each handler: their turns, one at a time, and the
steps the sidebar shows.

A handler starts a turn with a message and answers a confirmation; the Copilot,
working with that handler's sign-in, records each step and ends each turn. A
conversation is its handler's alone: anyone else gets a 404.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, NamedTuple
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import Connection, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from backend import copilot_service, work
from backend.auth import SignedIn, bearer
from backend.db import Db, now
from backend.models import (
    Confirmation,
    ConfirmationIn,
    Conversation,
    ConversationSummary,
    CopilotStep,
    CopilotStepEnd,
    CopilotStepIn,
    CopilotUsageIn,
    Handler,
    MessageIn,
    Turn,
    TurnAnswer,
    TurnFailure,
)
from backend.settings import price
from backend.tables import conversations, copilot_steps, copilot_turns

router = APIRouter()

STOPPED_AFTER = timedelta(minutes=20)
DETAIL_LIMIT = 2000  # characters of what a step asked and got back


def token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    """The sign-in the request carries, which the Copilot works with."""
    if credentials is None:
        raise HTTPException(401, "Sign in first")
    return credentials.credentials


class Asking(NamedTuple):
    """The handler asking, and the sign-in the Copilot works with on their behalf."""

    handler: Handler
    sign_in: str


def asking(handler: SignedIn, sign_in: Annotated[str, Depends(token)]) -> Asking:
    return Asking(handler, sign_in)


Asker = Annotated[Asking, Depends(asking)]


def owned(db: Connection, conversation_id: str, handler: Handler) -> None:
    """Raise a 404 unless the conversation is the signed-in handler's."""
    owner = db.scalar(
        select(conversations.c.handler_id).where(
            conversations.c.conversation_id == conversation_id
        )
    )
    if owner != handler.handler_id:
        raise HTTPException(404, f"No conversation {conversation_id}")


def stopped(row) -> bool:
    """Whether a working turn has gone 20 minutes since it started, or since the
    handler answered its confirmation, and so shows as stopped."""
    since = datetime.fromisoformat(row.answered_at or row.started_at)
    return row.status == "working" and datetime.now(UTC) - since > STOPPED_AFTER


def turn_of(row) -> Turn:
    values = row._asdict()
    return Turn(
        **{
            **values,
            "status": "stopped" if stopped(row) else row.status,
            "confirmation": json.loads(row.confirmation) if row.confirmation else None,
        }
    )


def turns_of(db: Connection, conversation_id: str) -> list:
    return list(
        db.execute(
            select(copilot_turns)
            .where(copilot_turns.c.conversation_id == conversation_id)
            .order_by(copilot_turns.c.position)
        )
    )


def load_conversation(db: Connection, conversation_id: str) -> Conversation:
    head = db.execute(
        select(conversations).where(conversations.c.conversation_id == conversation_id)
    ).one()
    steps = db.execute(
        select(copilot_steps)
        .where(copilot_steps.c.conversation_id == conversation_id)
        .order_by(copilot_steps.c.step_id)
    )
    return Conversation(
        conversation_id=head.conversation_id,
        title=head.title,
        created_at=head.created_at,
        turns=[turn_of(row) for row in turns_of(db, conversation_id)],
        steps=[CopilotStep(**row._asdict()) for row in steps],
    )


def set_turn(db: Connection, turn_id: str, only_while: str, **values: object) -> None:
    """Change a turn while it has one status, or raise a 409. Uncommitted."""
    changed = db.execute(
        update(copilot_turns)
        .where(copilot_turns.c.turn_id == turn_id, copilot_turns.c.status == only_while)
        .values(**values)
    )
    if changed.rowcount != 1:
        raise HTTPException(409, f"That turn isn't {only_while}")


def refuse_while_busy(db: Connection, conversation_id: str) -> None:
    """One turn at a time: refuse while the last one works or waits for an answer."""
    turns = turns_of(db, conversation_id)
    if not turns:
        return
    last = turns[-1]
    if last.status == "waiting":
        raise HTTPException(409, "Answer the confirmation first")
    if last.status == "working" and not stopped(last):
        raise HTTPException(409, "The Copilot is still working on your last message")


def start_turn(
    db: Connection, conversation_id: str, message: str, sign_in: str
) -> Conversation:
    """Add a working turn, commit it, and hand it to the Copilot with the sign-in.
    Two messages at the same moment can't both start: their positions collide."""
    turn_id = str(uuid4())
    position = db.scalar(
        select(func.count())
        .select_from(copilot_turns)
        .where(copilot_turns.c.conversation_id == conversation_id)
    )
    try:
        db.execute(
            insert(copilot_turns).values(
                turn_id=turn_id,
                conversation_id=conversation_id,
                position=position,
                question=message,
                status="working",
                started_at=now(),
            )
        )
        db.commit()
    except IntegrityError as clash:
        raise HTTPException(409, "Another message is on its way") from clash

    def undo(reason: str) -> None:
        set_turn(db, turn_id, "working", status="failed", error=reason, ended_at=now())
        db.commit()

    with work.handing_to_the_agent(undo, "The Copilot"):
        copilot_service.take_turn(conversation_id, turn_id, sign_in)
    return load_conversation(db, conversation_id)


# What the handler does in the sidebar.


@router.post("/api/conversations", operation_id="start_conversation", status_code=202)
def start_conversation(message: MessageIn, asker: Asker, db: Db) -> Conversation:
    """Start a conversation with the Copilot with its first message."""
    conversation_id = str(uuid4())
    db.execute(
        insert(conversations).values(
            conversation_id=conversation_id,
            handler_id=asker.handler.handler_id,
            title=message.message[:120],
            created_at=now(),
        )
    )
    return start_turn(db, conversation_id, message.message, asker.sign_in)


@router.get("/api/conversations", operation_id="list_conversations")
def list_conversations(handler: SignedIn, db: Db) -> list[ConversationSummary]:
    """List the signed-in handler's conversations, newest first."""
    rows = db.execute(
        select(conversations)
        .where(conversations.c.handler_id == handler.handler_id)
        .order_by(conversations.c.created_at.desc())
    )
    return [
        ConversationSummary(
            conversation_id=row.conversation_id,
            title=row.title,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/api/conversations/{conversation_id}", operation_id="get_conversation")
def get_conversation(conversation_id: str, handler: SignedIn, db: Db) -> Conversation:
    """Read one of the signed-in handler's conversations with its turns and steps."""
    owned(db, conversation_id, handler)
    return load_conversation(db, conversation_id)


@router.post(
    "/api/conversations/{conversation_id}/messages",
    operation_id="send_message",
    status_code=202,
)
def send_message(
    conversation_id: str,
    message: MessageIn,
    asker: Asker,
    db: Db,
) -> Conversation:
    """Send the Copilot a message, unless it's still on the last one."""
    owned(db, conversation_id, asker.handler)
    refuse_while_busy(db, conversation_id)
    return start_turn(db, conversation_id, message.message, asker.sign_in)


@router.post(
    "/api/conversations/{conversation_id}/turns/{turn_id}/confirmation",
    operation_id="answer_confirmation",
    status_code=202,
)
def answer_confirmation(
    conversation_id: str,
    turn_id: str,
    answer: ConfirmationIn,
    asker: Asker,
    db: Db,
) -> Conversation:
    """Answer the Copilot's confirmation: sign off and pay, or cancel."""
    owned(db, conversation_id, asker.handler)
    set_turn(db, turn_id, "waiting", status="working", answered_at=now())
    db.commit()

    def undo(reason: str) -> None:
        set_turn(db, turn_id, "working", status="waiting", answered_at=None)
        db.commit()

    with work.handing_to_the_agent(undo, "The Copilot"):
        copilot_service.answer(conversation_id, turn_id, answer.answer, asker.sign_in)
    return load_conversation(db, conversation_id)


# What the Copilot records, with the sign-in of the handler it works for.


@router.post(
    "/api/conversations/{conversation_id}/turns/{turn_id}/steps",
    operation_id="record_copilot_step",
)
def record_copilot_step(
    conversation_id: str,
    turn_id: str,
    step: CopilotStepIn,
    handler: SignedIn,
    db: Db,
) -> CopilotStep:
    """Record a step the Copilot has started, as working."""
    owned(db, conversation_id, handler)
    step_id = db.execute(
        insert(copilot_steps)
        .values(
            conversation_id=conversation_id,
            turn_id=turn_id,
            kind=step.kind,
            tool=step.tool,
            input=step.input,
            detail=step.detail[:DETAIL_LIMIT],
            state="working",
            started_at=now(),
        )
        .returning(copilot_steps.c.step_id)
    ).scalar_one()
    db.commit()
    row = db.execute(
        select(copilot_steps).where(copilot_steps.c.step_id == step_id)
    ).one()
    return CopilotStep(**row._asdict())


@router.post(
    "/api/conversations/{conversation_id}/steps/{step_id}/end",
    operation_id="finish_copilot_step",
)
def finish_copilot_step(
    conversation_id: str,
    step_id: int,
    end: CopilotStepEnd,
    handler: SignedIn,
    db: Db,
) -> CopilotStep:
    """Record how a step ended: done, refused or failed, with what came back."""
    owned(db, conversation_id, handler)
    db.execute(
        update(copilot_steps)
        .where(
            copilot_steps.c.step_id == step_id,
            copilot_steps.c.conversation_id == conversation_id,
        )
        .values(
            state=end.state,
            detail=end.detail[:DETAIL_LIMIT],
            reason=end.reason,
            ended_at=now(),
        )
    )
    db.commit()
    row = db.execute(
        select(copilot_steps).where(copilot_steps.c.step_id == step_id)
    ).one()
    return CopilotStep(**row._asdict())


@router.post(
    "/api/conversations/{conversation_id}/turns/{turn_id}/usage",
    operation_id="record_copilot_usage",
)
def record_copilot_usage(
    conversation_id: str,
    turn_id: str,
    call: CopilotUsageIn,
    handler: SignedIn,
    db: Db,
) -> Turn:
    """Record one of a turn's model calls with its tokens, priced."""
    owned(db, conversation_id, handler)
    cost = price(db, call.model, call.input_tokens, call.output_tokens)
    db.execute(
        update(copilot_turns)
        .where(copilot_turns.c.turn_id == turn_id)
        .values(
            model_calls=copilot_turns.c.model_calls + 1,
            input_tokens=copilot_turns.c.input_tokens + call.input_tokens,
            output_tokens=copilot_turns.c.output_tokens + call.output_tokens,
            cost=copilot_turns.c.cost + cost,
        )
    )
    db.commit()
    return the_turn(db, turn_id)


def the_turn(db: Connection, turn_id: str) -> Turn:
    return turn_of(
        db.execute(
            select(copilot_turns).where(copilot_turns.c.turn_id == turn_id)
        ).one()
    )


@router.post(
    "/api/conversations/{conversation_id}/turns/{turn_id}/finish",
    operation_id="finish_turn",
)
def finish_turn(
    conversation_id: str,
    turn_id: str,
    answer: TurnAnswer,
    handler: SignedIn,
    db: Db,
) -> Turn:
    """End a working turn with the Copilot's answer."""
    owned(db, conversation_id, handler)
    set_turn(
        db, turn_id, "working", status="done", answer=answer.answer, ended_at=now()
    )
    db.commit()
    return the_turn(db, turn_id)


@router.post(
    "/api/conversations/{conversation_id}/turns/{turn_id}/pause",
    operation_id="pause_turn",
)
def pause_turn(
    conversation_id: str,
    turn_id: str,
    card: Confirmation,
    handler: SignedIn,
    db: Db,
) -> Turn:
    """Hold a working turn for the handler's go-ahead, keeping the card it shows."""
    owned(db, conversation_id, handler)
    set_turn(
        db,
        turn_id,
        "working",
        status="waiting",
        confirmation=card.model_dump_json(),
        answered_at=None,
    )
    db.commit()
    return the_turn(db, turn_id)


@router.post(
    "/api/conversations/{conversation_id}/turns/{turn_id}/fail",
    operation_id="fail_turn",
)
def fail_turn(
    conversation_id: str,
    turn_id: str,
    failure: TurnFailure,
    handler: SignedIn,
    db: Db,
) -> Turn:
    """End a working turn that failed, saying what went wrong."""
    owned(db, conversation_id, handler)
    set_turn(
        db, turn_id, "working", status="failed", error=failure.error, ended_at=now()
    )
    db.commit()
    return the_turn(db, turn_id)
