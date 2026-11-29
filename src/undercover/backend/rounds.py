"""The improver's rounds: what each tried, where it has got to, and its verdict.

A senior handler starts, stops and answers a round from the dashboard; the agent's
service records everything else as the improver works. The backend keeps or rolls
back each version by our rule, and refuses anything a stopped round records.
"""

import json
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, func, insert, select, update

from backend import agent_service
from backend.auth import AGENT, SIGNED_IN, Senior
from backend.configuration import (
    CURRENT_CONFIG,
    CURRENT_RECIPE,
    current_recipe_version,
    current_version,
    diff,
    load_recipe,
    load_version,
    make_current,
)
from backend.db import Db, now
from backend.evaluations import new_evaluation, set_claims
from backend.improver_view import read_results
from backend.models import (
    ENDED_STAGES,
    WAITING_STAGES,
    AnswerIn,
    ChangeIn,
    EvaluationIn,
    ImproverUsageIn,
    Proposal,
    ProposalDecisionIn,
    ProposalDiff,
    ProposalKind,
    RecipeIn,
    Round,
    RoundEvaluationIn,
    RoundIn,
    Run,
    Settings,
    StageIn,
    VersionScores,
)
from backend.records import INSTRUCTIONS
from backend.rule import keep_or_roll_back
from backend.runs import handing_to_the_agent, load_run
from backend.settings import models_allowed, price, read_settings
from backend.spending import estimate, spent
from backend.tables import (
    config_versions,
    handlers,
    improver_usage,
    proposals,
    recipes,
    rounds,
    runs,
)
from backend.version_scores import (
    RUNS_NEEDED,
    first_evaluations_needed,
    round_runs,
    scores,
)

router = APIRouter()


def scores_of(value: str | None) -> VersionScores | None:
    return VersionScores.model_validate_json(value) if value else None


def handler_name(db: Connection, handler_id: str) -> str:
    """A handler's name, for the record of who did what."""
    data = db.scalar(select(handlers.c.data).where(handlers.c.handler_id == handler_id))
    if data is None:
        raise HTTPException(404, f"No handler {handler_id}")
    return json.loads(data)["name"]


def load_proposals(db: Connection, round_id: str) -> list[Proposal]:
    rows = db.execute(
        select(proposals)
        .where(proposals.c.round_id == round_id)
        .order_by(proposals.c.proposal_id)
    ).all()
    return [
        Proposal(**{k: v for k, v in r._asdict().items() if k != "round_id"})
        for r in rows
    ]


def load_round(db: Connection, round_id: str) -> Round:
    """Read a round with its proposals and spending, or raise a 404."""
    row = db.execute(select(rounds).where(rounds.c.round_id == round_id)).first()
    if row is None:
        raise HTTPException(404, f"No round {round_id}")
    values = row._asdict()
    position = values.pop("position")
    settings = Settings.model_validate_json(values.pop("settings"))
    cost = spent(db, round_id)
    return Round(
        **{
            **values,
            "held_out_before": scores_of(values["held_out_before"]),
            "held_out_after": scores_of(values["held_out_after"]),
        },
        number=position + 1,
        settings=settings,
        cost=cost,
        spending_left=round(settings.round_spending_limit - cost, 6),
        proposals=load_proposals(db, round_id),
    )


def open_round(db: Connection, round_id: str) -> Round:
    """Read a round, or raise a 409 if it has finished or been stopped."""
    round_ = load_round(db, round_id)
    if round_.stage in ENDED_STAGES:
        raise HTTPException(409, f"Round {round_.number} is {round_.stage}")
    return round_


def set_round(db: Connection, round_id: str, **values: object) -> None:
    db.execute(update(rounds).where(rounds.c.round_id == round_id).values(**values))


def the_open_round(db: Connection) -> str | None:
    return db.scalar(
        select(rounds.c.round_id).where(rounds.c.stage.not_in(ENDED_STAGES))
    )


def waiting_proposal(db: Connection, round_: Round, proposal_id: int) -> Proposal:
    """A round's proposal that waits for a handler, or raise a 409."""
    proposal = next((p for p in round_.proposals if p.proposal_id == proposal_id), None)
    if proposal is None:
        raise HTTPException(404, f"No proposal {proposal_id} in this round")
    if proposal.status != "waiting":
        raise HTTPException(409, f"That proposal is already {proposal.status}")
    return proposal


# The senior handler's actions, which the backend hands to the agent's service.


@router.post("/api/rounds/start", operation_id="start_round", status_code=202)
def start_round(handler: Senior, db: Db) -> dict[str, str]:
    """Ask the agent's service to start a round of the improver."""
    if (open_id := the_open_round(db)) is not None:
        raise HTTPException(
            409, f"Round {load_round(db, open_id).number} is still open"
        )
    with handing_to_the_agent():
        agent_service.start_round(handler.handler_id)
    return {"started_by": handler.name}


