# W2D2 — Agentic RAG, MCP & Memory

> Retrieval that the agent drives itself, the Model Context Protocol for tools, and
> giving the agent long-term memory.

## Learning objectives

By the end of the day you can:

- Define RAG and Agentic RAG.
- Lay out MCP architecture and compare transports.
- Decide whether to use MCP with your agent.
- Create an agent with long-term memory using Agentic RAG over MCP.

## Key concepts

### RAG vs Agentic RAG

- **Standard RAG:** search once, with the user's question, before the model is called.
  This is **semantic search**, in three steps:
  1. **Chunk** — split the documents into passages a few hundred words long.
  2. **Embed** — an embedding model turns each chunk into a vector of numbers.
  3. **Search** — embed the question and find the nearest chunks in a vector database,
     then add them to the prompt.
- **Agentic RAG:** the agent decides *when* to search and *what* to search for, using
  search as a tool:
  1. **Writes its own queries** — rephrases the question or splits it into several
     searches.
  2. **Searches as needed** — follows up on what it finds, or skips the search.
  3. **Checks the results** — searches again when the passages miss the point.

  ```mermaid
  flowchart LR
    Q[User question] --> A[Agent]
    A -->|writes a query| T[Search tool<br/>semantic search]
    T -->|passages| A
    A -->|loops until satisfied| A
    A --> Ans[Answer]
  ```

- **With a sub-agent:** add a **research agent** when your evals show it helps:
  1. **Many sources** — it searches a database, a vector store and the web.
  2. **Context isolation** — only the findings come back to the main agent, not the raw
     results.
  3. **Deep research** — several research agents can run in parallel.

  ```mermaid
  flowchart LR
    Q[User question] --> A[Main agent]
    A -->|delegates| R[Research agent]
    R --> S1[SQL query]
    R --> S2[Semantic search]
    R --> S3[Web search]
    S1 --> R
    S2 --> R
    S3 --> R
    R -->|findings only| A
    A --> Ans[Answer]
  ```

### Retrieval evals

Score the search, not just the answer: precision, recall, **MRR** (how high the first
relevant chunk ranks). For agentic RAG: were the relevant facts retrieved? what did it
search for and how often? cost and latency per extra search.

### RAG vs Agentic RAG vs fine-tuning

- **Traditional RAG:** simple, fast, cheap, easy to eval — but searches once.
- **Agentic RAG:** more powerful and accurate, multiple sources — higher cost/latency.
- **Fine-tuning:** learns a general skill, cheaper/faster at inference — costly to train,
  needs retraining; now rare for facts.

### MCP — the Model Context Protocol

"USB-C for AI." An **open standard for connecting AI applications to tools and data,
launched by Anthropic in 2024 and given to the Linux Foundation in 2025** — its power is
in that adoption. A server offers **tools, resources and prompts** (tools dominate).

**The three layers — host, client, server:**

- **Host** — the AI application you run: Claude Code, ChatGPT, or your own agent. It's
  where the model and the conversation live.
- **Client** — the connector *inside* the host that speaks the MCP protocol. The host
  runs **one client per server** it connects to (three servers → three clients).
- **Server** — the process that exposes the tools, run by you locally or by someone else
  remotely. Each client talks to exactly one server.

Between a client and its server there are just **two operations**: (1) **list** the
server's tools with their natural-language descriptions, so the model knows what's
available, and (2) **call** a tool and get the result back.

```mermaid
flowchart LR
  subgraph Host["Host (Claude Code / your agent)"]
    C1[MCP client]
    C2[MCP client]
    C3[MCP client]
  end
  C1 -->|stdio| S1[MCP server<br/>local process]
  C2 -->|stdio| S2[MCP server<br/>local process]
  C3 -->|Streamable HTTP| S3[MCP server<br/>remote, at a URL]
  S3 --> API[(someone's API)]
```

The two transports a client uses to reach its server:

- **stdio** for a local process the client launches (it talks over standard input/output).
- **Streamable HTTP** for a server at a URL (replaced SSE; supports OAuth sign-in).

A server is described by a little config the host understands — see Example 1 below for
the `stdio` and Streamable HTTP forms.

