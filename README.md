# QFlash — Bare-Metal Metal Inference Engine for Qwen3.8-Flash-Next on M1 Ultra Mac Studio

A single-purpose, zero-dependency C++ / Objective-C++ / Apple Metal inference engine written from scratch to run **Qwen3.8-Flash-Next** (`qwen4_exp` hybrid DeltaNet + QSA + 512-expert MoE + 32 GB Engram table) on an **Apple M1 Ultra Mac Studio** — faster and leaner than `mlx-serve`, especially at full **128K context**.

[![QFlash 128K Dashboard Demo](assets/demo.gif)](assets/demo.mp4)

> Click the animation above to watch the full 1080p recording ([`assets/demo.mp4`](assets/demo.mp4)), or open the interactive dark-mode dashboards directly in your browser:
> - **[`showcase-128k.html`](showcase-128k.html)** — 128K max-context benchmark dashboard (4/4 sweep)
> - **[`showcase.html`](showcase.html)** — 32K everyday coding & agent benchmark dashboard

---

## Headline Results (`qflash v2` vs `MTPLX 2.13.3` vs `mlx-serve 26.8.11` vs `Splash 1.8.0`)

All engines were benchmarked apples-to-apples on the **exact same M1 Ultra Mac Studio (128 GB unified memory, zero swap)** using identical OpenAI SSE prompts (`bench_compare.py`, `temperature=0.0`). `qflash` and `mlx-serve` ran the exact same `Qwen3.8-Flash-Next-Uncensored-MLX-Serve-mixed-4-8bit` checkpoint (74.4 GB resident); `MTPLX 2.13.3` ran its footprint-matched `Youssofal/Qwen3.8-Flash-Next-MTPLX-Bare-Speed` pack (74.3 GB resident).