@router.post("/api/rounds/{round_id}/stop", operation_id="stop_round")
def stop_round(round_id: str, handler: Senior, db: Db) -> Round:
    """Stop an open round; before its verdict, the current version stays as it was.

    The improver reads the round before each model call, and the backend refuses
    whatever a stopped round asks for, so no more claims or calls start.
    """
    open_round(db, round_id)
    set_round(db, round_id, stage="stopped", ended_at=now(), stopped_by=handler.name)
    db.commit()
    return load_round(db, round_id)


@router.post(
    "/api/rounds/{round_id}/proposals/{proposal_id}/answer",
    operation_id="answer_proposal",
    status_code=202,
)
def answer_proposal(
    round_id: str, proposal_id: int, answer: AnswerIn, handler: Senior, db: Db
) -> AnswerIn:
    """Approve or reject the improver's proposal, through the agent's service."""
    waiting_proposal(db, open_round(db, round_id), proposal_id)
    if answer.decision == "reject" and not answer.reason.strip():
        raise HTTPException(422, "Say why, so the improver can do better")
    with handing_to_the_agent():
        agent_service.answer_proposal(
            round_id, proposal_id, answer.decision, answer.reason, handler.handler_id
        )
    return answer


# What the dashboard and the improver read.


@router.get("/api/rounds", operation_id="list_rounds", dependencies=[SIGNED_IN])
def list_rounds(db: Db) -> list[Round]:
    """List the improver's rounds, newest first."""
    ids = db.scalars(select(rounds.c.round_id).order_by(rounds.c.position.desc()))
    return [load_round(db, round_id) for round_id in ids.all()]


@router.get("/api/rounds/{round_id}", operation_id="get_round", dependencies=[AGENT])
def get_round(round_id: str, db: Db) -> Round:
    """Read a round: where it has got to, its proposals, its verdict and its cost."""
    return load_round(db, round_id)


@router.get(
    "/api/rounds/{round_id}/proposals/{proposal_id}/diff",
    operation_id="get_proposal_diff",
    dependencies=[SIGNED_IN],
)
def get_proposal_diff(round_id: str, proposal_id: int, db: Db) -> ProposalDiff:
    """Read what a proposal would change from the current version or recipe."""
    round_ = load_round(db, round_id)
    proposal = next((p for p in round_.proposals if p.proposal_id == proposal_id), None)
    if proposal is None:
        raise HTTPException(404, f"No proposal {proposal_id} in this round")
    if proposal.kind == "recipe":
        recipe = load_recipe(db, current_recipe_version(db)).recipe
        return ProposalDiff(
            kind="recipe",
            before_model=None,
            before_effort=None,
            after_model=None,
            after_effort=None,
            lines=diff(recipe, proposal.recipe or ""),
        )
    current = load_version(db, current_version(db))
    return ProposalDiff(
        kind="change",
        before_model=current.model,
        before_effort=current.reasoning_effort,
        after_model=proposal.model,
        after_effort=proposal.reasoning_effort,
        lines=diff(current.instructions, proposal.instructions or ""),
    )


@router.get(
    "/api/rounds/{round_id}/results",
    operation_id="read_round_results",
    dependencies=[AGENT],
)
def read_round_results(round_id: str, db: Db) -> dict:
    """Read what the improver works from: the results, the rules and the limits."""
    round_ = open_round(db, round_id)
    earlier = [r for r in list_rounds(db) if r.number < round_.number]
    return read_results(db, round_, earlier)


@router.get(
    "/api/rounds/{round_id}/instructions",
    operation_id="get_improver_instructions",
    dependencies=[AGENT],
)
def get_improver_instructions(round_id: str, db: Db) -> dict[str, str]:
    """Read the improver's instructions for a round, with the recipe it follows."""
    round_ = open_round(db, round_id)
    template = (INSTRUCTIONS / "improver.md").read_text(encoding="utf-8")
    recipe = db.execute(
        select(recipes.c.recipe).where(recipes.c.version == round_.recipe_version)
    ).scalar_one()
    return {"instructions": template.replace("{recipe}", recipe)}


@router.get(
    "/api/rounds/{round_id}/first-evaluations",
    operation_id="list_first_evaluations",
    dependencies=[AGENT],
)
def list_first_evaluations(round_id: str, db: Db) -> list[str]:
    """List the evaluations the current version needs before the improver starts."""
    open_round(db, round_id)
    return list(first_evaluations_needed(db, current_version(db)))


# What the agent's service records as the improver works.