**Three common uses** (each connects AI to someone else's tools):

1. **AI apps to integrations** — ChatGPT/Claude on web and desktop with Canva, Figma or
   Notion.
2. **Your own agents to others' tools** — e.g. the Qdrant memory server in today's lab.
3. **Coding agents to new capabilities** — e.g. Claude Code and the Playwright browser
   server.

A fourth, **less common**, is **building your own MCP server** to share your tools with
other people's agents and apps.

**Benefits and downsides** — what to weigh up before adding a server:

| Benefits | Downsides |
|---|---|
| **Huge ecosystem** — most products now publish a server | **Context cost** — every tool definition takes up context |
| **Works in any host** — one server serves every MCP app | **Security risks** — results can carry injected instructions |
| **Supports authentication** — remote servers sign users in with OAuth | **Uneven quality** — servers vary in quality and upkeep |
| **Any language** — a Python agent can use a Node server | **Sometimes overkill** — "Skills" can be simpler for coding agents |

**If a tool is only for your own agent, you usually don't need MCP** — a plain tool call
is simpler.

### Agent memory

- **Short-term:** the conversation history, sent every turn.
- **Long-term:** saved across sessions in a store the agent searches with a tool.

**The four kinds of long-term memory in AWS AgentCore** (the "extraction strategies" you
meet again in [W3D3](../week-3/W3D3-context-layer-and-integrations.md)) — each is a
different way of turning raw conversations into something worth keeping:

| Kind | What it stores | Example for a claims agent |
|---|---|---|
| **Semantic** | facts drawn from conversations | "Policy POL-2001 is a premium plan with no add-ons" |
| **Preference** | what each user prefers | "This handler wants the policy section cited in every rationale" |
| **Summary** | a running, compressed summary of each session | "Reviewed 6 claims; 2 referred for missing receipts" |
| **Episodic** | past tasks and their outcomes (actions → result) | "Approved a trip-delay claim like this one; handler agreed" |

Two design choices that come with it (previewed here, built in Week 3):

- **Namespaces** partition memory — per customer, per session or per concern, e.g.
  `/actor/{actorId}/preferences/` — so one handler's preferences never leak into
  another's.
- **Pick strategies by evidence.** Start with **one** kind and add more only when a
  business metric justifies it; simpler is usually better. For UnderCover, *semantic*
  (the facts a claim depends on) is the one that earns its place first — it's what today's
  lab stores and searches.

## Best-practice examples

### Example 1 — Connect an MCP server by transport

Two ways the deck shows, as config the host understands:

```jsonc
// stdio: the client launches a local process (today's Qdrant memory server)
{ "memory":  { "command": "uvx", "args": ["mcp-server-qdrant"] } }
// Streamable HTTP: a remote server at a URL, with OAuth if needed
{ "docs":    { "url": "https://mcp.context7.com/mcp" } }
```

Why: pick **stdio** for local dev tools and **Streamable HTTP** for shared/remote
services. Note the security caveat — treat tool results as untrusted (prompt-injection
is covered in [W3D2](../week-3/W3D2-security-guardrails-api-gateways.md)).

### Example 2 — Agentic RAG: let the agent search its memory with a tool

Rather than retrieving once up front, expose search/save as tools and let the agent
decide. This is the day's pattern, in the repo's `@tool` + `create_agent` style
([`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py)):

```python
@tool
def search_memory(query: str) -> list[str]:
    """Search long-term memory for facts relevant to the query."""
    return qdrant.search(query, limit=5)   # semantic search over stored facts


@tool
def save_memory(fact: str) -> str:
    """Store a fact in long-term memory for future claims."""
    qdrant.upsert(fact)
    return "saved"


agent = create_agent(
    model=model(),
    tools=[search_memory, save_memory, calculate_payout],
    system_prompt="Search memory when a claim depends on a fact you may have stored.",
)
```

Why: the agent rephrases and repeats searches as needed, and only the findings enter its
context. Evaluate it with a `found_fact` metric on the claims that need a stored fact.

## UnderCover connection

- Lab [`labs/week2day2.ipynb`](../../../../labs/week2day2.ipynb) runs the **Qdrant MCP
  server** over stdio, teaches the agent 33 facts, then asks again in a new conversation —
  long-term memory via Agentic RAG over MCP. Experiments compare the payout tool alone vs
  the payout tool + memory.
- `langchain-mcp-adapters` is already a dependency in
  [`pyproject.toml`](../../../../pyproject.toml).

## Pitfalls & best practices

- **Do** evaluate retrieval separately from the final answer.
- **Do** start with one kind of long-term memory; add more only when evals justify it.
- **Don't** wrap your own single-agent tools in MCP just because you can — use a tool
  call.
- **Treat** MCP tool output as untrusted input.

## References

- Deck: `FDE W2D2.pptx` (extract: [`../_extracted/FDE_W2D2.txt`](../../_extracted/FDE_W2D2.txt)).
- Repo: [`labs/week2day2.ipynb`](../../../../labs/week2day2.ipynb),
  [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py), [`pyproject.toml`](../../../../pyproject.toml).