*(Note on other Mac engines checked on M1 Ultra: **`Splash 1.8.0`** (`incoai/splash`) hard-requires Apple GPU family 9+ / M3 or newer and refuses to start on M1 Ultra with `apple_gpu_family_9_required`; `mlx-lm`, `oMLX`, `Ollama`, and `LM Studio` do not support Qwen3.8-Flash-Next's `qwen4_exp` architecture + `ngram_table.bin`.)*

### Everyday Coding & Agent Benchmark (`bench_compare.py`, 128K context)

| Workload / Metric | **`qflash v2`** *(Current)* | `qflash v1` *(Base)* | `MTPLX 2.13.3` | `mlx-serve 26.8.11` | `Splash 1.8.0` | `qflash v2` Lead |
|---|---:|---:|---:|---:|---:|---:|
| **Short Coding Warm Decode** | **73.17 tok/s** (13.7 ms/tok) | 70.95 tok/s | 42.02 tok/s | 35.23 tok/s | M3+ only | **1.74× vs MTPLX · 2.08× vs mlx-serve** |
| **Short Coding Cold Decode** | **69.30 tok/s** (14.4 ms/tok) | 67.18 tok/s | 40.32 tok/s | 34.50 tok/s | M3+ only | **1.72× vs MTPLX · 2.01× vs mlx-serve** |
| **Sampled Coding Decode (`temp>0`)** | **65.94 tok/s** *(t=0.7, 83% acc)* | Greedy only | 40.81 tok/s *(t=1.0)* | ~35 tok/s | M3+ only | **1.62× vs MTPLX (exact MTP sampling)** |
| **4.5K Agent Cold Prefill** | **320.6 tok/s** (13.80 s) | 218.9 tok/s (20.22 s) | **437.4 tok/s** (10.75 s) | 319.0 tok/s (13.59 s) | M3+ only | **+46.5% vs v1** (matches mlx-serve) |
| **4.5K Agent Cold Decode** | **65.32 tok/s** | 63.83 tok/s | 14.43 tok/s | 31.64 tok/s | M3+ only | **2.06× vs mlx-serve · 4.53× vs MTPLX** |
| **4.5K Agent Turn 2 (Cached TTFT)** | **649.0 ms** | 605.4 ms | 985.6 ms | 1,223.2 ms | M3+ only | **1.52× vs MTPLX · 1.88× vs mlx-serve** |
| **4.5K Agent Turn 2 Decode** | **70.02 tok/s** (97.4% acc) | 61.86 tok/s | 31.54 tok/s | 30.60 tok/s | M3+ only | **2.22× vs MTPLX · 2.29× vs mlx-serve** |
| **4.4K `/new` Shared Sys Prompt TTFT** | 305.0 ms | 284.4 ms | **229.8 ms** | 554.4 ms | M3+ only | **1.82× faster than mlx-serve** |
| **4.4K `/new` Shared Sys Decode** | **60.21 tok/s** | 58.86 tok/s | 28.86 tok/s | 31.22 tok/s | M3+ only | **2.09× vs MTPLX · 1.93× vs mlx-serve** |
| **7K Cold QSA Prefill** | **332.5 tok/s** (21.55 s) | 219.0 tok/s (32.72 s) | **474.7 tok/s** (14.55 s) | 441.0 tok/s (15.66 s) | M3+ only | **+51.8% vs v1** (−11.2 s) |
| **7K Cold QSA Decode** | **52.35 tok/s** | 49.52 tok/s | 27.41 tok/s | 31.06 tok/s | M3+ only | **1.91× vs MTPLX · 1.69× vs mlx-serve** |
| **Peak Memory (`phys_footprint`)** | 74.0 GB *(128K)* | 73.0 GB *(128K)* | 71.0 GB *(128K)* | **70.0 GB** *(32K)* | M3+ only | All within 4 GB |

#### QFlash v2 Kernel-Level Prefill Speedups (`--profile`, normalized per 512 tokens)

| Kernel Stage (all 48 layers) | `qflash v1` (4×`M=128`) | **`qflash v2`** (`M=512`) | Speedup |
|---|---:|---:|---:|
| **DeltaNet Recurrence (×36)** *(Splash-inspired 384-TG scan)* | 262.6 ms | **56.4 ms** | **4.66× faster** |
| **Hyper-Connection Pre-Mix (×97)** *(`BM=64` AMX)* | 256.5 ms | **146.3 ms** | **1.75× faster** |
| **MoE Shared Expert AMX (×48)** *(`BM=64` AMX)* | 73.6 ms | **45.9 ms** | **1.60× faster** |
| **FullAttn Projections (×12)** *(`BM=64` AMX)* | 111.6 ms | **92.8 ms** | **1.20× faster** |
| **DeltaNet Projections (×36)** *(`BM=64` AMX)* | 337.6 ms | **310.8 ms** | **1.09× faster** |
| **Sum of GPU Prefill Kernels** | 310.6 tok/s | **413.6 tok/s** | **1.33× faster** |

### 128K Max-Context Scaling Benchmark (`--max-seq 131072` / `--ctx-size 131072`)

At 120K context, **QFlash sweeps all 4 metrics** — decode speed, cached Time-To-First-Token (TTFT), long-context prefill speed, and unified memory footprint *(baseline `v1` 128K sweep; `v2` further improves prefill by ~1.5×)*:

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

Raw JSON logs for every run (`qflash v1`, `qflash v2`, `MTPLX 2.13.3`, and `mlx-serve`) are checked into [`benchmarks/`](benchmarks/).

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

### Step 8: `v2` Prefill Acceleration (+52%), Splash-Inspired 384-TG GDN Scan & Exact MTP Sampling
- **The bottleneck:** Head-to-head benchmarking against `MTPLX 2.13.3` and `mlx-serve` showed `qflash` leading decode by ~2× (`71` vs `42` / `35 tok/s`), but trailing on cold short-context prefill (`219` vs `475` / `441 tok/s`) due to `MAX_BATCH=128` expert thrashing, `BM=32` dense QGEMM, and a 48-TG DeltaNet kernel that reloaded SSM state from DRAM every 8 tokens.
- **What we did:**
  - **Splash-inspired 384-TG Register-Resident GDN Scan (`deltanet_prefill_prep/scan/norm_gate`):** Adapted the register-resident scan geometry from `incoai/splash` to M1 Ultra Metal 3.0 — 8 row-blocks per head (**384 TGs**), holding 16 state rows in `float4[4]` registers for the entire chunk with 16-token SRAM staging + register prefetch (**4.66× faster** DeltaNet prefill: `262.6 ms → 56.4 ms` per 512 tokens).
  - **`MAX_BATCH=512` + `ExpertTile16` AMX MoE (`moe_group_experts16`, `moe_routed_amx16_gu/down`):** Reuses every dequantized expert weight tile across up to 16 tokens (~3.6× fewer expert DRAM reads per token) with fast-skip on sparse tails.
  - **`BM=64 × BN=32` AMX Dense Prefill GEMM (`qgemm_prefill_sgmm64`):** Cuts dense projection DRAM weight reads in half (HC Pre-Mix **1.75× faster**, MoE Shared **1.60× faster**).
  - **Exact MTP Speculative Sampling & API Polish:** Added `temperature`, `top_p`, `top_k`, and `seed` with mathematically exact speculative rejection sampling (**65.94 tok/s** at `temp=0.7`, `83.1%` MTP acceptance — **1.62× faster** than MTPLX's sampled path, zero overhead on `temp=0` greedy), fixed `finish_reason: "length"` at `max_tokens`, and raised the default server context window to **128K (`131072`)**.
- **The gain:** Cold 4.5K prefill jumped **+46.5%** (`20.2 s → 13.8 s`), cold 7K prefill jumped **+51.8%** (`32.7 s → 21.5 s`), and warm coding decode rose to **73.17 tok/s**.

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
- `--max-seq <N>` — Context window size (default `16384` CLI / `131072` server)
- `--mtp <0..4>` — Speculative lookahead depth (default `3`; `0` disables MTP)
- `--warm` — Warm up GPU pipelines before timing
- `--no-engram` — Disable SSD Engram lookup (for debugging)

### 5. Run the OpenAI-Compatible API Server
Start the local inference server (bound safely to `127.0.0.1:8080`, defaults to 128K context):
```bash
# Default full 128K context (~74 GB RAM)
./qflash --serve --port 8080 --mtp 3

# Or smaller 32K context (~69 GB RAM)
./qflash --serve --port 8080 --mtp 3 --max-seq 32768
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