@router.post("/api/rounds", operation_id="create_round", dependencies=[AGENT])
def create_round(round_in: RoundIn, db: Db) -> Round:
    """Record a new round, working to the settings and recipe as they stand now."""
    if (open_id := the_open_round(db)) is not None:
        raise HTTPException(
            409, f"Round {load_round(db, open_id).number} is still open"
        )
    round_id = f"ROUND-{uuid4().hex[:8]}"
    db.execute(
        insert(rounds).values(
            round_id=round_id,
            position=db.scalar(select(func.count()).select_from(rounds)),
            thread_id=round_in.thread_id,
            stage="first_evaluations",
            progress=0,
            recipe_version=current_recipe_version(db),
            settings=read_settings(db).model_dump_json(),
            version_before=current_version(db),
            started_by=handler_name(db, round_in.started_by),
            started_at=now(),
        )
    )
    db.commit()
    return load_round(db, round_id)


@router.post(
    "/api/rounds/{round_id}/stage",
    operation_id="record_round_stage",
    dependencies=[AGENT],
)
def record_round_stage(round_id: str, stage: StageIn, db: Db) -> Round:
    """Record where an open round has got to."""
    open_round(db, round_id)
    values: dict = {"stage": stage.stage, "progress": stage.progress}
    if stage.stage in ENDED_STAGES:
        values["ended_at"] = now()
    set_round(db, round_id, **values)
    db.commit()
    return load_round(db, round_id)


@router.post(
    "/api/rounds/stop-open", operation_id="stop_open_rounds", dependencies=[AGENT]
)
def stop_open_rounds(db: Db) -> list[str]:
    """Mark the rounds a restart cut off as stopped; any waiting for a handler wait."""
    cut_off = rounds.c.stage.not_in((*ENDED_STAGES, *WAITING_STAGES))
    stopped = list(db.scalars(select(rounds.c.round_id).where(cut_off)))
    db.execute(update(rounds).where(cut_off).values(stage="stopped", ended_at=now()))
    db.commit()
    return stopped


def record_proposal(
    db: Connection, round_id: str, kind: ProposalKind, **values
) -> Round:
    """Record a proposal waiting for a handler. It changes nothing until approved."""
    db.execute(
        insert(proposals).values(
            round_id=round_id, kind=kind, status="waiting", created_at=now(), **values
        )
    )
    set_round(db, round_id, stage=f"awaiting_{kind}", progress=0)
    db.commit()
    return load_round(db, round_id)


@router.post(
    "/api/rounds/{round_id}/changes",
    operation_id="record_change_proposal",
    dependencies=[AGENT],
)
def record_change_proposal(round_id: str, change: ChangeIn, db: Db) -> Round:
    """Record the improver's proposed version, to wait for a handler's approval."""
    open_round(db, round_id)
    allowed = {m.model: m.reasoning_efforts for m in models_allowed(db)}
    if change.reasoning_effort not in allowed.get(change.model, []):
        raise HTTPException(
            422, f"{change.model} at {change.reasoning_effort} isn't allowed"
        )
    return record_proposal(db, round_id, "change", **change.model_dump())


@router.post(
    "/api/rounds/{round_id}/recipes",
    operation_id="record_recipe_proposal",
    dependencies=[AGENT],
)
def record_recipe_proposal(round_id: str, recipe: RecipeIn, db: Db) -> Round:
    """Record the improver's proposed recipe, to wait for a handler's approval."""
    open_round(db, round_id)
    return record_proposal(db, round_id, "recipe", **recipe.model_dump())


@router.post(
    "/api/rounds/{round_id}/proposals/{proposal_id}/decision",
    operation_id="record_proposal_decision",
    dependencies=[AGENT],
)
def record_proposal_decision(
    round_id: str, proposal_id: int, decision: ProposalDecisionIn, db: Db
) -> Round:
    """Record a handler's approval or rejection, as the service resumes the improver."""
    waiting_proposal(db, open_round(db, round_id), proposal_id)
    approved = decision.decision == "approve"
    db.execute(
        update(proposals)
        .where(proposals.c.proposal_id == proposal_id)
        .values(
            status="approved" if approved else "rejected",
            decided_by=handler_name(db, decision.handler_id),
            decided_at=now(),
            rejection=None if approved else decision.reason,
        )
    )
    set_round(db, round_id, stage="improving", progress=0)
    db.commit()
    return load_round(db, round_id)


