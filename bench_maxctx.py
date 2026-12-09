#!/usr/bin/env python3
"""Apples-to-apples 128K Max-Context Scaling Benchmark (32K -> 64K -> 120K + 120K Turn 2) for QFlash vs mlx-serve."""
import json
import subprocess
import sys
import time
import urllib.request


def make_code_doc(idx: int) -> str:
    """Realistic diverse C++/Metal systems code blocks (~263 tokens each)."""
    return (
        f"// --- Module {idx:03d}: RingBuffer & Scheduler Kernel ---\n"
        f"namespace qflash_mod_{idx} {{\n"
        f"struct TaskDescriptor_{idx} {{\n"
        f"    uint64_t id;\n"
        f"    uint32_t priority;\n"
        f"    uint32_t layer_offset;\n"
        f"    float scale_factor;\n"
        f"}};\n"
        f"class RingQueue_{idx} {{\n"
        f"    static constexpr size_t CAP = {1024 + (idx % 16) * 256};\n"
        f"    TaskDescriptor_{idx} buf_[CAP];\n"
        f"    size_t head_ = 0, tail_ = 0;\n"
        f"public:\n"
        f"    bool push(const TaskDescriptor_{idx}& item) {{\n"
        f"        size_t next = (head_ + 1) % CAP;\n"
        f"        if (next == tail_) return false;\n"
        f"        buf_[head_] = item;\n"
        f"        head_ = next;\n"
        f"        return true;\n"
        f"    }}\n"
        f"    bool pop(TaskDescriptor_{idx}& out) {{\n"
        f"        if (tail_ == head_) return false;\n"
        f"        out = buf_[tail_];\n"
        f"        tail_ = (tail_ + 1) % CAP;\n"
        f"        return true;\n"
        f"    }}\n"
        f"}};\n"
        f"}} // namespace qflash_mod_{idx}\n\n"
    )


def build_corpus(n_blocks: int, start_idx: int = 0) -> str:
    return "".join(make_code_doc(i) for i in range(start_idx, start_idx + n_blocks))


def stream_chat(base_url: str, model: str, messages, max_tokens=140, extra=None):
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if extra:
        payload.update(extra)
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer bench"},
    )
    t0 = time.perf_counter()
    first_tok_t = None
    chunks = 0
    content_parts = []
    usage = {}

    with urllib.request.urlopen(req, timeout=1200) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if not body or body == "[DONE]":
                continue
            try:
                obj = json.loads(body)
            except Exception:
                continue
            if "usage" in obj and obj["usage"]:
                usage = obj["usage"]
            choices = obj.get("choices") or []
            if choices:
                delta = choices[0].get("delta") or {}
                ct = delta.get("content") or ""
                rc = delta.get("reasoning_content") or delta.get("reasoning") or ""
                if ct or rc:
                    if first_tok_t is None:
                        first_tok_t = time.perf_counter()
                    chunks += 1
                    if ct:
                        content_parts.append(ct)

    t1 = time.perf_counter()
    if first_tok_t is None:
        first_tok_t = t1

    ttft_ms = (first_tok_t - t0) * 1000.0
    decode_s = max(1e-6, t1 - first_tok_t)
    prompt_toks = int(usage.get("prompt_tokens") or 0)
    comp_toks = int(usage.get("completion_tokens") or chunks)
    cached_toks = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    new_toks = max(1, prompt_toks - cached_toks)
    decode_tps = (max(1, comp_toks - 1) / decode_s) if comp_toks > 1 else 0.0
    prefill_tps = (new_toks / (ttft_ms / 1000.0)) if ttft_ms > 0 else 0.0

    return {
        "prompt_tokens": prompt_toks,
        "cached_tokens": cached_toks,
        "new_tokens": new_toks,
        "completion_tokens": comp_toks,
        "ttft_ms": round(ttft_ms, 1),
        "prefill_tps": round(prefill_tps, 1),
        "decode_tps": round(decode_tps, 2),
        "ms_per_tok": round(1000.0 / decode_tps, 2) if decode_tps > 0 else 0.0,
        "content": "".join(content_parts),
    }


