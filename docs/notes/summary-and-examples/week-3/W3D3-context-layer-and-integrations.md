# W3D3 — Enterprise Context Layer & Integrations

> Turning a business's documents and reference data into machine-usable context for an
> agent, connecting through an MCP gateway, and giving the agent long-term memory.

## Learning objectives

By the end of the day you can:

- Explain the purpose of an enterprise context layer for AI agents.
- Build a context layer from a business's documents and reference data.
- Connect an agent to enterprise systems through an MCP gateway.
- Design an agent's long-term memory with namespaces and strategies.

## Key concepts

### From context engineering to the context layer

Context engineering (Philipp Schmid, 2025): "the right information and tools, in the right
format, at the right time." The **enterprise context layer** (Atlan, 2026) is "the system
that turns knowledge, expertise and norms into machine-usable context for AI." Most of its
pieces are long-standing **data governance**: data dictionaries, procedure manuals, access
controls, lineage.

### Four kinds of context (usually over MCP)

- **What the data means** — data dictionary, glossary, reference data.
- **How the work is done** — procedures and business rules.
- **What the agent may see and do** — permissions and approvals.
- **Where it came from** — source, owner, lineage, review date (provenance).

### Four places data lives, four owners

| Source | Owner | Access |
|---|---|---|
| **Gateway** (rules for tool calls) | security team | agent can't change it; every call goes through it |
| **Context layer** (business data) | business teams | agent reads it as tools through the gateway |
| **Memory** (the agent's notes) | the agent | reads/writes with memory tools; separate per customer |
| **Database** (system of record) | the app & agent | reads/writes through the app's API |

### Long-term memory

Four extraction strategies: **Semantic** (facts), **Preference** (user info), **Summary**
(compressed history), **Episodic** (past task episodes). Partition by **namespace** — per
customer, per session, per concern, e.g. `/actor/{id}/preferences/`. Find the right design
by experiment; simpler is usually better.

### Enterprise MCP architecture

One gateway in front of company APIs, the context layer and external tools (e.g. Jira).
Ask: one authoritative source? read or write? data boundaries? whose permissions?

## Best-practice examples

### Example 1 — UnderCover's context layer from the real `context/` files

The repo already ships the context layer's source files in
[`context/`](../../../../context). Each file stands in for another system at the firm — this
is exactly the "four kinds of context" made concrete:

| File | Holds | Would come from |
|---|---|---|
| [`context/data_dictionary.yaml`](../../../../context/data_dictionary.yaml) | the meaning of each field | the data catalog |
| [`context/glossary.yaml`](../../../../context/glossary.yaml) | the wording's defined terms | the wording, section 12 |
| [`context/plans.yaml`](../../../../context/plans.yaml) | each plan's limits and deductible | policy administration |
| [`context/claim_rules.yaml`](../../../../context/claim_rules.yaml) | filing window, look-back, repeat claims | claims operations |
| [`context/reference_data.yaml`](../../../../context/reference_data.yaml) | outside events, places, products | outside data providers |
| [`context/policy_wording.md`](../../../../context/policy_wording.md) | the contract, by section | the legal team |
| [`context/claims_manual.md`](../../../../context/claims_manual.md) | how handlers work a claim | claims operations |

Note the **provenance** built into [`context/claim_rules.yaml`](../../../../context/claim_rules.yaml):
it records `source.system`, `owner` and `reviewed` date, plus the wording/manual sections
each rule comes from — "where it came from" as data, not folklore.

Why: shipping definitions and rules as governed, versioned files (served as tools) stops
the agent guessing. For example, the wording says the deductible applies once per claim to
specific benefits only — an agent with raw record access could wrongly deduct it from a
Trip Delay payout.

### Example 2 — Design long-term memory with namespaces and a search tool

Per the deck's AgentCore Memory design, namespace per customer and let the agent decide
when to search:

```python
# Namespaces keep each customer's facts and each session's summary apart
RetrieveMemoryRecords(
    namespace="/actor/CUS-3005/preferences/",
    query="reporting style",
)
```

```python
@tool
def recall_customer(customer_id: str, query: str) -> list[str]:
    """Search this customer's long-term memory for facts relevant to the claim."""
    return memory.retrieve(namespace=f"/actor/{customer_id}/facts/", query=query)
```

Why: a namespace per customer keeps memories isolated (a privacy and correctness win), and
exposing recall as a tool is agentic RAG — the agent searches only when a claim depends on
a stored fact. Example from the deck: Oliver Grant's coconut claim in August recalls his
giraffe claim from July. Start with one or two strategies (Summary + Semantic) and add
more only when tests show it helps.

## UnderCover connection

- Brief: [`labs/week3day3_product_CONTEXT.md`](../../../../labs/week3day3_product_CONTEXT.md)
  → `docs/CONTEXT.md`. Five changes: tools from the Gateway (MCP client signed with SigV4),
  the context layer as its own MCP server on Lambda, a complete decision record, memory of
  each customer, and every step shown on the claim page.
- Lab [`labs/week3day3.ipynb`](../../../../labs/week3day3.ipynb): deploy the app and context
  layer to Lambda, recreate the Gateway with both as targets, create Memory (Summary +
  Semantic), run a returning customer's claims so the second recalls the first, then tear
  down. Reference: `git checkout week3day3-end`.

## Pitfalls & best practices

- **Do** serve definitions and rules as governed files with provenance (source, owner,
  review date).
- **Do** namespace memory (per customer/session) and start with one or two strategies.
- **Don't** give the agent raw records without the meaning and rules that govern them.
- **Do** keep the context layer light — prompts stay with the apps; expect change within a
  year.

## References

- Deck: `FDE W3D3.pptx` (extract: [`../_extracted/FDE_W3D3.txt`](../../_extracted/FDE_W3D3.txt)).
- Repo: [`context/`](../../../../context) (all files),
  [`labs/week3day3_product_CONTEXT.md`](../../../../labs/week3day3_product_CONTEXT.md),
  [`labs/week3day3.ipynb`](../../../../labs/week3day3.ipynb).