@router.post(
    "/api/rounds/{round_id}/adopt/{kind}",
    operation_id="adopt_proposal",
    dependencies=[AGENT],
)
def adopt_proposal(round_id: str, kind: ProposalKind, db: Db) -> Round:
    """Save a round's approved proposal: a change as the version to evaluate, or a
    recipe as the one the improver follows from now on."""
    round_ = open_round(db, round_id)
    proposal = next(
        (
            p
            for p in reversed(round_.proposals)
            if p.kind == kind and p.status == "approved"
        ),
        None,
    )
    if proposal is None:
        raise HTTPException(409, f"No approved {kind} waits to be saved")
    approval = {
        "reason": proposal.reason,
        "proposed_by": "improver",
        "approved_by": proposal.decided_by,
        "approved_at": proposal.decided_at,
        "created_at": now(),
    }
    if kind == "change":
        version = (
            db.execute(select(func.max(config_versions.c.version))).scalar_one() + 1
        )
        db.execute(
            insert(config_versions).values(
                version=version,
                instructions=proposal.instructions,
                model=proposal.model,
                reasoning_effort=proposal.reasoning_effort,
                **approval,
            )
        )
        set_round(db, round_id, version_tried=version, reason=proposal.reason)
    else:
        version = db.execute(select(func.max(recipes.c.version))).scalar_one() + 1
        db.execute(
            insert(recipes).values(version=version, recipe=proposal.recipe, **approval)
        )
        make_current(db, CURRENT_RECIPE, version)
    db.execute(
        update(proposals)
        .where(proposals.c.proposal_id == proposal.proposal_id)
        .values(status="adopted")
    )
    db.commit()
    return load_round(db, round_id)


@router.post(
    "/api/rounds/{round_id}/evaluations",
    operation_id="create_round_evaluation",
    dependencies=[AGENT],
)
def create_round_evaluation(
    round_id: str, evaluation: RoundEvaluationIn, db: Db
) -> Run:
    """Record an evaluation the round runs on a version of the whole set, or refuse it
    with a 409 when it's likely to cost more than what's left of the limit."""
    round_ = open_round(db, round_id)
    claims = len(set_claims(db, evaluation.eval_set, tiny=False))
    current_model = load_version(db, current_version(db)).model
    likely = estimate(db, evaluation.model, claims, current_model)
    if likely > round_.spending_left:
        raise HTTPException(
            409,
            f"Refused: the evaluation could cost about ${likely:.2f} and "
            f"${max(round_.spending_left, 0):.2f} of the round's limit is left",
        )
    whole_set = EvaluationIn(
        concurrency=round_.settings.round_concurrency,
        tiny=False,
        **evaluation.model_dump(),
    )
    run_id = new_evaluation(db, whole_set, round_id)
    db.commit()
    return load_run(db, run_id)


def held_out_after(db: Connection, round_: Round) -> VersionScores | None:
    """The version tried's held-out average, if all its round's runs finished."""
    if round_.version_tried is None:
        return None
    stopped = db.scalar(
        select(func.count())
        .select_from(runs)
        .where(
            runs.c.round_id == round_.round_id,
            runs.c.config_version == round_.version_tried,
            runs.c.status != "finished",
        )
    )
    finished = round_runs(db, round_.version_tried, "held_out")
    if stopped or len(finished) < RUNS_NEEDED["held_out"]:
        return None
    return scores(db, round_.version_tried, "held_out")


@router.post(
    "/api/rounds/{round_id}/verdict", operation_id="give_verdict", dependencies=[AGENT]
)
def give_verdict(round_id: str, db: Db) -> Round:
    """Keep the version the round tried, or roll it back, by our rule on the held-out
    set; a kept version becomes the current one."""
    round_ = open_round(db, round_id)
    if round_.version_tried is None:
        raise HTTPException(409, "The round hasn't tried a version")
    before = scores(db, round_.version_before, "held_out")
    after = held_out_after(db, round_)
    if after is None or before is None:
        kept, why = False, "its evaluations were stopped or couldn't be afforded"
    else:
        kept, why = keep_or_roll_back(
            after.model_dump(), before.model_dump(), round_.settings
        )
    if kept:
        make_current(db, CURRENT_CONFIG, round_.version_tried)
    set_round(
        db,
        round_id,
        stage="verdict",
        progress=0,
        kept=kept,
        why=why,
        held_out_before=before.model_dump_json() if before else None,
        held_out_after=after.model_dump_json() if after else None,
    )
    db.commit()
    return load_round(db, round_id)


@router.post(
    "/api/rounds/{round_id}/usage",
    operation_id="record_improver_usage",
    dependencies=[AGENT],
)
def record_improver_usage(round_id: str, call: ImproverUsageIn, db: Db) -> Round:
    """Record one of the improver's model calls with its round, priced."""
    open_round(db, round_id)
    db.execute(
        insert(improver_usage).values(
            round_id=round_id,
            at=now(),
            cost=price(db, call.model, call.input_tokens, call.output_tokens),
            **call.model_dump(),
        )
    )
    db.commit()
    return load_round(db, round_id)
