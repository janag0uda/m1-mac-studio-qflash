#!/usr/bin/env python3
"""Apples-to-apples OpenAI SSE benchmark harness for QFlash vs mlx-serve on Apple M1 Ultra."""
import json
import subprocess
import sys
import time
import urllib.request

CODING_PROMPT = (
    "Write a concise, well-structured C++20 implementation of a thread-safe LRU cache "
    "with get and put in O(1) time. Include brief comments."
)

AGENT_SYSTEM = (
    "You are a senior systems engineer coding agent operating in ~/projects/qwen-flash-engine.\n"
    "Follow strict verification rules: read files before editing, keep changes minimal, report exact metrics.\n\n"
    + (
        "Repository architecture notes: QFlash implements a 48-layer Qwen3.8-Flash-Next engine with "
        "36 Gated DeltaNet linear attention layers, 12 full GQA attention layers with Top-512 Query-Sparse "
        "Attention (QSA) past 2,048 tokens, 4-stream Hyper-Connections, 512 routed MoE experts (top-10 + "
        "1 shared expert), a 32 GB NVMe-streamed Engram n-gram table, and native MTP-3 speculative decoding.\n"
    ) * 34
)

AGENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Execute a bash command in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string", "description": "Shell command"}},
                "required": ["command"],
            },
        },
    }
]

LONG_4K_PROMPT = (
    (
        "You are auditing a bare-metal C++20 and Metal 3.0 LLM inference engine targeting Apple Silicon "
        "M1 Ultra unified memory with 48 GPU cores, 800 GB/s memory bandwidth, hybrid Gated DeltaNet "
        "recurrence, Top-512 block-sparse QSA attention, 4-stream Hyper-Connections, and 512 routed MoE experts. "
    ) * 86
    + "\n\nSummarize the 4 key architectural pillars in concise bullet points."
)


