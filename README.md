# QFlash — Bare-Metal Metal Inference Engine for Qwen3.8-Flash-Next on M1 Ultra Mac Studio

A single-purpose, zero-dependency C++ / Objective-C++ / Apple Metal inference engine written from scratch to run **Qwen3.8-Flash-Next** (`qwen4_exp` hybrid DeltaNet + QSA + 512-expert MoE + 32 GB Engram table) on an **Apple M1 Ultra Mac Studio** — faster and leaner than `mlx-serve`, especially at full **128K context**.

[![QFlash 128K Dashboard Demo](assets/demo.gif)](assets/demo.mp4)

> Click the animation above to watch the full 1080p recording ([`assets/demo.mp4`](assets/demo.mp4)), or open the interactive dark-mode dashboards directly in your browser:
> - **[`showcase-128k.html`](showcase-128k.html)** — 128K max-context benchmark dashboard (4/4 sweep)
> - **[`showcase.html`](showcase.html)** — 32K everyday coding & agent benchmark dashboard

---

## Headline Results (`qflash` vs `mlx-serve 26.8.11`)

Both engines were benchmarked apples-to-apples on the **exact same M1 Ultra Mac Studio (128 GB unified memory)**, the **exact same model checkpoint** (`Qwen3.8-Flash-Next-Uncensored-MLX-Serve-mixed-4-8bit`), `temperature=0.0`, identical OpenAI SSE prompts, and clean RAM per run.

