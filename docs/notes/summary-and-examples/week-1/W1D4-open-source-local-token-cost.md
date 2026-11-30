# W1D4 — Open-Source, Local & Token Cost

> Proprietary vs open-weight models, what's inside them (MoE, quantization), how to run
> them, and how to reason about token cost per business task.

## Learning objectives

By the end of the day you can:

- Differentiate proprietary and open-weight models.
- Build intuition for quantization and mixture-of-experts.
- Know how to deploy and run inference on LLMs.
- Run models locally (hands-on with Ollama).

## Key concepts

### Setting the scene: inference, GPUs and memory

Before comparing models, four terms frame everything about running them yourself:

- **Inference** — using a trained model: it reads an input sequence and predicts the
  output one token at a time, feeding each token back in (the autoregression trick from
  [W1D2](W1D2-frontier-llms-and-agents.md)).
- **GPU** — a graphics card built to run huge numbers of matrix calculations in parallel.
  Built for drawing polygons, it turns out to be ideal for LLM inference.
- **GPU memory** — the memory the GPU works from. On a PC it is usually separate from CPU
  memory and called **VRAM**; on a Mac the CPU and GPU share one pool called **unified
  memory**. This is **what fits** — a model's weights plus its context must sit here.
- **Bandwidth** — how many GB per second the GPU can read from its memory. This usually
  decides **how fast** the model writes its answer.

These two properties — memory (what fits) and bandwidth (how fast) — are the lens for the
rest of the day: quantization shrinks what must fit, MoE reduces what's read per token,
and the speed formula below is pure bandwidth.

### Proprietary vs open

- **Proprietary:** only the lab has the weights (GPT, Claude, Gemini) — called via API or
  a cloud partner like Bedrock.
- **Open-weight:** weights are free to use; data and methods are private (Qwen, Gemma,
  DeepSeek).
- **Open-source:** weights *and* data *and* training code are published.
- **Restricted:** open weights under a licence limiting commercial use.

### The case for open-weight models

Most of the reasons to choose open-weight come down to privacy and control — but they
come with real costs.

**Pros — why you'd want them:**

- **Privacy** — run on your own hardware and customer data never leaves your network.
- **Independence** — on a cloud host (e.g. Groq) you depend on the host, not the lab; you
  aren't tied to one frontier lab's roadmap, pricing or availability.
- **Control** — pin an exact version, fine-tune it, and run it air-gapped.

**Cons — what it costs you:**

- **Hardware** — buying or renting GPUs means paying for them even when idle.
- **Operations** — updates, monitoring, scaling and security are all yours to run.
- **Smaller models** — a less capable model can leak data, take the wrong action or run up
  costs, so the weaker agent is a risk in itself.

Open-weight is therefore **not necessarily cheaper or more private in practice** — e.g.
GPT Luna sits on the Pareto frontier, so a hosted frontier model can be the better trade.

### Dense vs Mixture of Experts (MoE)

- **Dense:** every weight works on every token.
- **MoE:** a learned **router** picks a few experts per token (e.g. `35B-A3B` = 35B total,
  3B active). Fast, but **all** parameters must still fit in memory.

How each one processes a single token:

```
DENSE  (e.g. Qwen 3.6 27B — 27B params, all active)

  token ─▶ [ ALL 27B weights work on this token ] ─▶ next token
           every parameter read from memory, every token
           → slower per token, but best quality per GB


MoE  (e.g. Qwen 3.6 35B-A3B — 35B total, 3B active, 256 experts)

                      ┌─▶ expert 12 ┐
  token ─▶ [ router ] ┼─▶ expert 87 ┼─▶ blend ─▶ next token
             picks    └─▶ expert 203┘   by weight
             8 of 256 (+1 shared)
           → only ~3B weights read per token, so much faster,
             but all 35B must fit in memory to be available
```

The router is a small learned layer inside each MoE layer; it runs in one pass with no
extra LLM calls, and the model repeats this in every layer for every token.

**When to choose each** (comparing the Qwen 3.6 alternatives from the deck):

