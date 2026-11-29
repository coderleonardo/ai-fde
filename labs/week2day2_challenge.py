"""Week 2 Day 2 - stretch challenge: retrieval as a sub-agent, called as a tool.

The notebook gives the UnderCover agent `qdrant-find` directly, so retrieval shares the
main agent's context. Here we move retrieval into its own **research sub-agent** that
holds three tools:

- `qdrant-find` from the Qdrant MCP server (search the shared knowledge base by meaning),
- `read_customer_notes` and `add_customer_note` (a Markdown memory per customer).

The UnderCover agent sees none of those. It gets a single tool, `research`, that takes a
plain-language request and returns only the findings. That is the point of a sub-agent:
the raw tool chatter stays with the researcher (context isolation), and the main agent
reads a clean summary.

Model: Groq, like labs/week1day2_groq.py. All keys come from the .env file.

Run it:  uv run python week2day2_challenge.py
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import ToolRetryMiddleware
from langchain_core.tools import tool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import ChatOpenAI

from week2day1_payout import Benefit, Line, Payout, work_out_payout

# --- Groq connection (same as labs/week1day2_groq.py) ---

load_dotenv(override=True)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_MODEL = "qwen/qwen3.8-27b"

groq_api_key = os.getenv("GROQ_API_KEY")
print("Groq API key found" if groq_api_key else "No Groq API key found. Add GROQ_API_KEY to the .env file")


def model() -> ChatOpenAI:
    """The Groq model, keyed from the environment."""
    return ChatOpenAI(model=GROQ_MODEL, base_url=GROQ_BASE_URL, api_key=groq_api_key, timeout=120, max_retries=5)


# --- Data (the even-harder claims, as in the notebook) ---

EVEN_HARDER = Path("../data/evals/even_harder")
DATA = Path("../data")


def load(name):
    """Read one of the even-harder JSON files."""
    return json.loads((EVEN_HARDER / name).read_text(encoding="utf-8"))


claims = load("claims.json")
labels = {decision["claim_id"]: decision for decision in load("decisions.json")}
policies = {policy["policy_id"]: policy for policy in load("policies.json")}
policy_wording = (DATA / "policy_wording.md").read_text(encoding="utf-8")

# The facts the agent may need to look up (storms, devices, dive sites, ...).
knowledge = json.loads((DATA / "knowledge.json").read_text(encoding="utf-8"))

# One local Qdrant folder. Qdrant local locks it, so only ONE client may open it at a
# time — never run this alongside the notebook's kernel over the same folder.
MEMORY_PATH = str(Path("qdrant_data").resolve())
COLLECTION = "memory"
QDRANT_ARGS = ["--python", "3.12.12", "mcp-server-qdrant@0.8.1"]

# --- Per-customer memory: one Markdown file per customer ---

NOTES = Path("customer_notes")
NOTES.mkdir(exist_ok=True)


@tool(parse_docstring=True)
def read_customer_notes(customer_id: str) -> str:
    """Read the saved notes for one customer.

    Args:
        customer_id: The customer's id, such as CUS-3001
    """
    path = NOTES / f"{customer_id}.md"
    return path.read_text(encoding="utf-8") if path.exists() else f"No notes yet for {customer_id}"


@tool(parse_docstring=True)
def add_customer_note(customer_id: str, note: str) -> str:
    """Add one note to a customer's file, for future claims.

    Args:
        customer_id: The customer's id, such as CUS-3001
        note: One short line to remember about this customer
    """
    path = NOTES / f"{customer_id}.md"
    with path.open("a", encoding="utf-8") as file:
        file.write(f"- {note}\n")
    return f"Noted for {customer_id}"


# --- The claim tools the main agent keeps for itself ---

recorded: dict[str, dict] = {}


@tool(parse_docstring=True)
def record_decision(claim_id: str, rationale: str, decision: Literal["approve", "decline", "refer"], payout: float) -> str:
    """Record the decision on a claim in the claims system.

    Args:
        claim_id: The claim's id
        rationale: 2-3 sentences to explain the decision along with the relevant section of the policy
        decision: The decision on the claim
        payout: The amount to pay in US dollars, or 0 for a decline or a referral
    """
    if claim_id in recorded:
        return f"A decision is already recorded on {claim_id}, and decisions are final"
    if decision == "approve" and payout <= 0:
        return "An approval needs a payout above zero"
    recorded[claim_id] = {"decision": decision, "payout": payout, "rationale": rationale}
    return f"Recorded {decision} on {claim_id}"


@tool(parse_docstring=True)
def calculate_payout(policy_id: str, benefit: Benefit, lines: list[Line], paid_by_others: float = 0.0) -> Payout:
    """Work out the payout on an approved claim with UnderCover's payout rules.

    Args:
        policy_id: The customer's policy id
        benefit: The benefit the claim is paid under
        lines: The covered items and expenses, one line each, with excluded ones left out
        paid_by_others: Anything a carrier, hotel or other party already paid for the same loss

    Returns:
        The calculation, the payout and whether it needs sign-off
    """
    return work_out_payout(policies[policy_id], benefit, lines, paid_by_others)


# --- Prompts ---

INSTRUCTIONS = """You are a claims handler at UnderCover Travel Insurance.
Decide the claim you are given, using the policy wording below and the customer's policy record.

Choose one decision:
- approve: the wording covers the claim and the required documents are attached. Work out the payout using section 10.
- decline: the wording does not cover the claim.
- refer: a colleague needs to look at it, because a required document is missing, or the story and the documents disagree, or the wording does not settle the question.