*(Note: Among other local Mac engines checked — `mlx-lm`, `oMLX`, `Ollama`, and `LM Studio` — none currently support Qwen3.8-Flash-Next's `qwen4_exp` architecture and `ngram_table.bin`, making `mlx-serve` the only head-to-head baseline.)*

### 128K Max-Context Benchmark (`--max-seq 131072` / `--ctx-size 131072`)

At 120K context, **QFlash sweeps all 4 metrics** — decode speed, cached Time-To-First-Token (TTFT), long-context prefill speed, and unified memory footprint:

| Benchmark Stage | `qflash` (Custom Metal) | `mlx-serve 26.8.11` | QFlash Advantage |
|---|---:|---:|---:|
| **32K Prefill** (cold) | 205.8 tok/s (156.6 s) | 282.4 tok/s (109.0 s) | 0.73× |
| **32K Decode** | **56.53 tok/s** (17.69 ms/tok) | 28.76 tok/s (34.77 ms/tok) | **1.97× faster** |
| **64K Prefill** (+33K new) | **197.1 tok/s** (168.1 s) | 180.1 tok/s (176.0 s) | **1.09× faster** |
| **64K Decode** | **52.40 tok/s** (19.08 ms/tok) | 26.75 tok/s (37.38 ms/tok) | **1.96× faster** |
| **120K Prefill** (+57K new) | **192.8 tok/s** (297.9 s) | 136.0 tok/s (403.8 s) | **1.42× faster** |
| **120K Decode** | **57.78 tok/s** (17.31 ms/tok) | 23.55 tok/s (42.45 ms/tok) | **2.45× faster** |
| **120K Cached Turn 2 TTFT** | **1.05 s** (1,054 ms) | 4.34 s (4,335 ms) | **4.11× faster** |
| **120K Cached Turn 2 Decode** | **59.49 tok/s** (16.81 ms/tok) | 23.74 tok/s (42.12 ms/tok) | **2.51× faster** |
| **Peak Memory @ ~120K** | **74.0 GB** `phys_footprint` | 79.0 GB `phys_footprint` | **−5.0 GB leaner** |
| **Total 32K → 120K Suite** | **10m 49s** | 12m 21s | **92 s faster** |

### 32K Everyday Coding & Agent Benchmark

| Workload | `qflash` (Custom Metal) | `mlx-serve 26.8.11` | QFlash Advantage |
|---|---:|---:|---:|
| **Short Coding Prompt Decode** | **70.9 tok/s** (14.1 ms/tok) | 35.2 tok/s (28.4 ms/tok) | **2.01× faster** |
| **4.5K Agent Turn 2 (Cached TTFT)** | **613.7 ms** | 1,223.2 ms | **1.99× faster** |
| **4.5K Agent Turn 2 Decode** | **69.3 tok/s** | 30.6 tok/s | **2.26× faster** |
| **4.4K New Question (Shared System Prompt)** | **282.8 ms** TTFT | 554.4 ms TTFT | **1.96× faster** |
| **7K Cold Prefill** | 221.0 tok/s | 441.0 tok/s | 0.50× *(cold short ctx only)* |
| **Peak Memory @ 32K** | **69.0 GB** `phys_footprint` | 70.0 GB `phys_footprint` | **−1.0 GB leaner** |

Raw JSON logs for every run are checked into [`benchmarks/`](benchmarks/).

![QFlash 128K Max-Context Benchmark Dashboard](assets/dashboard-128k.png)

---

## What We Did at Each Step to Gain Speed (In Plain English)

Instead of relying on a general-purpose framework that has to support hundreds of models and hardware layouts, we built **QFlash** specifically for **one model** (`Qwen3.8-Flash-Next`) on **one chip** (`Apple M1 Ultra`). Here is every optimization we built, in the order we built it, and why it moved the needle:

### Step 1: Bare-Metal Metal Binary + Zero-Copy Weight Loading
- **The bottleneck:** General frameworks run through Python layers, dynamic graph builders, and generic tensor allocators. Loading 74 GB of weights the normal way also burns time and extra RAM copying buffers around.
- **What we did:** Wrote the entire engine in ~390 KB of compiled C++ / Objective-C++ with hand-written Metal compute shaders (`src/kernels.metal`, `src/model_weights.mm`). The safetensors weight files are `mmap`'d directly into Apple's unified memory and wrapped as zero-copy Metal buffers (`newBufferWithBytesNoCopy`).
- **The gain:** Zero Python overhead, minimal CPU-to-GPU dispatch latency, and the full 74.4 GB checkpoint maps cleanly in **~9 seconds**.

### Step 2: Streaming the 32 GB Engram Table from NVMe SSD (Instead of RAM)
- **The bottleneck:** Qwen3.8-Flash-Next comes with a massive **32 GB N-gram lookup table** (`ngram_table.bin`). If you load that whole table into RAM alongside the 74 GB of neural network weights, you need **108+ GB** before even allocating a KV cache — pushing the machine into macOS swap.
- **What we did:** Built a direct SSD streaming reader (`src/engram.hpp`) using `pread` with macOS's `F_NOCACHE` flag so reads bypass the OS file cache and never bloat RAM. On top of that, we added a compact **336 MB in-RAM LRU cache** with batch deduplication so repeated N-grams across tokens are only fetched once.
- **The gain:** Keeps total memory around **69 GB at 32K** and **74 GB at 120K** (5 GB leaner than `mlx-serve`), while achieving a **95.7% cache hit rate** so disk latency almost disappears during generation.

### Step 3: Fusing Custom Metal Kernels for Qwen3.8's Exotic Layers
- **The bottleneck:** Qwen3.8-Flash-Next isn't a standard Transformer — it mixes **Gated DeltaNet** linear-attention layers, **QSA (Query-Sparse Attention)** full-attention layers, **4-stream Hyper-Connections**, **Per-Layer Embeddings (PLE)**, and **512 routed Mixture-of-Experts (MoE)** (activating top-10 + 1 shared expert per token). Running these as dozens of tiny separate kernels wastes the M1 Ultra's 800 GB/s memory bandwidth reading and writing intermediate vectors over and over.
- **What we did:** Wrote fused Metal kernels (`src/kernels.metal`) that combine multiple operations into single GPU passes:
  - Fused `RMSNorm` + 4-stream Hyper-Connection mixing (`hc_norm_mix_down`, `hc_mix_up_reduce`).
  - Dedicated Gated DeltaNet conv1d + recurrent state update kernels.
  - Fused Top-10 MoE router + all-11-expert gate/up/SwiGLU (`moe_all11_gate_up_swiglu`) + down-projection reduction directly back into the Hyper-Connection residual stream (`moe_down_reduce_hc_inject`).
  - Two-stage on-GPU quantized `lm_head` argmax so we don't copy 150K+ logits back to the CPU on greedy decode.
- **The gain:** Far fewer memory round-trips per token and high utilization of the M1 Ultra's 64 GPU cores.

### Step 4: Turning On Built-In Multi-Token Prediction (MTP-3 Speculative Decoding)
- **The bottleneck:** Even with fused kernels, decoding one token at a time is strictly limited by memory bandwidth — the GPU has to read all active weights once for every single word it writes (~20–30 tok/s ceiling).
- **What we did:** Wired up Qwen3.8-Flash-Next's built-in **Multi-Token Prediction (MTP)** head (`generate_mtp` in `src/engine.mm`). On every round, the tiny MTP head cheaply guesses the next **3 tokens** (~5.2 ms total), and then the main model verifies all 4 tokens together in a **single batched GPU pass** (~44 ms). Any mismatch automatically rolls back the DeltaNet/PLE/KV state cleanly.
- **The gain:** Because the model agrees with its own MTP drafts **78–97% of the time**, QFlash averages **3.3 to 3.9 tokens per forward pass** — more than **doubling decode speed from ~28 tok/s to 59–71 tok/s** with **100% identical output** (bit-exact verification).

### Step 5: Exact Multi-Checkpoint Prefix Caching for Coding Agents
- **The bottleneck:** When using a coding agent (like `pi`) or having a long multi-turn conversation, the client sends the entire system prompt + chat history on every single turn. Without prefix caching, the engine re-reads thousands of tokens from scratch before writing a single word — making every turn feel slow even when decode is fast.
- **What we did:** Built an **8-slot exact prefix checkpoint cache** (`prefill_cached` in `src/engine.mm`). Because DeltaNet layers have recurrent hidden states (unlike standard KV-only Transformers), you can't just slice a KV cache — you have to snapshot the exact DeltaNet state, PLE conv buffers, and Engram rolling history at prefix boundaries. QFlash snapshots up to 8 strategic checkpoints (~112 MB each) and restores the longest matching prefix in **under 1 millisecond** using parallel Grand Central Dispatch (GCD) memory copies.
- **The gain:**
  - At 4.5K context (coding agent Turn 2): TTFT drops from **20.3 s → 0.61 s** (**2× faster** than `mlx-serve`).
  - At 120K context (Turn 2): TTFT drops from **~5 minutes → 1.05 s** (**4.11× faster** than `mlx-serve`), verified bit-exact (`content_match=True`, `reasoning_match=True`).

### Step 6: Hardware Matrix Units (`simdgroup_matrix` / AMX) + Fixing GPU Register Spilling + Batched $O(1)$ QSA
- **The bottleneck:** As prompts scaled from 4K to 32K, 64K, and 120K, two things mattered: (1) feeding the GPU's matrix units efficiently during batched prefill, and (2) keeping attention cost flat instead of blowing up quadratically.
- **What we did:**
  - **Killed register spilling on small verify batches:** Our first grouped MoE kernel used 4 rows × 4 tokens per simdgroup, which quietly spilled GPU registers on Apple Silicon and spiked verify latency from 42.6 ms to 130.4 ms. Splitting the path — a zero-spill 1-row/simdgroup kernel (`<44` registers/thread) for small decode/verify batches (`M < 16`) and a hardware matrix-multiply kernel for large prefill batches (`M >= 16`) — immediately restored 42.9 ms verify times.
  - **Indirect-dispatched AMX Grouped MoE (`BM=8 × BN=32`):** For prefill batches (`src/kernels_batch.metal`), tokens routed to the same expert are grouped (`moe_group_experts8`) and executed via hardware `simdgroup_matrix` tiles (`moe_routed_amx_gu`, `moe_routed_amx_down`), alongside batched `BM=32` Hyper-Connections.
  - **Batched Top-512 Query-Sparse Attention (QSA):** Implemented `qsa_score_blocks_batch` and `qsa_select_top512_batch` so even at **128K tokens**, each query only attends to the most relevant 512 blocks.
- **The gain:** While `mlx-serve`'s prefill speed collapses **3.2×** from short context to 120K (`441 → 282 → 180 → 136 tok/s`) and its decode sinks to `23.6 tok/s`, **QFlash stays completely flat** — holding **192.8 tok/s prefill** (`1.42×` faster) and **59.5 tok/s decode** (`2.51×` faster) all the way out to 120K context.

### Step 7: Built-in OpenAI Server, Tool Calling, Native Mac App & Tailscale Access
- **What we did:** Added a standalone C++ HTTP/SSE server (`src/http_server.hpp`) with full OpenAI `/v1/chat/completions` streaming, `<think>` → `reasoning_content` splitting, Qwen3.8 XML `<tool_call>` parsing (for agentic CLI tools like `pi`), a native SwiftUI Mac chat app (`macos/QFlashApp.swift`), a Tailscale-only TCP proxy (`tailscale_proxy.py`), and two animated zero-scroll benchmark dashboards (`showcase-128k.html` & `showcase.html`).

---

## Complete Setup Guide

### 1. Prerequisites
- **Hardware:** Apple Silicon Mac with Metal support.
  - **128 GB+ unified memory** recommended for the full `mixed-4-8bit` checkpoint (~69–74 GB footprint).
  - **96 GB unified memory** also works comfortably (especially at 32K context or with the 4-bit checkpoint).
- **Software:**
  - macOS 14+ (Sonoma or newer)
  - Xcode Command Line Tools (`xcode-select --install`) for `clang++` and `swiftc`
  - Python 3 (only needed for optional benchmark scripts, showcase server, and Tailscale proxy)

### 2. Get the Model Weights
QFlash reads standard MLX-Serve quantized Qwen3.8-Flash-Next directories containing `config.json`, `tokenizer.json`, `*.safetensors`, and `ngram_table.bin`.

By default, QFlash looks for the model at:
```text
~/.mlx-serve/models/yomie4343/Qwen3.8-Flash-Next-Uncensored-MLX-Serve-mixed-4-8bit
```
You can download it via Hugging Face CLI (or `mlx-serve`):
```bash
# Example using huggingface-cli
huggingface-cli download yomie4343/Qwen3.8-Flash-Next-Uncensored-MLX-Serve-mixed-4-8bit \
  --local-dir ~/.mlx-serve/models/yomie4343/Qwen3.8-Flash-Next-Uncensored-MLX-Serve-mixed-4-8bit
```
You can also point QFlash at any model directory using `--model /path/to/model`.

### 3. Clone and Build `qflash`
```bash
git clone https://github.com/janag0uda/m1-mac-studio-qflash.git
cd m1-mac-studio-qflash
make
```
That compiles `qflash` in ~2 seconds with zero external dependencies (just macOS's built-in `Foundation` and `Metal` frameworks).

### 4. Quick CLI Test
Run a quick single-prompt test from the terminal:
```bash
./qflash --chat --mtp 3 --max-tokens 256 \
  --prompt "Write a concise C++ function to compute the nth Fibonacci number iteratively."
```
Useful CLI flags:
- `--model <dir>` — Path to model directory
- `--max-seq <N>` — Context window size (default `16384` CLI / `32768` server; use `131072` for full 128K)
- `--mtp <0..4>` — Speculative lookahead depth (default `3`; `0` disables MTP)
- `--warm` — Warm up GPU pipelines before timing
- `--no-engram` — Disable SSD Engram lookup (for debugging)

### 5. Run the OpenAI-Compatible API Server
Start the local inference server (bound safely to `127.0.0.1:8080`):
```bash
# Everyday 32K context (~69 GB RAM)
./qflash --serve --port 8080 --mtp 3 --max-seq 32768

# Or full 128K max context (~74 GB RAM)
./qflash --serve --port 8080 --mtp 3 --max-seq 131072
```
Check server health once it prints `READY`:
```bash
curl http://127.0.0.1:8080/health
```
Send a streaming OpenAI chat request:
```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen3.8-flash-next",
    "messages": [{"role": "user", "content": "Explain Apple unified memory in 3 sentences."}],
    "max_tokens": 256,
    "temperature": 0.0,
    "stream": true
  }'
```

### 6. Connect a Coding Agent (e.g., `pi` Agent)
Because `qflash` implements OpenAI SSE streaming, `reasoning_content`, and Qwen3.8 XML `<tool_call>` parsing, you can point coding agents directly at `http://127.0.0.1:8080/v1`.

Example `~/.pi/agent/models.json` entry:
```json
{
  "providers": {
    "qflash": {
      "baseUrl": "http://127.0.0.1:8080/v1",
      "api": "openai-completions",
      "apiKey": "local",
      "models": [
        {
          "id": "qwen3.8-flash-next",
          "name": "Qwen3.8 Flash Next (QFlash Metal)",
          "reasoning": true,
          "input": ["text"],
          "contextWindow": 131072,
          "maxTokens": 16384
        }
      ]
    }
  }
}
```

### 7. Build & Run the Native macOS Chat App (`QFlash.app`)
```bash
./macos/build_app.sh
open QFlash.app
```
The SwiftUI app connects automatically to a running `qflash --serve` on port `8080` (or launches one for you) and displays live tok/s, TTFT, MTP acceptance rate, and Engram cache hit stats per message.

### 8. Open the Animated HTML Dashboards (Desktop or Phone)
You can double-click [`showcase-128k.html`](showcase-128k.html) or [`showcase.html`](showcase.html) directly, or serve both over your local Wi-Fi / Tailscale network so you can view them from your phone:
```bash
python3 serve_showcase.py
```
Then open:
- `http://<your-mac-ip>:8081/128k` — 128K max-context dashboard
- `http://<your-mac-ip>:8081/` — 32K coding & agent dashboard

*(To regenerate the HTML dashboards after editing their Python templates, run `python3 build_showcase_128k.py` or `python3 build_showcase.py`.)*

### 9. Optional: Access the Inference API Over Tailscale Only (Zero Wi-Fi Exposure)
If you want to hit your Mac Studio's `qflash` API from your phone or laptop over your private Tailnet while keeping `qflash` strictly closed on public Wi-Fi:
```bash
# Auto-detects your Tailscale IPv4 via `tailscale ip -4`
python3 tailscale_proxy.py

# Or specify your Tailscale IP explicitly
python3 tailscale_proxy.py 100.x.y.z
```

### 10. Reproduce the Benchmarks
```bash
# 32K everyday coding + cached agent benchmark
python3 bench_compare.py --engine qflash --url http://127.0.0.1:8080 --out /tmp/bench_qflash.json

# 128K max-context scaling benchmark (32K -> 64K -> 120K -> 120K Cached Turn 2)
# Make sure qflash is started with --max-seq 131072
python3 bench_maxctx.py --engine qflash --url http://127.0.0.1:8080 --out /tmp/bench_128k_qflash.json
```

---

## Repository Structure

```text
.
├── Makefile                    # Builds the bare-metal `qflash` binary (C++20 + Obj-C++ + Metal)
├── src/
│   ├── main.mm                 # CLI entry point & server launcher
│   ├── engine.hpp / engine.mm  # Forward pass, MTP-3 speculative decode, 8-slot prefix cache
│   ├── kernels.metal           # Single-token fused Metal shaders (DeltaNet, QSA, MoE, HC, lm_head)
│   ├── kernels_batch.metal     # Batched prefill & verify shaders (AMX grouped MoE, batched QSA)
│   ├── engram.hpp              # F_NOCACHE direct NVMe Engram reader + 336 MB LRU batch cache
│   ├── model_weights.hpp / .mm # Zero-copy mmap safetensors loader
│   ├── tokenizer.hpp           # Native BPE tokenizer for Qwen3.8
│   ├── http_server.hpp         # OpenAI SSE server, <think> & XML <tool_call> streaming
│   └── json.hpp                # Lightweight dependency-free JSON parser/serializer
├── macos/
│   ├── QFlashApp.swift         # Native macOS SwiftUI chat app with live telemetry
│   └── build_app.sh            # Builds QFlash.app bundle
├── showcase-128k.html          # Animated dark-mode 128K max-context benchmark dashboard
├── showcase.html               # Animated dark-mode 32K benchmark dashboard
├── build_showcase_128k.py      # Generator for showcase-128k.html
├── build_showcase.py           # Generator for showcase.html
├── mac-studio-hero.jpg         # Dark-studio Mac Studio hero image embedded in dashboards
├── serve_showcase.py           # Lightweight LAN/Tailscale server for the HTML dashboards
├── tailscale_proxy.py          # Tailscale-only TCP proxy for the inference API
├── bench_compare.py            # Apples-to-apples 32K coding & agent benchmark script
├── bench_maxctx.py             # Apples-to-apples 128K max-context scaling benchmark script
├── benchmarks/                 # Raw JSON benchmark outputs (32K & 128K for both engines)
└── assets/                     # Demo video (MP4 + GIF) and 128K dashboard screenshot
```