| Choose **dense** when… | Choose **MoE** when… |
|---|---|
| **Quality per GB** matters — the 27B beats the 35B-A3B on shared benchmarks in a smaller file | **Speed** matters — ~3.7× faster on a Mac, ~4.6× on a 16 GB NVIDIA card |
| **Memory is limited** — on a 24 GB GPU the 27B leaves room for context; the MoE barely fits | **Serving cost** matters — ~38% cheaper per output token for the 35B-A3B |
| **Fine-tuning** — a LoRA on the 27B needs ~56 GB vs ~74 GB for the 35B-A3B | **Big unified memory** — suits a Mac Studio or DGX Spark with lots of memory but modest bandwidth |

Rule of thumb: an **MoE model needs all its GPU memory to fit the full model, but then
runs fast** because only the active experts are read per token.

### Quantization

Fewer bits per weight → smaller and faster.

**Bits and bytes, quickly:** a **bit** is a single 0 or 1 — the smallest unit of data.
**8 bits = 1 byte.** Each weight is a number stored in some number of bits: labs usually
publish at 16 bits (`BF16`) per weight, and quantization re-stores them in fewer — 8 bits,
or 4. So a weight at 4 bits takes a quarter of the space of the same weight at 16 bits.
That is why the size formula **divides by 8**: it converts total *bits* into *bytes* (then
GB), since memory is measured in bytes.

```
GB ≈ (billions of parameters × bits per weight) / 8
```

- 8-bit loses little (~99.75% of score retained); 4-bit you start to feel.
- **Quantization-aware training (QAT)** trains with the rounding simulated, losing less.
- Formats: `safetensors` (HF), `GGUF` (llama.cpp/Ollama), `MLX` (Apple).

Quantization keeps the **same** model and parameter count and only stores each weight in
fewer bits. That is different from **distillation** (next), which builds a new, smaller
model.

### Distillation

Distillation is a *different* way to shrink a model. Instead of re-storing an existing
model's weights in fewer bits (quantization), it trains a brand-new, smaller model to
**mimic** a bigger one — so the result has **fewer parameters**, not just smaller weights.

- **Teacher → student.** The big model is the *teacher*; the small one is the *student*.
- **How it's trained.** Run the teacher over lots of prompts and train the student to
  reproduce the teacher's outputs (often its full output probabilities, not just the final
  answer), so the student copies the teacher's behaviour.
- **The trade-off.** The student is far cheaper and faster to run and keeps much of the
  teacher's style on common tasks — but with fewer parameters it falls short on the
  hardest reasoning.

**Example.** Take a 400B flagship as the teacher and train an 8B student on its outputs.
You get a model that runs on a laptop and sounds much like the flagship on everyday
prompts, yet is noticeably weaker on long, tricky reasoning. This is exactly what a name
like `deepseek-r1-distill-qwen-7b` encodes: a 7B Qwen **student** distilled from a bigger
reasoning **teacher**.

| | Quantization | Distillation |
|---|---|---|
| What changes | each weight stored in fewer bits | a new, smaller model is trained |
| Parameter count | unchanged | reduced |
| Keeps the same model? | yes | no — a different model that mimics it |
| Main cost | small quality loss at low bit-widths | more capability lost on hard tasks |

**Reading a model's name** tells you most of this at a glance: `gemma-4-26b-a4b-it` is 26B
total / 4B active, instruction-tuned; `qwen3.5:4b-q4_K_M` is 4B at 4-bit in llama.cpp's
K_M format; `google/gemma-4-31b-it:free` is the `:free` variant on OpenRouter.

### Running models

- **One person:** Ollama, LM Studio (both use llama.cpp under the hood; `mlx-lm` on Mac).
- **Many users:** vLLM, SGLang. Nearly all expose an **OpenAI-compatible API**.
- **Speed is set by memory bandwidth:** `top speed ≈ bandwidth (GB/s) / model size (GB)`.
  MoE reads only its active weights, so it runs faster.

### Hardware: what fits and how fast

The two scene-setting properties decide what you can run:

- **What fits** is set by memory. At 4 bits, roughly: an 8 GB laptop runs a ~4B model, 16
  GB a ~9B, 32 GB a ~27B, 128 GB a ~120B-active MoE, and a data centre runs the largest.
  `uv tool install llmfit` ranks models by how well they run on *your* machine.
