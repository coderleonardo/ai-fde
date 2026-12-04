"""UnderCover's records: policies, customers and the instructions."""

import json
from pathlib import Path

from fastapi import APIRouter
from sqlalchemy import select

from backend.auth import AGENT_OR_HANDLER, SIGNED_IN
from backend.db import Db, record, setting
from backend.models import Customer, FoundCustomer, Policy
from backend.tables import customers, policies

router = APIRouter()

INSTRUCTIONS = Path(__file__).parent / "instructions"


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
    "/api/customers/search",
    operation_id="find_customers",
    dependencies=[SIGNED_IN],
)
def find_customers(name: str, db: Db) -> list[FoundCustomer]:
    """Find the customers whose name holds every word given, whatever the case."""
    words = name.lower().split()
    found = []
    for row in db.execute(select(customers.c.data)):
        customer = Customer.model_validate_json(row.data)
        if words and all(word in customer.name.lower() for word in words):
            found.append(customer)
    owned = [json.loads(row.data) for row in db.execute(select(policies.c.data))]

    def policies_of(customer: Customer) -> list[str]:
        return [
            p["policy_id"] for p in owned if p["customer_id"] == customer.customer_id
        ]

    return [FoundCustomer(customer=c, policy_ids=policies_of(c)) for c in found]


@router.get(
    "/api/customers/{customer_id}",
    operation_id="get_customer",
    dependencies=[AGENT_OR_HANDLER],
)
def get_customer(customer_id: str, db: Db) -> Customer:
    """Read a customer and their claim history."""
    return Customer(**record(db, customers, customer_id))
