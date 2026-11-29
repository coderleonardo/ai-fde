# Running `llmfit` on Ubuntu 20.04 via Docker

## Why this exists

The native `llmfit` binary is built against **glibc 2.39** (Ubuntu 24.04 / Debian 13).
This machine runs **Ubuntu 20.04 with glibc 2.31**, so the binary fails with:

```
llmfit: /lib/x86_64-linux-gnu/libc.so.6: version `GLIBC_2.39' not found (required by llmfit)
```

glibc is not forward-compatible and can't be safely upgraded in isolation on 20.04,
so instead we run `llmfit` inside an Ubuntu 24.04 container that has the newer glibc.

This is accurate for this machine because it has **no discrete GPU** (Intel Iris Xe
integrated only). A default container sees host RAM and CPU correctly, and there's no
NVIDIA/AMD GPU that would require passthrough for correct detection.

## Build the image

```bash
docker build -t llmfit:local -f tools/llmfit.Dockerfile .   # from the repo root
```

Rebuild only when you want a newer `llmfit` version.

## The alias (already in ~/.bashrc)

```bash
alias llmfit='docker run --rm -it llmfit:local'
```

Open a new terminal or run `source ~/.bashrc`, then use `llmfit` normally.

## Use cases / commands

```bash
llmfit system                 # detected hardware (CPU, RAM, GPU backend)
llmfit doctor                 # full hardware diagnostic report
llmfit --cli fit              # models that fit at CURRENT free RAM
llmfit --cli --ram 13G fit    # models that fit if you free up RAM (~13 of 16 GB)
llmfit --cli fit -n 15        # limit to top 15 results
llmfit                        # interactive TUI (works because of -it)
llmfit search <name>          # search the model database
llmfit info <model>           # details on one model
llmfit --json recommend       # machine-readable recommendations
```

## Important caveats for THIS machine

- **Current-RAM snapshot:** the container reads whatever RAM is free at run time.
  With apps open you'll only see ~5 GB and get tiny models. For planning, pass
  `--ram 13G` (or whatever you expect to have free).

- **No real GPU acceleration:** results score as CPU inference via the SYCL backend.
  Practical guidance:
  - **3B models** (Llama 3.2 3B, Qwen2.5 3B, Phi-3.5 mini): run comfortably.
  - **7–8B at Q4**: work but slow (~2–8 tok/s); close other apps first.
  - **13B+**: not worth it on CPU.

- **Noisy database:** `llmfit`'s model list is pulled from HuggingFace and includes many
  obscure/experimental uploads. Read the **size class**, not the specific model names.

## Actually running models

For real inference, Ollama's native Linux binary avoids the glibc issue entirely and
supports this Intel setup:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama run llama3.2:3b        # light, fast
ollama run llama3.1:8b        # heavier, close other apps first
```