- **How fast** is set by bandwidth, per the formula above — e.g. a DGX Spark (273 GB/s) vs
  an M5 Ultra (1.2 TB/s) vs an RTX 5090 (1.8 TB/s) give very different token rates for the
  same model.

If you need to self-host, the four broad recipes are a **Mac Studio** (most unified memory
in one box), an **NVIDIA DGX Spark** (suited to MoE), an **RTX 5090 tower** (highest
bandwidth, so fastest per GB that fits), or **renting a GPU** (e.g. Runpod) to avoid
paying for idle hardware.

### Token cost

- Output tokens cost several times more than input; reasoning tokens bill as output.
- A prompt that gives accurate answers matters more than shaving input tokens.
- With a coding agent: `/compact` and `/clear` often; keep `AGENTS.md` short.
- **OpenRouter traps:** the same model fans out to many providers with different
  precision, features and price. **Best practice: test, then pin the providers.**

## Best-practice examples

### Example 1 — Pin the provider on OpenRouter for repeatable results

The deck warns that OpenRouter may route the same model to a pricier or lower-precision
provider. Pin it with `extra_body`:

```python
response = client.chat.completions.create(
    model="qwen/qwen-3.8-27b",
    messages=messages,
    extra_body={"provider": {
        "order": ["parasail", "baseten"],
        "quantizations": ["fp8"],
        "allow_fallbacks": False,
        "require_parameters": True,  # reject providers that ignore your settings
    }},
)
```

Why: without pinning you get non-reproducible cost and quality (the deck saw DeepSeek
V4.1 Flash cost 3× its list price). Test a few providers with your real prompt and list
only the ones that pass.

### Example 2 — Run UnderCover's model locally via Ollama (the free route)

The repo's `src/undercover/agent/harness.py` already reads `MODEL_NAME`. Point it at a local Ollama model —
Ollama exposes an OpenAI-compatible endpoint, so only the base URL and model change:

```bash
ollama serve
ollama pull qwen3.5:4b
ollama list
```

```python
from langchain_openai import ChatOpenAI

# Same create_agent code as src/undercover/agent/harness.py — only the endpoint and model differ.
local = ChatOpenAI(
    model="qwen3.5:4b",                 # 3.4 GB at q4_K_M — fits an 8 GB laptop
    base_url="http://localhost:11434/v1",
    api_key="ollama",                   # placeholder; Ollama ignores it
)
```

Why: this is the "$0" path — customer data never leaves the machine, and the rest of the
agent code is unchanged because everything speaks the OpenAI API.

### Example 3 — Cost per claim

From the deck, one trimmed UnderCover claim on GLM 5.3 Flash:

```
Input   1,110 tokens × $0.15/M = $0.00017
Output    138 tokens × $0.50/M = $0.00007
                     per claim = $0.00024
         10,000 claims/month  = $2.40
```

Best practice: trim the prompt to only the wording that applies to the claim (Day 4's
prompt is less than half of Day 2's), and measure cost **per business task**, not per
call in the abstract.

## UnderCover connection

- Lab [`labs/week1day4.ipynb`](../../../../labs/week1day4.ipynb) (+ `free`/`cpu` twins) runs
  nine models — six on OpenRouter, three locally via Ollama — on the 20 claims that need
  no claims manual, with a prompt half the size of Day 2's, then charts accuracy, cost
  and speed.
- The `MODEL_NAME` switch in [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py) is what lets the
  product run on a free or local model later.

## Pitfalls & best practices

- **Do** pin providers on OpenRouter once you've tested them.
- **Do** size models with the memory formula before downloading (`uv tool install llmfit`).
- **Don't** assume open-weight is cheaper or more private by default — count hardware and
  ops.
- **Do** optimise the prompt for accuracy first, cost second.

## References

- Deck: `FDE W1D4.pptx` (extract: [`../_extracted/FDE_W1D4.txt`](../../_extracted/FDE_W1D4.txt)).
- Repo: [`src/undercover/agent/harness.py`](../../../../src/undercover/agent/harness.py),
  [`labs/week1day4.ipynb`](../../../../labs/week1day4.ipynb),
  [`data/policy_wording_short.md`](../../../../data/policy_wording_short.md).