def get_mem_gb(pid: int):
    rss_gb = 0.0
    foot_gb = 0.0
    try:
        out = subprocess.check_output(["ps", "-o", "rss=", "-p", str(pid)], text=True).strip()
        rss_gb = int(out) / (1024 * 1024)
    except Exception:
        pass
    try:
        out = subprocess.check_output(["footprint", "-p", str(pid)], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            if "phys_footprint:" in line or "Physical footprint:" in line:
                parts = line.split()
                for i, p in enumerate(parts):
                    if p.endswith("GB") or p == "GB":
                        val = p[:-2] if p.endswith("GB") and len(p) > 2 else parts[i - 1]
                        foot_gb = float(val)
                        break
                    if p.endswith("MB") or p == "MB":
                        val = p[:-2] if p.endswith("MB") and len(p) > 2 else parts[i - 1]
                        foot_gb = float(val) / 1024.0
                        break
    except Exception:
        pass
    return {"rss_gb": round(rss_gb, 2), "phys_footprint_gb": round(foot_gb, 2)}


def main():
    name = sys.argv[1]
    base_url = sys.argv[2]
    model = sys.argv[3]
    pid = int(sys.argv[4])
    out_json = sys.argv[5]

    print(f"=== 128K MAX-CONTEXT BENCHMARK: {name} (pid={pid}) ===", flush=True)
    stream_chat(base_url, model, [{"role": "user", "content": "Say OK."}], max_tokens=6, extra={"enable_thinking": False})

    # Growing multi-turn conversation so BOTH engines leverage prefix caching across 32K -> 64K -> 120K!
    # ~263 tokens/block -> 122 blocks ≈ 32K, +122 blocks ≈ 64K, +212 blocks ≈ 120K!
    sys_msg = {"role": "system", "content": "You are a C++20 systems engineer. Answer concisely with clean code."}
    msgs = [sys_msg]

    # Tier 1: ~32K context (122 blocks)
    u32 = {"role": "user", "content": build_corpus(122, 0) + "\nWrite a concise C++20 `ThreadSafeQueue` wrapper using `std::atomic<size_t>` with `try_push` and `try_pop`."}
    msgs.append(u32)
    r32 = stream_chat(base_url, model, msgs, max_tokens=140, extra={"enable_thinking": False})
    print(f"32K ctx: {r32['prompt_tokens']}p (cached={r32['cached_tokens']}, new={r32['new_tokens']}) -> {r32['completion_tokens']}g | TTFT={r32['ttft_ms']}ms ({r32['prefill_tps']} tok/s) | decode={r32['decode_tps']} tok/s ({r32['ms_per_tok']} ms/tok)", flush=True)
    msgs.append({"role": "assistant", "content": r32["content"]})

    # Tier 2: ~64K context (+122 blocks)
    u64 = {"role": "user", "content": build_corpus(122, 122) + "\nNow write a concise C++20 `PriorityScheduler` class using `std::priority_queue` for `TaskDescriptor_200`."}
    msgs.append(u64)
    r64 = stream_chat(base_url, model, msgs, max_tokens=140, extra={"enable_thinking": False})
    print(f"64K ctx: {r64['prompt_tokens']}p (cached={r64['cached_tokens']}, new={r64['new_tokens']}) -> {r64['completion_tokens']}g | TTFT={r64['ttft_ms']}ms ({r64['prefill_tps']} tok/s) | decode={r64['decode_tps']} tok/s ({r64['ms_per_tok']} ms/tok)", flush=True)
    msgs.append({"role": "assistant", "content": r64["content"]})

    # Tier 3: ~120K context (+212 blocks -> ~120,000 tokens inside 131,072 window!)
    u120 = {"role": "user", "content": build_corpus(212, 244) + "\nWrite a concise C++20 `WorkStealingPool` struct with `submit` and `steal` methods for `TaskDescriptor_400`."}
    msgs.append(u120)
    r120 = stream_chat(base_url, model, msgs, max_tokens=140, extra={"enable_thinking": False})
    print(f"120K ctx: {r120['prompt_tokens']}p (cached={r120['cached_tokens']}, new={r120['new_tokens']}) -> {r120['completion_tokens']}g | TTFT={r120['ttft_ms']}ms ({r120['prefill_tps']} tok/s) | decode={r120['decode_tps']} tok/s ({r120['ms_per_tok']} ms/tok)", flush=True)
    msgs.append({"role": "assistant", "content": r120["content"]})

    # Tier 4: 120K Cached Turn 2 (short coding follow-up at full 120K context!)
    u120_t2 = {"role": "user", "content": "Add a concise `size()` and `empty()` helper to `WorkStealingPool` in C++20."}
    msgs.append(u120_t2)
    r120_t2 = stream_chat(base_url, model, msgs, max_tokens=120, extra={"enable_thinking": False})
    print(f"120K T2 (cached): {r120_t2['prompt_tokens']}p (cached={r120_t2['cached_tokens']}, new={r120_t2['new_tokens']}) -> {r120_t2['completion_tokens']}g | TTFT={r120_t2['ttft_ms']}ms | decode={r120_t2['decode_tps']} tok/s ({r120_t2['ms_per_tok']} ms/tok)", flush=True)

    mem = get_mem_gb(pid)
    print(f"Memory @ 120K (PID {pid}): RSS={mem['rss_gb']} GB | phys_footprint={mem['phys_footprint_gb']} GB", flush=True)

    res = {
        "engine": name,
        "model": model,
        "ctx_32k": {k: v for k, v in r32.items() if k != "content"},
        "ctx_64k": {k: v for k, v in r64.items() if k != "content"},
        "ctx_120k": {k: v for k, v in r120.items() if k != "content"},
        "ctx_120k_cached": {k: v for k, v in r120_t2.items() if k != "content"},
        "memory_120k": mem,
    }
    with open(out_json, "w") as f:
        json.dump(res, f, indent=2)
    print(f"Saved {out_json}", flush=True)


if __name__ == "__main__":
    main()
