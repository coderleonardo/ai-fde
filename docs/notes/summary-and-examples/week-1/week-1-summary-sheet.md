# Week 1 Summary Sheet — Become an AI Engineer

> One-page recap of Week 1, from the official handout, with pointers to the day notes.

## The map of Week 1

```
LLMs ── Model selection & cost ── Coding agents & the ADLC
  │            │                          │
  └── Agents and harnesses ── Open-weight & local models ── Harness engineering
```

## LLMs ([W1D2](W1D2-frontier-llms-and-agents.md))

- Three layers: the **model** (GPT, Claude), the **platform** (OpenRouter, Bedrock) and
  the **product** (ChatGPT, Claude Code).
- Six tricks from GPT to ChatGPT: autoregression, chat, reasoning, the illusion of
  memory, context, tools.
- **Stateless:** each call starts fresh; memory is the history sent again.
- **Tokens** are chunks of a few letters; the **context window** limits input + output.
- **Structured outputs:** a Pydantic class, rationale first so the model reasons before
  it decides.
- **METR time horizon:** how long a task, in human hours, models can do 50% of the time.

## Agents and harnesses ([W1D2](W1D2-frontier-llms-and-agents.md), [W1D5](W1D5-harness-engineering.md))

- **Agent = Model + Harness** = an LLM with tools in a loop to achieve a goal.
- **Tool calling:** the model asks; your code runs the tool and returns the result.
- Frameworks run the loop and tools: LangChain `create_agent` with `@tool`.
- A fixed workflow? One LLM call can beat an agent on speed and cost.
- **Context engineering (2025):** instructions, memory, history, retrieved data, tools,
  prompt, output format.
- **Harness engineering (2026):** context, workflow, state, sub-agents, permissions,
  observability, self-improvement.
- **Build or buy:** direct calls → `create_agent` → Deep Agents → Claude Agent SDK.
- **Self-improvement:** fix mistakes in the harness; recursive = improve how it improves.

## Model selection and cost ([W1D2](W1D2-frontier-llms-and-agents.md), [W1D4](W1D4-open-source-local-token-cost.md))

- Trade off intelligence, speed and cost; the **Pareto front** is best quality at each
  price.
- Benchmarks (Artificial Analysis) make the shortlist; **test on the customer's task**.
- Score against labels and compare with a simple baseline (e.g. always the most common
  answer).
- Weigh false positives vs false negatives by their cost to the business; accuracy first,
  then cost of the whole task.
- **Token pricing:** input, cached input, output; reasoning bills as output.
- **OpenRouter:** one model, many providers varying in precision and price — pin them.

## Coding agents and the ADLC ([W1D3](W1D3-coding-agents-and-adlc.md))

- Forms: IDE (Cursor), extension (Copilot), terminal (Claude Code, Codex, OpenCode).
- Harness vs model: Claude Code is the harness, the Opus model does the thinking.
  Free: OpenCode + OpenCode Zen.
- **Be the boss:** you're accountable; ask hard questions and demand evidence.
- **AGENTS.md:** short, with links to detail (progressive disclosure).
- Practices: `/clear` often, a phased plan with success criteria, frequent commits — the
  repo is the memory.
- Permission modes: manual, accept edits, plan, auto, bypass.
- **MCP:** a standard way to use someone else's tools (e.g. Playwright).
- **ADLC:** building code with agents, or building agents.
- **Harness, Harden, Humans:** the platform; checks (linters, types, tests, hooks); the
  accountable people. Review the code even when tests pass.

## Open-weight and local models ([W1D4](W1D4-open-source-local-token-cost.md))

- **Open-weight:** downloadable weights. **Open-source:** data and code too.
- Why: privacy, control, fine-tuning — but you pay for compute and admin.
- **Dense** uses every parameter; **MoE** uses a few experts per token (35B-A3B → 3B
  active, fast, but all 35B must fit).
- **Quantization:** lower-precision weights; 8-bit loses little, 4-bit more; QAT trains
  for it. `GB ≈ params(B) × bits / 8 + context`.
- **Distillation:** a smaller model trained to mimic a bigger one.
- Formats: safetensors, GGUF, MLX. Run with Ollama / LM Studio locally, vLLM to serve —
  all OpenAI-compatible.
- Hardware: **memory** (what fits) and **bandwidth** (speed). Try `llmfit`.

## The FDE role ([W1D1](W1D1-path-to-fde.md))

- A customer-facing AI engineer (formerly "AI solutions architect").
- Three disciplines (AI Engineering, AI Architecture, Forward Deployed Engineering) and
  two kinds of experience (solving business problems, delivering to customers).

## References

- Handout: `Week 1 Handout.pdf` (extract: [`../_extracted/Week_1_Handout.txt`](../../_extracted/Week_1_Handout.txt)).
- Day notes: [W1D1](W1D1-path-to-fde.md) · [W1D2](W1D2-frontier-llms-and-agents.md) ·
  [W1D3](W1D3-coding-agents-and-adlc.md) · [W1D4](W1D4-open-source-local-token-cost.md) ·
  [W1D5](W1D5-harness-engineering.md).