Use your tools to record your decision.
"""

PAYOUT_TOOL_LINE = "Use the payout tool to work out the payout on an approved claim, and record the payout it returns.\n"

RESEARCH_LINE = (
    "Before you decide, if the claim mentions a product, event, place or customer you need to know more about, "
    "call the research tool with a plain-language request and use what it reports back.\n"
)

RESEARCHER_INSTRUCTIONS = """You are a research assistant for a claims handler.
You are given one request. Use your tools to answer it:
- qdrant-find searches a shared knowledge base (news, a device catalogue, notes on places and operators) by meaning.
- read_customer_notes and add_customer_note are the handler's memory about a specific customer.
Report back only the facts you found, in a few short lines. If you found nothing, say so plainly.
"""


def make_user_prompt(claim: dict) -> str:
    """The customer's policy record and the claim, as JSON."""
    policy = policies[claim["policy_id"]]
    return f"# Policy record\n\n{json.dumps(policy, indent=2)}\n\n# Claim\n\n{json.dumps(claim, indent=2)}\n"


# --- Build the sub-agent and wrap it as one tool ---


def mcp_text(result) -> str:
    """Flatten an MCP tool result to a plain string."""
    if not result:
        return ""
    if isinstance(result, str):
        return result
    try:
        return "\n".join(block["text"] for block in result if block.get("text"))
    except (TypeError, AttributeError, KeyError):
        return str(result)


async def build_agent(find_tool):
    """Create the research sub-agent and the UnderCover agent that calls it as a tool.

    `find_tool` is the read-only qdrant-find tool, loaded from an already-open MCP session
    by the caller, so the Qdrant folder is opened once and not relaunched per call.
    """

    # Wrap qdrant-find so a miss returns non-empty content. Groq rejects an empty
    # role:tool message, so the tool must never return an empty string.
    @tool("qdrant-find")
    async def qdrant_find(query: str) -> str:
        """Search the shared knowledge base by meaning and return what was found."""
        result = await find_tool.ainvoke({"query": query})
        return mcp_text(result) or "No matching facts found in memory."

    researcher = create_agent(
        model=model(),
        tools=[qdrant_find, read_customer_notes, add_customer_note],
        system_prompt=RESEARCHER_INSTRUCTIONS,
        middleware=[ToolRetryMiddleware(max_retries=3)],
    )

    @tool
    async def research(request: str) -> str:
        """Ask the research assistant to look something up (a product, event, place or customer).

        Pass a plain-language request; it returns the facts it found, nothing else.
        """
        result = await researcher.ainvoke({"messages": [{"role": "user", "content": request}]})
        return result["messages"][-1].text  # only the findings cross back to the main agent

    # The UnderCover agent never sees qdrant-find or the notes tools, only `research`.
    return create_agent(
        model=model(),
        tools=[record_decision, calculate_payout, research],
        system_prompt=f"{INSTRUCTIONS}{PAYOUT_TOOL_LINE}{RESEARCH_LINE}\n{policy_wording}\n",
        middleware=[ToolRetryMiddleware(max_retries=3)],
    )


async def seed_memory():
    """Store the knowledge-base facts in Qdrant, once, through a writable MCP session.

    A marker file records that the folder is seeded so a second run doesn't re-store.
    The writable session is fully closed before the read-only one opens, so the two
    never hold the Qdrant lock at the same time.
    """
    marker = Path(MEMORY_PATH) / ".seeded"
    if marker.exists():
        print(f"Memory already seeded ({len(knowledge)} facts).")
        return

    write_client = MultiServerMCPClient(
        {"memory": {"transport": "stdio", "command": "uvx", "args": QDRANT_ARGS,
                    "env": {"QDRANT_LOCAL_PATH": MEMORY_PATH, "COLLECTION_NAME": COLLECTION}}}
    )
    print(f"Seeding memory with {len(knowledge)} facts...")
    async with write_client.session("memory") as session:
        tools = {t.name: t for t in await load_mcp_tools(session)}
        store = tools["qdrant-store"]
        for entry in knowledge:
            await store.ainvoke({"information": entry["fact"]})
    marker.write_text("ok")
    print("Memory seeded.")


async def main():
    """Seed the memory, then run the agent on one claim and compare with the handler."""
    await seed_memory()

    # One read-only session, kept open for the whole run, so qdrant-find reuses it
    # instead of relaunching the server (and colliding on the Qdrant lock) per call.
    read_client = MultiServerMCPClient(
        {"memory": {"transport": "stdio", "command": "uvx", "args": QDRANT_ARGS,
                    "env": {"QDRANT_LOCAL_PATH": MEMORY_PATH, "COLLECTION_NAME": COLLECTION, "QDRANT_READ_ONLY": "true"}}}
    )
    async with read_client.session("memory") as session:
        tools = {t.name: t for t in await load_mcp_tools(session)}
        agent = await build_agent(tools["qdrant-find"])

        claim = claims[0]
        print(f"\nDeciding {claim['claim_id']}...\n")
        await agent.ainvoke({"messages": [{"role": "user", "content": make_user_prompt(claim)}]})

    answer = recorded.get(claim["claim_id"], {"decision": "refer", "payout": 0.0, "rationale": "Nothing recorded"})
    label = labels[claim["claim_id"]]
    print("\n--- Result ---")
    print(f"Agent  : {answer['decision']} ${answer['payout']:,.2f}")
    print(f"Handler: {label['decision']} ${label['payout']:,.2f}")
    print(f"Why    : {answer['rationale']}")


if __name__ == "__main__":
    asyncio.run(main())
