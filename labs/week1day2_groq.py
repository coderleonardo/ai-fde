"""Week 1 Day 2 - AI Agent with LangChain + Groq.

We use the `ChatOpenAI` poiting to Groq URL
`ChatOpenAI` do notebook apontado para o endpoint OpenAI-compativel do Groq.

All variables (GROQ_API_KEY) come from the .env file.
"""

import json
import os
import time
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

# Groq connection

load_dotenv(override=True)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_MODEL = "qwen/qwen3.8-27b"

groq_api_key = os.getenv("GROQ_API_KEY")
if groq_api_key:
    print("Groq API key found")
else:
    print("No Groq API key found. Add GROQ_API_KEY to the .env file")

# 
DATA = Path("../data")


def load(name):
    """Read a JSON file."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def get_sample_data(tiny=False, held_out=False):
    """Return a list of claims and decision from the handlers by claim id."""
    claims = load("evals/held_out_claims.json" if held_out else "claims.json")
    decisions = load("evals/held_out_decisions.json" if held_out else "evals/decisions.json")
    if tiny:
        chosen = {decision["claim_id"] for decision in decisions if decision["tiny"]}
        claims = [claim for claim in claims if claim["claim_id"] in chosen]
        decisions = [decision for decision in decisions if decision["tiny"]]
    labels = {decision["claim_id"]: decision for decision in decisions}
    return claims, labels


claims, labels = get_sample_data()
policies = {policy["policy_id"]: policy for policy in load("policies.json")}
policy_wording = (DATA / "policy_wording.md").read_text(encoding="utf-8")

# Prompt and Tools

INSTRUCTIONS = """You are a claims handler at UnderCover Travel Insurance.
Decide the claim you are given, using the policy wording below and the customer's policy record.

Choose one decision:
- approve: the wording covers the claim and the required documents are attached. Work out the payout using section 10.
- decline: the wording does not cover the claim.
- refer: a colleague needs to look at it, because a required document is missing, or the story and the documents disagree, or the wording does not settle the question.
"""

AGENT_SYSTEM_PROMPT = f"""{INSTRUCTIONS}
Use your tools to look up the customer's policy record and to record your decision.

{policy_wording}
"""

recorded = {}


@tool
def get_policy(policy_id: str) -> str:
    """Look up a customer's policy record: the plan, the add-ons, the purchase date, the trip and the travelers."""
    policy = policies.get(policy_id)
    return json.dumps(policy, indent=2) if policy else f"There is no policy {policy_id}"


@tool
def record_decision(claim_id: str, decision: Literal["approve", "decline", "refer"], payout: float, rationale: str) -> str:
    """Record the decision on a claim in the claims system.

    payout is the amount to pay in US dollars, or 0 for a decline or a referral.
    rationale is 2-3 sentences to explain the decision along with the relevant section of the policy.
    """
    recorded[claim_id] = {"decision": decision, "payout": payout, "rationale": rationale}
    return f"Recorded {decision} on {claim_id}"


def make_claim_prompt(claim):
    """The claim alone, as JSON. The agent looks up the policy record for itself."""
    return f"""# Claim

{json.dumps(claim, indent=2)}
"""


# Agent

def build_agent():
    """Create the LangChain agent using Groq."""
    llm = ChatOpenAI(
        model=GROQ_MODEL,
        base_url=GROQ_BASE_URL,
        api_key=groq_api_key,
        timeout=120,
        max_retries=5,
    )
    return create_agent(model=llm, tools=[get_policy, record_decision], system_prompt=AGENT_SYSTEM_PROMPT)


def main():
    """Test the workflow."""
    agent = build_agent()
    claim = claims[0]

    print(f"\nClaim {claim['claim_id']}...\n")
    start = time.time()
    result = agent.invoke({"messages": [{"role": "user", "content": make_claim_prompt(claim)}]})
    elapsed = round(time.time() - start, 1)

    for message in result["messages"][1:]:
        message.pretty_print()

    answer = recorded.get(claim["claim_id"], {"decision": "nothing recorded", "payout": 0.0, "rationale": ""})
    label = labels[claim["claim_id"]]
    print("\n--- Result ---")
    print(f"Agent : {answer['decision']} ${answer['payout']:,.2f}")
    print(f"Handler: {label['decision']} ${label['payout']:,.2f}")
    print(f"Time  : {elapsed} secs")


