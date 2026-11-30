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

### What a context layer is

An agent with access to every record still doesn't know what the records mean or how the
business works. UnderCover's policy wording says the deductible applies once per claim, and
only to Baggage and Personal Effects and to Emergency Medical. An agent that can read every
claim and every policy can still take the deductible off a Trip Delay payout, because nothing
in the records says it shouldn't.

The enterprise context layer is the system that gives the agent that missing knowledge. It
collects what a business knows about its own data and work (definitions, rules, procedures,
who may do what, and where each piece came from), keeps it governed and up to date, and serves
it to the agent at run time, usually as MCP tools. The agent looks things up when it needs
them instead of guessing or having everything pasted into the prompt.

The idea grew out of context engineering. Philipp Schmid (June 2025) described context
engineering as giving the model "the right information and tools, in the right format, at the
right time", and listed its pieces: instructions, the user prompt, available tools, short- and
long-term memory, retrieved information and structured output. Atlan (June 2026) defined the
enterprise context layer as "the system that turns knowledge, expertise, and norms into
machine-usable context for AI". Context engineering is what we do for one agent's call; the
context layer is the business-wide source that many agents draw from.

Most of it isn't new. Data dictionaries, procedure manuals, access controls and lineage are
long-standing data governance. What changes is that an agent, not only a person, now reads
them, so they have to be precise, current and reachable as tools.

### Four kinds of context

A context layer answers four questions for the agent:

| Kind of context | The question it answers | Typical sources | In UnderCover |
|---|---|---|---|
| What the data means | What does this field or term mean? | data dictionary, glossary, reference data | the data dictionary, glossary, plans and reference data |
| How the work is done | What are the rules and the procedure? | procedures and business rules | the claims manual and the claim rules |
| What the agent may see and do | Is this allowed? | permissions and approvals | the Gateway's Policy, the agent's IAM role and the approval limit (W3D2) |
| Where it came from | Can I trust this, and who owns it? | source, owner, lineage, review date (provenance) | each file's source system, owner and review date |

Gartner (June 2026) describes it in three parts instead: semantics (what the data means),
provenance (where it came from) and operational state, meaning a single trusted "golden
record" per customer and per product, which is the job of master data management. The two
views agree; Gartner adds that the agent also needs one agreed version of each key record.

In UnderCover, three of the four kinds live in the context layer, and the fourth, what the
agent may see and do, lives in the Gateway from W3D2.

### How the agent reaches it

In the course the context layer is its own service: an MCP server that serves the seven files
in `context/` (Example 1). Every tool is read-only, and each answer names the file it came from
with that file's source system, owner and review date:

- `lookup_term(term)`: a term's definition and the sections of the wording it comes from
- `describe_fields(record)`: what each field of a claim, a policy or a previous claim means
- `get_plan(plan)`: a plan's limits, waiting periods and deductible, and which benefits the
  deductible applies to
- `get_claim_rules()`: the filing window, the look-back and the repeat-claim rules
- `search_reference_data(query)`: facts about outside events, places and products
- `search_documents(query)` and `read_section(document, number)`: the policy wording and the
  claims manual, split into numbered sections so the agent reads only the one it needs

It runs on Lambda behind the Gateway as the `undercover-context` target. Its Function URL uses
IAM auth, so only callers allowed to invoke it, the Gateway among them, can reach it.

### How it differs from RAG, memory and the database

The context layer is easy to confuse with the other places an agent gets data from:

- RAG is a way of retrieving text by meaning. The context layer may use search inside, but
  what defines it is governed content with an owner and a source, served as specific tools.
- Memory is the agent's own notes, written by the agent from its conversations. The context
  layer is written by the business and the agent only reads it.
- The database is the system of record for the work itself (claims, payments). The context
  layer says what that data means and what the rules are; it holds no claims.

The table below shows each source with its owner.

### Four places data lives, four owners

| Source | Owner | Access |
|---|---|---|
| Gateway (rules for tool calls) | security team | agent can't change it; every call goes through it |
| Context layer (business data) | business teams | agent reads it as tools through the gateway |
| Memory (the agent's notes) | the agent | reads/writes with memory tools; separate per customer |
| Database (system of record) | the app & agent | reads/writes through the app's API |

At a client, the context layer usually already exists in part, in a data catalog. The main
products, such as Atlan, Collibra, Alation and DataHub (which work across many platforms) and
Snowflake Horizon Catalog, Databricks Unity Catalog, Google Cloud Knowledge Catalog, Microsoft
Fabric IQ and the Palantir Ontology (each tied to its own platform), mostly cover all four kinds
of context, and several serve them over MCP, some still in preview. We check what the client
has before building one.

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

Why: shipping definitions and rules as governed, versioned files, served as tools, stops the
agent guessing. This is what prevents the deductible mistake from the start of the note: the
agent calls `get_plan` and sees which benefits the deductible applies to, instead of
inferring it from the records.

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
