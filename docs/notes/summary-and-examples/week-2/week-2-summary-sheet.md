# Week 2 Summary Sheet — Become an AI Architect

> One-page recap of Week 2, from the official handout, with pointers to the day notes.

## Agent architecture ([W2D1](W2D1-architecture-evals-observability.md))

- **Three traps:** the "Agent for X", human-like agents, and plausible-looking output.
- Start with a business problem you can measure, and a baseline **without** agents.
- Start with one agent; add more only when they measurably improve results.
- **Sub-agents** for: context isolation, an independent check, a cheaper model, parallel
  work, or ring-fenced permissions.
- **Business logic belongs in code** (often as a tool), and so does a fixed workflow.
- Priorities: data science → system design → agent roles and protocols.
- **Team** (a few agents on one task) · **Swarm** (many copies in parallel) · **Fleet**
  (every agent a company runs).
- A2A is for agents across teams/infra; for your own agents, use a tool call.

## Evals and observability ([W2D1](W2D1-architecture-evals-observability.md))

- Three kinds of evals: **direct measurement**, **LLM as a judge**, **human review**.
- A portfolio of metrics, from model metrics to noisier business outcomes.
- **Confusion matrix:** TP/FP/TN/FN. **Precision** = positives that were right;
  **recall** = real positives found.
- **Cost of mistakes:** agree it with the business; track beside LLM cost and latency.
- **Cohen's kappa:** always giving the most common answer scores 0.
- **Observability:** traces, datasets, experiments, scores — in Langfuse or LangSmith.
- LLM-as-judge also emits plausible tokens: ground it with a rubric, a different LLM, or
  a reference answer. Noise: repeat experiments; a proper test needs 1,000+ cases.

## Agentic RAG, MCP and memory ([W2D2](W2D2-agentic-rag-mcp-memory.md))

- **RAG:** chunk, embed, search by meaning, add results to the prompt.
- **Agentic RAG:** the agent writes its own queries and decides how often to search.
- **Retrieval evals:** MRR, precision and recall (recall often matters more); for agentic
  RAG, were the facts found?
- **Fine-tuning** learns general patterns, not facts, and is less common now.
- **MCP:** host, client and server; **stdio** for local, **Streamable HTTP** for remote.
  Its value is tool descriptions an LLM can use. Skip MCP for your own agent's own tools.
  Vet servers for security.
- **Memory:** short-term = conversation history; long-term lasts between conversations
  via tools the agent searches. Kinds: semantic, preference, summary, episodic — start
  with one. "Learning from experience" = the agent rewrites its own markdown/memories;
  the weights stay the same.

## Durable state, human in the loop and swarms ([W2D3](W2D3-durable-state-and-hitl.md), [W2D4](W2D4-agent-swarms.md))

- **Durable execution:** a run that can stop part way and carry on.
- **LangGraph:** state, nodes (Python functions) and edges (fixed or conditional).
  `create_agent` builds a LangGraph graph. **Reducers** combine updates from nodes in a
  super-step.
- **Checkpoints** after every step, on a **thread** per work item, in memory or Postgres.
- After a crash the running node restarts. Don't act twice: **idempotency keys**, check
  the system of record, `durability="sync"`, kill it to test. Rewinding a checkpoint
  doesn't undo outside-world actions.
- **`interrupt()`** pauses for a human; **`Command`** resumes. The node runs again, so
  give side effects their own node. Ask a human above a risk threshold, on a low score,
  or before anything irreversible. Watch for delay and decision fatigue; record what they
  saw, did and when.
- A **dispatcher** can be LangGraph with no LLM: one `Send` per item, capped by
  `max_concurrency`. At scale: 429s, DB connection limits, safe retries with
  `RetryPolicy`. More agents finish sooner, but the slowest item sets the clock.

## Self-improvement ([W2D5](W2D5-self-improvement-rsi.md))

- The **improver** reads results and proposes a change to the prompt, model or reasoning
  effort. A human approves and evals decide.
- **Keep or roll back:** keep when one measure improves beyond the noise and nothing gets
  much worse.
- **Limits:** floors on key measures, a budget, permitted models, human approval.
- **Decide on held-out data**, or you overfit to what the improver sees.
- **Recursive:** the improver also improves its own recipe.
- **Decision models** (e.g. Jev) pick a grade instead of generating text — fast, cheap
  judges.

## References

- Handout: `Week 2 Handout.pdf` (extract: [`../_extracted/Week_2_Handout.txt`](../../_extracted/Week_2_Handout.txt)).
- Day notes: [W2D1](W2D1-architecture-evals-observability.md) ·
  [W2D2](W2D2-agentic-rag-mcp-memory.md) · [W2D3](W2D3-durable-state-and-hitl.md) ·
  [W2D4](W2D4-agent-swarms.md) · [W2D5](W2D5-self-improvement-rsi.md).
