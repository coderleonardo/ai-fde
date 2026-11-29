"""UnderCover's records: policies, customers, documents and instructions."""

import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection

from backend.auth import AGENT, AGENT_OR_HANDLER
from backend.db import Db, record, setting
from backend.models import (
    Customer,
    Policy,
    Section,
    SectionText,
)
from backend.tables import customers, policies

router = APIRouter()

INSTRUCTIONS = Path(__file__).parent / "instructions"
DOCUMENTS = {"wording": "policy_wording", "manual": "claims_manual"}


def sections(db: Connection, document: str) -> list[SectionText]:
    """Split the wording or the manual into its numbered sections, or raise a 404."""
    if document not in DOCUMENTS:
        raise HTTPException(404, f"No document {document}")
    chunks = re.split(r"^## ", setting(db, DOCUMENTS[document]), flags=re.MULTILINE)
    return [
        SectionText(
            document=document,
            number=int(chunk.split(".", 1)[0]),
            title=chunk.splitlines()[0],
            text=f"## {chunk.strip()}",
        )
        for chunk in chunks[1:]
    ]


@router.get(
    "/api/policies/{policy_id}",
    operation_id="get_policy",
    dependencies=[AGENT_OR_HANDLER],
)
def get_policy(policy_id: str, db: Db) -> Policy:
    """Read a policy with its plan's limits and its add-ons."""
    policy = record(db, policies, policy_id)
    plans = json.loads(setting(db, "plans"))
    plan = next(p for p in plans["plans"] if p["plan"] == policy["plan"])
    add_ons = [a for a in plans["add_ons"] if a["add_on"] in policy["add_ons"]]
    return Policy(
        **{**policy, "plan": plan, "add_ons": add_ons},
        deductible_applies_to=plans["deductible_applies_to"],
    )


@router.get(
    "/api/customers/{customer_id}",
    operation_id="get_customer",
    dependencies=[AGENT_OR_HANDLER],
)
def get_customer(customer_id: str, db: Db) -> Customer:
    """Read a customer and their claim history."""
    return Customer(**record(db, customers, customer_id))


@router.get(
    "/api/documents/{document}/sections",
    operation_id="list_sections",
    dependencies=[AGENT],
)
def list_sections(document: str, db: Db) -> list[Section]:
    """List the numbered sections of the policy wording or the claims manual."""
    return [Section(number=s.number, title=s.title) for s in sections(db, document)]