if __name__ == "__main__":
    main()

# >>> uv run python week1day2_groq.py

# Groq API key found

# Claim CLM-1001...

# ================================== Ai Message ==================================
# Tool Calls:
#   get_policy (pzqb7ktkb)
#  Call ID: pzqb7ktkb
#   Args:
#     policy_id: POL-2001
# ================================= Tool Message =================================
# Name: get_policy

# {
#   "policy_id": "POL-2001",
#   "customer_id": "CUS-3001",
#   "plan": "premium",
#   "add_ons": [],
#   "purchased_on": "2026-04-22",
#   "sold_through": "Meridian Air checkout",
#   "trip": {
#     "destination": "Rome, Italy",
#     "departs_on": "2026-06-10",
#     "returns_on": "2026-06-18",
#     "trip_cost": 3100.0
#   },
#   "travelers": [
#     "Maya Patel"
#   ],
#   "status": "active"
# }
# ================================== Ai Message ==================================

# Based on the policy record:

# - **Plan:** Premium
# - **Trip:** Departs June 10, 2026, Returns June 18, 2026
# - **Traveler:** Maya Patel (matches the claim)

# **Analysis:**

# 1. **Covered trip dates:** The trip ends on June 18, 2026. The incident (cancellation of the return flight) occurred on June 18 — within the covered trip dates.

# 2. **Trip Delay benefit (Section 3):**
#    - **Waiting period for Premium:** 6 hours.
#    - The flight was scheduled to depart at 11:40 on June 18. She was rebooked on a flight departing at 6:55 on June 19.
#    - Delay: From 11:40 on June 18 to 6:55 on June 19 = approximately 19 hours 15 minutes. This exceeds the 6-hour waiting period.
#    - **Cause:** Crew problem — explicitly covered under Section 3.
#    - **Reasonable extra costs for meals, accommodation, and local transport during the delay** are covered up to $800 (Premium maximum). No deductible applies to Trip Delay.

# 3. **Claims:**
#    - Hotel: $245.00
#    - Meals: $95.00
#    - Taxis: $80.00
#    - Total: $420.00

# 4. **Documents:** Receipts for hotel, meals, and taxis are all attached, along with the carrier's cancellation notice confirming the delay andcause (crew availability). All required documents are present.

# 5. **Maximum for Trip Delay (Premium):** $800. The claim of $420 is well within this limit.

# The claim is straightforward and fully supported.
# Tool Calls:
#   record_decision (e44yfzf83)
#  Call ID: e44yfzf83
#   Args:
#     claim_id: CLM-1001
#     decision: approve
#     payout: 420
#     rationale: The trip delay exceeded the Premium 6-hour waiting period (~19 hours 15 minutes), was caused by a crew problem (a covered causeunder Section 3), and all documented expenses (hotel $245, meals $95, taxis $80) are reasonable extra costs incurred during the delay, totaling $420 — within the $800 Plan maximum. The carrier's cancellation notice and itemized receipts are all attached.
# ================================= Tool Message =================================
# Name: record_decision

# Recorded approve on CLM-1001
# ================================== Ai Message ==================================

# I have reviewed claim CLM-1001 and approved it. Here's a summary of the decision:

# **Decision: Approved**
# **Payout: $420.00**

# **Reasoning:**
# 1. **Plan:** Premium (6-hour trip delay waiting period, $800 maximum)
# 2. **Delay duration:** Flight scheduled at 11:40 AM on June 18, rebooked to depart at 6:55 AM on June 19 — a delay of approximately 19 hours and 15 minutes, well over the 6-hour threshold.
# 3. **Covered cause:** The carrier canceled the flight due to a "crew problem" (stated as crew availability), which is explicitly listed as a covered cause under Section 3.
# 4. **Reasonable expenses:** Accommodation ($245.00), meals ($95.00), and local transport ($80.00) — all reasonable extra costs incurred while waiting during the delay.
# 5. **Limit check:** Total of $420.00 is within the $800 Premium Trip Delay maximum.
# 6. **Documentation:** All required documents were attached — the carrier's cancellation notice and itemized receipts for the hotel, meals, andtaxi rides.

# The full claim amount of $420.00 has been approved.

# --- Result ---
# Agent : approve $420.00
# Handler: approve $420.00
# Time  : 63.8 secs