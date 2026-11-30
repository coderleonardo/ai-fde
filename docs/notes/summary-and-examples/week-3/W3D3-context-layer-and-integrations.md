# W3D3: Enterprise Context Layer & Integrations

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

Context engineering (Philipp Schmid, 2025) is "the right information and tools, in the right
format, at the right time." The enterprise context layer (Atlan, 2026) is "the system
that turns knowledge, expertise and norms into machine-usable context for AI." Most of its
pieces are long-standing data governance: data dictionaries, procedure manuals, access
controls, lineage.

### Four kinds of context (usually over MCP)

- What the data means: data dictionary, glossary, reference data.
- How the work is done: procedures and business rules.
- What the agent may see and do: permissions and approvals.
- Where it came from: source, owner, lineage, review date (provenance).

### Four places data lives, four owners

| Source | Owner | Access |
|---|---|---|
| Gateway (rules for tool calls) | security team | agent can't change it; every call goes through it |
| Context layer (business data) | business teams | agent reads it as tools through the gateway |
| Memory (the agent's notes) | the agent | reads/writes with memory tools; separate per customer |
| Database (system of record) | the app & agent | reads/writes through the app's API |

### Long-term memory

Short-term memory is the conversation history the agent sees in one session. Everything that
lasts between sessions is long-term memory. The agent doesn't write memories directly: it saves
events (what happened in a conversation or a task), and a memory service turns those events
into memory records in the background, using one or more extraction strategies. AgentCore
Memory offers four:

| Type | What it keeps | What it's for | Example, a support agent | Example, UnderCover |
|---|---|---|---|---|
| Semantic | facts extracted from conversations | knowing stable facts about a customer or a subject | the customer's setup | facts about each customer, under `/customers/{actorId}/facts/` |
| Preference | information about the user: their preferences and choices | adapting how the agent answers each person | the customer prefers a summary first | not used |
| Summary | a compressed account of what has happened | picking up a past session without replaying it | a summary of each call | a summary of each claim, under `/customers/{actorId}/claims/{sessionId}/` |
| Episodic | past task episodes: the actions taken and their outcomes | learning from how earlier, similar tasks went | specific issues and their fixes | not used |

Each strategy writes under a namespace, and we partition memory with those namespaces: per
customer, per session or per concern, e.g. `/actor/{actorId}/preferences/` and
`/actor/{actorId}/session/{sessionId}/summary/`. The namespace is also the access boundary.
The agent searches only inside the current customer's namespace (e.g.
`RetrieveMemoryRecords(namespace="/actor/42/preferences/", query="reporting style")`), so the
same search for another customer finds nothing.

We pick the design by experiment: we try the strategies against the business metric and keep
the one that performs best. Simpler is usually better, which is why UnderCover uses only two
of the four. We add another kind only when a test shows it helps.

The main memory products differ in what they offer. AgentCore Memory (AWS) and Memory Bank
(Google Cloud) are managed services, while Zep, Mem0, Letta, Cognee and the LangGraph store
with LangMem are open source. Their support for facts and preferences, summaries, episodes, a
knowledge graph and a LangGraph integration varies, and some of it is limited to a paid plan or
a preview, so we check the current offer before choosing.

### Enterprise MCP architecture

We put one MCP gateway (AgentCore Gateway in this course) in front of everything the agent
uses, with the Policy and Identity attached to it. The agent needs only one MCP client, and
behind the gateway sit three kinds of tools: the company's APIs (tools from their OpenAPI
document), the context layer (definitions and procedures as tools), and external tools and
integrations such as Jira. Memory sits beside them, split by namespace into facts about each
customer, a summary of each session and notes for each handler.

Before we build, we answer four questions about the architecture. For each, the table gives
the question to ask and how UnderCover answers it:

| Concern | The question we ask | UnderCover's answer |
|---|---|---|
| Systems of record | Where does each record live? | the agent reads policies, customers and claims through the app's API |
| Read and write access | What can the agent change? | its only writes are a decision and a payment, both checked by the app |
| Data boundaries | Where may the data go? | manual section 11 keeps a customer's data on their own claims and inside the platform |
| Permissions | Whose access does it use? | the agent has its own IAM role and API key, and the Gateway's Policy checks every call |

In practice these questions lead to more specific ones, which we ask the client's teams:

- Is there one authoritative source for each piece of data, or do two systems disagree?
- Which actions are reads and which are writes, and does every write go through a system
  that checks it?
- What personal or confidential data does the agent see, and may any of it leave the platform
  or reach the model provider?
- Does the agent act with its own identity or with the user's? If it acts for a user, is it
  limited to what that user may do?
- Who owns each source (security for the gateway rules, the business for the context layer),
  and who may change it?

If we can't answer one of these clearly, that's a gap to close before the agent gets access.

## Best-practice examples

### Example 1: UnderCover's context layer from the real `context/` files

The repo already ships the context layer's source files in
[`context/`](../../../../context). Each file stands in for another system at the firm. This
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

Note the provenance built into [`context/claim_rules.yaml`](../../../../context/claim_rules.yaml):
it records `source.system`, `owner` and `reviewed` date, plus the wording/manual sections
each rule comes from, which is "where it came from" as data, not folklore.

Why: shipping definitions and rules as governed, versioned files (served as tools) stops
the agent guessing. For example, the wording says the deductible applies once per claim to
specific benefits only, so an agent with raw record access could wrongly deduct it from a
Trip Delay payout.

### Example 2: Design long-term memory with namespaces and a search tool

Per the deck's AgentCore Memory design, we namespace per customer and let the agent decide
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
exposing recall as a tool is agentic RAG, since the agent searches only when a claim depends on
a stored fact. The deck's example is Oliver Grant's coconut claim in August recalling his
giraffe claim from July. We start with one or two strategies (Summary + Semantic) and add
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

- Do serve definitions and rules as governed files with provenance (source, owner,
  review date).
- Do namespace memory (per customer/session) and start with one or two strategies.
- Don't give the agent raw records without the meaning and rules that govern them.
- Do keep the context layer light; prompts stay with the apps and we expect change within a
  year.

## References

- Deck: `FDE W3D3.pptx` (extract: [`../_extracted/FDE_W3D3.txt`](../../_extracted/FDE_W3D3.txt)).
- Repo: [`context/`](../../../../context) (all files),
  [`labs/week3day3_product_CONTEXT.md`](../../../../labs/week3day3_product_CONTEXT.md),
  [`labs/week3day3.ipynb`](../../../../labs/week3day3.ipynb).