def stream_chat(base_url: str, model: str, messages, max_tokens=160, extra=None):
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
    reason_parts = []
    usage = {}
    qmetrics = None

    with urllib.request.urlopen(req, timeout=300) as resp:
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
            if "qflash_metrics" in obj:
                qmetrics = obj["qflash_metrics"]
            choices = obj.get("choices") or []
            if choices:
                delta = choices[0].get("delta") or {}
                rc = delta.get("reasoning_content") or delta.get("reasoning") or ""
                ct = delta.get("content") or ""
                tc = delta.get("tool_calls")
                if rc or ct or tc:
                    if first_tok_t is None:
                        first_tok_t = time.perf_counter()
                    chunks += 1
                    if rc:
                        reason_parts.append(rc)
                    if ct:
                        content_parts.append(ct)

    t1 = time.perf_counter()
    if first_tok_t is None:
        first_tok_t = t1

    ttft_ms = (first_tok_t - t0) * 1000.0
    decode_s = max(1e-6, t1 - first_tok_t)
    total_ms = (t1 - t0) * 1000.0
    prompt_toks = int(usage.get("prompt_tokens") or 0)
    comp_toks = int(usage.get("completion_tokens") or chunks)
    # Effective client decode tok/s (first token arrives at first_tok_t, remaining comp_toks-1 over decode_s)
    client_decode_tps = (max(1, comp_toks - 1) / decode_s) if comp_toks > 1 else (comp_toks / max(1e-6, t1 - t0))
    prefill_tps = (prompt_toks / (ttft_ms / 1000.0)) if (prompt_toks > 0 and ttft_ms > 0) else 0.0

    return {
        "prompt_tokens": prompt_toks,
        "completion_tokens": comp_toks,
        "ttft_ms": round(ttft_ms, 1),
        "total_ms": round(total_ms, 1),
        "prefill_tps": round(prefill_tps, 1),
        "decode_tps": round(client_decode_tps, 2),
        "ms_per_tok": round(1000.0 / client_decode_tps, 2) if client_decode_tps > 0 else 0.0,
        "cached_tokens": int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
        "content": "".join(content_parts),
        "reasoning": "".join(reason_parts),
        "qflash_metrics": qmetrics,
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

    print(f"=== BENCHMARKING {name} ({base_url}, model={model}, pid={pid}) ===", flush=True)

    # Warmup
    w0 = stream_chat(base_url, model, [{"role": "user", "content": "Say OK."}], max_tokens=8, extra={"enable_thinking": False})
    print(f"Warmup: {w0['ttft_ms']} ms | {w0['completion_tokens']} tok", flush=True)

    # W1: Coding decode (2 runs, take run 2 warm)
    r1a = stream_chat(base_url, model, [{"role": "user", "content": CODING_PROMPT}], max_tokens=160, extra={"enable_thinking": False})
    r1b = stream_chat(base_url, model, [{"role": "user", "content": CODING_PROMPT}], max_tokens=160, extra={"enable_thinking": False})
    print(f"W1 Coding (run1): {r1a['prompt_tokens']}p -> {r1a['completion_tokens']}g | TTFT={r1a['ttft_ms']}ms | decode={r1a['decode_tps']} tok/s ({r1a['ms_per_tok']} ms/tok)", flush=True)
    print(f"W1 Coding (run2): {r1b['prompt_tokens']}p -> {r1b['completion_tokens']}g | TTFT={r1b['ttft_ms']}ms | decode={r1b['decode_tps']} tok/s ({r1b['ms_per_tok']} ms/tok)", flush=True)

    # W2: 2.6K Multi-Turn Agent Prefix Cache (Turn 1 cold -> Turn 2 follow-up -> Fresh /new session)
    sys_msg = {"role": "system", "content": AGENT_SYSTEM}
    u1 = {"role": "user", "content": "What are the 4 attention/MoE dimensions of this model in one short sentence?"}
    r2a = stream_chat(base_url, model, [sys_msg, u1], max_tokens=80, extra={"tools": AGENT_TOOLS, "reasoning_effort": "low"})
    print(f"W2a Agent Turn 1 (cold 2.6K): {r2a['prompt_tokens']}p -> {r2a['completion_tokens']}g | TTFT={r2a['ttft_ms']}ms | decode={r2a['decode_tps']} tok/s", flush=True)

    a1 = {"role": "assistant", "content": r2a["content"]}
    if r2a["reasoning"]:
        a1["reasoning_content"] = r2a["reasoning"]
    u2 = {"role": "user", "content": "Now give me just the number of routed experts and top-k."}
    r2b = stream_chat(base_url, model, [sys_msg, u1, a1, u2], max_tokens=64, extra={"tools": AGENT_TOOLS, "reasoning_effort": "low"})
    print(f"W2b Agent Turn 2 (cached):    {r2b['prompt_tokens']}p (cached={r2b['cached_tokens']}) -> {r2b['completion_tokens']}g | TTFT={r2b['ttft_ms']}ms | decode={r2b['decode_tps']} tok/s", flush=True)

    u_new = {"role": "user", "content": "How many layers use Gated DeltaNet vs Full Attention?"}
    r2c = stream_chat(base_url, model, [sys_msg, u_new], max_tokens=64, extra={"tools": AGENT_TOOLS, "reasoning_effort": "low"})
    print(f"W2c Agent /new (sys cache):   {r2c['prompt_tokens']}p (cached={r2c['cached_tokens']}) -> {r2c['completion_tokens']}g | TTFT={r2c['ttft_ms']}ms | decode={r2c['decode_tps']} tok/s", flush=True)

    # W3: 4K Long-Context Prefill + Decode (QSA active past 2,048)
    r3 = stream_chat(base_url, model, [{"role": "user", "content": LONG_4K_PROMPT}], max_tokens=120, extra={"enable_thinking": False})
    print(f"W3 4K QSA Prefill+Decode:     {r3['prompt_tokens']}p -> {r3['completion_tokens']}g | TTFT={r3['ttft_ms']}ms ({r3['prefill_tps']} tok/s) | decode={r3['decode_tps']} tok/s", flush=True)

    mem = get_mem_gb(pid)
    print(f"W4 Memory (PID {pid}): RSS={mem['rss_gb']} GB | phys_footprint={mem['phys_footprint_gb']} GB", flush=True)

    results = {
        "engine": name,
        "model": model,
        "w1_coding_run1": {k: v for k, v in r1a.items() if k not in ("content", "reasoning")},
        "w1_coding_run2": {k: v for k, v in r1b.items() if k not in ("content", "reasoning")},
        "w2a_agent_cold": {k: v for k, v in r2a.items() if k not in ("content", "reasoning")},
        "w2b_agent_turn2": {k: v for k, v in r2b.items() if k not in ("content", "reasoning")},
        "w2c_agent_new": {k: v for k, v in r2c.items() if k not in ("content", "reasoning")},
        "w3_long_4k": {k: v for k, v in r3.items() if k not in ("content", "reasoning")},
        "memory": mem,
    }
    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Saved {out_json}", flush=True)


if __name__ == "__main__":
    main()
