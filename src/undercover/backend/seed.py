"""Creating UnderCover's tables and loading them from data/.

The handlers' decisions and the held-out claims in data/evals/ go into tables of
their own, which no claim operation reads: only the evaluations do.
`uv run -m backend.seed` (or `npm run seed`) drops the tables and loads them again.
"""

import json
from pathlib import Path

import yaml
from sqlalchemy import Connection, Engine, insert, inspect, text

from backend.db import SCHEMA, engine, now
from backend.paths import CONTEXT, DATA
from backend.tables import (
    claims,
    config_versions,
    customers,
    handler_decisions,
    handlers,
    held_out_claims,
    locks,
    metadata,
    policies,
    recipes,
    settings,
)
from backend.work import AGENT_WORK

INSTRUCTIONS = Path(__file__).resolve().parent / "instructions"
FIRST_MODEL = "qwen/qwen3.8-27b"
FIRST_EFFORT = "default"  # no reasoning effort sent
SETS = {"evaluation": "decisions.json", "held_out": "held_out_decisions.json"}
RETIRED = "todos"  # the queue agent's to-do list, which no longer exists


def load(name: str):
    """Read a JSON file from data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def plans() -> dict:
    """The plans, the add-ons and the deductible's benefits, from the context layer's
    plans.yaml, without its source."""
    table = yaml.safe_load((CONTEXT / "plans.yaml").read_text(encoding="utf-8"))
    return {key: value for key, value in table.items() if key != "source"}


def manual_version() -> str:
    """The claims manual's version, from its front matter (claims manual section 13)."""
    text = (CONTEXT / "claims_manual.md").read_text(encoding="utf-8")
    return yaml.safe_load(text.split("---\n", 2)[1])["version"]


def claim_row(claim: dict) -> dict:
    """A claim from data/ as a waiting row of the claims table."""
    return {
        **{
            column.name: claim[column.name]
            for column in claims.c
            if column.name in claim
        },
        "items": json.dumps(claim["items"]),
        "documents": json.dumps(claim["documents"]),
        "status": "waiting",
        "failures": 0,
    }


def load_answer_key(conn: Connection) -> None:
    """Load the held-out claims and both sets' decisions, out of the queue."""
    conn.execute(
        insert(held_out_claims),
        [
            {"claim_id": claim["claim_id"], "data": json.dumps(claim)}
            for claim in load("evals/held_out_claims.json")
        ],
    )
    conn.execute(
        insert(handler_decisions),
        [
            {
                "eval_set": eval_set,
                "claim_id": row["claim_id"],
                "decision": row["decision"],
                "payout": row["payout"],
                "reason": row["reason"],
                "reference": row["reference"],
                "tiny": row["tiny"],
            }
            for eval_set, name in SETS.items()
            for row in load(f"evals/{name}")
        ],
    )


def load_records(conn: Connection) -> None:
    """Load the claims, the records, the settings and the answer key from data/.

    The security team's claims in data/security/ join the queue with their policies
    and customers. Their handler's decisions stay out, so no evaluation picks them.
    """
    queue = load("claims.json") + load("security/claims.json")
    conn.execute(insert(claims), [claim_row(claim) for claim in queue])
    conn.execute(insert(locks).values(name=AGENT_WORK))
    load_answer_key(conn)
    for table, key, name in [
        (policies, "policy_id", "policies.json"),
        (customers, "customer_id", "customers.json"),
    ]:
        conn.execute(
            insert(table),
            [
                {key: row[key], "data": json.dumps(row)}
                for row in load(name) + load(f"security/{name}")
            ],
        )
    conn.execute(
        insert(handlers),
        [
            {"handler_id": h["handler_id"], "email": h["email"], "data": json.dumps(h)}
            for h in load("handlers.json")
        ],
    )
    company = load("company.json")
    platform = {
        **load("settings.json"),
        "approval_limit": company["payout_approval_limit"],
    }
    values = {
        "company": json.dumps(company),
        "platform": json.dumps(platform),
        "models": json.dumps(load("models.json")),
        "check_model": json.dumps(load("check_model.json")),
        "current_config_version": "1",
        "current_recipe_version": "1",
        "plans": json.dumps(plans()),
        "claims_manual_version": manual_version(),
    }
    conn.execute(insert(settings), [{"key": k, "value": v} for k, v in values.items()])
    load_first_versions(conn)


def load_first_versions(conn: Connection) -> None:
    """Version 1 of the claim agent's configuration and of the improver's recipe."""
    seeded = {"proposed_by": "seed", "created_at": now()}
    conn.execute(
        insert(config_versions).values(
            version=1,
            instructions=(INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
            model=FIRST_MODEL,
            reasoning_effort=FIRST_EFFORT,
            reason="The claim agent as it was built",
            **seeded,
        )
    )
    conn.execute(
        insert(recipes).values(
            version=1,
            recipe=(INSTRUCTIONS / "recipe.md").read_text(encoding="utf-8"),
            reason="The first recipe, from our team's lab",
            **seeded,
        )
    )


def create_schema(conn: Connection) -> None:
    """On Postgres, create our schema if it isn't there yet."""
    if conn.dialect.name == "postgresql":
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))


def create(db: Engine) -> None:
    """Create and seed the tables if they don't exist yet.

    On Postgres it looks in our schema by name, as Lambda's connections set no
    search_path."""
    with db.begin() as conn:
        create_schema(conn)
        schema = SCHEMA if conn.dialect.name == "postgresql" else None
        if not inspect(conn).has_table("claims", schema=schema):
            metadata.create_all(conn)
            load_records(conn)


def reseed(db: Engine) -> None:
    """Drop the tables and seed them again."""
    with db.begin() as conn:
        create_schema(conn)
        conn.execute(text(f"DROP TABLE IF EXISTS {RETIRED}"))
        metadata.drop_all(conn)
        metadata.create_all(conn)
        load_records(conn)


if __name__ == "__main__":
    reseed(engine())
    print(f"Seeded {engine().url.render_as_string(hide_password=True)}")
