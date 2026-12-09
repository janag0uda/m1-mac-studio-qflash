#!/usr/bin/env python3
"""Build separate single-screen dark vibrant 128K Max-Context QFlash vs mlx-serve dashboard (showcase-128k.html)."""
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMG_PATH = ROOT / "mac-studio-hero.jpg"
OUT_PATH = ROOT / "showcase-128k.html"

b64 = base64.b64encode(IMG_PATH.read_bytes()).decode("ascii")
IMG_DATA_URI = f"data:image/jpeg;base64,{b64}"

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>QFlash vs mlx-serve — 128K Max Context on Apple M1 Ultra</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  :root {
    color-scheme: dark;
    --bg: #060a0e;
    --surface: #0c121a;
    --surface-2: #111a26;
    --border: #1d2b3c;
    --border-hi: #2b3f57;

    --ink: #f1f5f9;
    --ink-2: #a3b6ca;
    --ink-3: #7f95ad;

    --cyan: #22d3ee;
    --cyan-ink: #041d24;
    --cyan-soft: rgba(34, 211, 238, 0.14);
    --cyan-border: rgba(34, 211, 238, 0.4);

    --coral: #fb7185;
    --coral-soft: rgba(251, 113, 133, 0.14);
    --coral-border: rgba(251, 113, 133, 0.4);

    --emerald: #34d399;
    --emerald-soft: rgba(52, 211, 153, 0.14);
    --emerald-border: rgba(52, 211, 153, 0.4);

    --violet: #a78bfa;
    --violet-soft: rgba(167, 139, 250, 0.14);
    --violet-border: rgba(167, 139, 250, 0.4);

    --amber: #fbbf24;
    --mlx: #64748b;
    --mlx-track: #182332;

    --radius: 14px;
    --gap: 12px;
    --font-sans: "Schibsted Grotesk", -apple-system, BlinkMacSystemFont, sans-serif;
    --font-mono: "IBM Plex Mono", ui-monospace, "SF Mono", Menlo, monospace;

    --scrollbar-track: #090e15;
    --scrollbar-thumb: #334861;
    scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
    accent-color: var(--cyan);
  }

  @supports not (scrollbar-color: auto) {
    html { scrollbar-width: auto; }
    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: var(--scrollbar-track); }
    ::-webkit-scrollbar-thumb { background: var(--scrollbar-thumb); border-radius: 999px; }
  }

  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  ::selection { background: var(--cyan); color: var(--cyan-ink); }

  html, body {
    background: var(--bg);
    color: var(--ink);
    font-family: var(--font-sans);
    -webkit-font-smoothing: antialiased;
    text-rendering: optimizeLegibility;
  }

  body {
    block-size: 100dvb;
    overflow: hidden;
    padding: 12px 16px;
    display: flex;
    flex-direction: column;
    align-items: center;
  }

  .stage {
    inline-size: 100%;
    max-inline-size: 1440px;
    block-size: 100%;
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) minmax(0, 1fr);
    gap: var(--gap);
  }

  .num { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }

  .topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-inline: 2px;
  }

  .brand {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    font-size: 1rem;
    letter-spacing: -0.02em;
  }

  .brand-tag {
    font-family: var(--font-mono);
    font-size: 0.76rem;
    font-weight: 500;
    color: var(--coral);
    background: var(--coral-soft);
    border: 1px solid var(--coral-border);
    padding: 2px 8px;
    border-radius: 6px;
  }

  .top-right { display: flex; align-items: center; gap: 8px; }

  .live-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 5px 11px;
    border-radius: 999px;
    background: var(--surface);
    border: 1px solid var(--border);
    font-family: var(--font-mono);
    font-size: 0.76rem;
    color: var(--ink-2);
  }

  .live-dot { inline-size: 7px; block-size: 7px; border-radius: 50%; background: var(--mlx); }
  .live-pill[data-live="ready"] { border-color: var(--emerald-border); color: var(--ink); }
  .live-pill[data-live="ready"] .live-dot { background: var(--emerald); }

  .ctrl-btn {
    appearance: none;
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--ink-2);
    font-family: var(--font-sans);
    font-size: 0.78rem;
    font-weight: 600;
    padding: 5px 11px;
    border-radius: 999px;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease;
  }

  .ctrl-btn:hover { background: var(--surface-2); color: var(--ink); border-color: var(--border-hi); }
  .ctrl-btn:focus-visible { outline: 2px solid var(--cyan); outline-offset: 2px; }

  .row-top {
    display: grid;
    grid-template-columns: 1.24fr 1.02fr 0.96fr;
    gap: var(--gap);
    min-block-size: 0;
  }

  .row-bot {
    display: grid;
    grid-template-columns: 1.08fr 1.06fr 1.08fr;
    gap: var(--gap);
    min-block-size: 0;
  }

  .panel {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    min-block-size: 0;
    min-inline-size: 0;
    overflow: hidden;
  }

  .p-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-shrink: 0; }
  .p-title { font-size: 0.98rem; font-weight: 700; letter-spacing: -0.02em; color: var(--ink); }

  .badge {
    font-family: var(--font-mono);
    font-size: 0.75rem;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 6px;
    white-space: nowrap;
  }

  .b-cyan { color: var(--cyan); background: var(--cyan-soft); border: 1px solid var(--cyan-border); }
  .b-coral { color: var(--coral); background: var(--coral-soft); border: 1px solid var(--coral-border); }
  .b-emerald { color: var(--emerald); background: var(--emerald-soft); border: 1px solid var(--emerald-border); }
  .b-violet { color: var(--violet); background: var(--violet-soft); border: 1px solid var(--violet-border); }

  /* PANEL 1: HERO + MAC STUDIO PHOTO */
  .hero-panel { display: grid; grid-template-rows: auto minmax(0, 1fr) auto; gap: 10px; }
  .hero-top { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
  .hero-h1 { font-size: clamp(1.45rem, 1.95vw, 1.9rem); font-weight: 700; letter-spacing: -0.03em; line-height: 1.05; }
  .hero-h1 .c { color: var(--cyan); }
  .hero-h1 .v { color: var(--ink-3); font-weight: 500; }

  .hero-photo-wrap {
    position: relative;
    border-radius: 10px;
    overflow: hidden;
    background: #060a0e;
    border: 1px solid var(--border);
    min-block-size: 0;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .hero-photo-wrap img {
    inline-size: 100%;
    block-size: 100%;
    object-fit: cover;
    object-position: center 54%;
    display: block;
  }

  .hero-kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .kpi {
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 8px 10px;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .kpi-val { font-family: var(--font-mono); font-size: 1.15rem; font-weight: 700; letter-spacing: -0.02em; line-height: 1.1; }
  .kpi-vs { font-family: var(--font-mono); font-size: 0.75rem; color: var(--ink-2); white-space: nowrap; }
  .kpi-lbl { font-size: 0.76rem; color: var(--ink-3); }

  /* PANEL 2: 120K 1,000-TOKEN RACE */
  .race-legend-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin-block-start: 8px; flex-shrink: 0; }
  .rl-col { background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px; padding: 6px 8px; display: flex; flex-direction: column; gap: 1px; }
  .rl-name { font-size: 0.75rem; color: var(--ink-2); display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
  .dot { inline-size: 7px; block-size: 7px; border-radius: 50%; flex-shrink: 0; }
  .rl-time { font-family: var(--font-mono); font-size: 0.98rem; font-weight: 700; }
  .rl-tps { font-family: var(--font-mono); font-size: 0.75rem; color: var(--ink-3); }
  .race-svg-wrap { flex: 1; min-block-size: 0; display: grid; place-items: center; margin-block-start: 4px; }
  #race-svg { inline-size: 100%; block-size: 100%; max-inline-size: 316px; max-block-size: 254px; }

  /* PANEL 3: 128K MEMORY FOOTPRINT */
  .mem-svg-wrap { flex: 1; min-block-size: 0; display: flex; align-items: center; justify-content: center; margin-block-start: 6px; }
  #mem-svg { inline-size: 100%; block-size: 100%; }

  /* PANEL 4: 128K PREFILL & TTFT DUELS */
  .duel-stack { flex: 1; min-block-size: 0; display: flex; flex-direction: column; justify-content: space-between; gap: 8px; margin-block-start: 10px; }
  .duel { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; display: flex; flex-direction: column; gap: 6px; }
  .duel-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 0.8rem; }
  .duel-name { font-weight: 600; color: var(--ink); }
  .duel-stat { font-family: var(--font-mono); font-size: 0.78rem; display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
  .track-pair { display: flex; flex-direction: column; gap: 4px; }
  .t-row { display: grid; grid-template-columns: 74px 1fr; align-items: center; gap: 8px; }
  .t-lbl { font-family: var(--font-mono); font-size: 0.75rem; color: var(--ink-3); }
  .rail { block-size: 8px; border-radius: 999px; background: var(--mlx-track); overflow: hidden; }
  .fill { block-size: 100%; border-radius: 999px; transform-origin: left center; }

  /* PANEL 5: 120K MTP-3 BURST vs MLX-SERVE */
  .mtp-body { flex: 1; min-block-size: 0; display: flex; flex-direction: column; justify-content: space-between; gap: 8px; margin-block-start: 10px; }
  .stream-lane { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; display: flex; flex-direction: column; gap: 7px; }
  .lane-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 0.8rem; }
  .tok-grid { display: grid; grid-template-columns: repeat(16, 1fr); gap: 3px; }
  .tok-cell { aspect-ratio: 1; border-radius: 3px; background: #1a2535; transition: background-color 140ms ease; }
  .tok-cell.qf-draft { background: var(--cyan); }
  .tok-cell.qf-bonus { background: var(--emerald); }
  .tok-cell.mlx-on { background: var(--mlx); }
  .mtp-metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 7px; }
  .mm-box { background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 7px 9px; display: flex; flex-direction: column; gap: 1px; }
  .mm-box strong { font-family: var(--font-mono); font-size: 0.96rem; font-weight: 700; }
  .mm-box span { font-size: 0.75rem; color: var(--ink-3); }

  /* PANEL 6: 32K -> 64K -> 120K SCALING CURVES */
  .scatter-wrap { flex: 1; min-block-size: 0; display: flex; flex-direction: column; justify-content: space-between; gap: 8px; margin-block-start: 8px; }
  #scatter-svg { inline-size: 100%; block-size: 100%; min-block-size: 0; flex: 1; }
  .stack-strip { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; flex-shrink: 0; }
  .st-chip { background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 7px 10px; display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 0.76rem; }
  .st-chip span { color: var(--ink-2); }
  .st-chip strong { font-family: var(--font-mono); font-size: 0.78rem; }

  @media (max-width: 1060px), (max-height: 700px) {
    body { block-size: auto; min-block-size: 100dvb; overflow: auto; padding: 12px; }
    .stage { block-size: auto; grid-template-rows: auto auto auto; }
    .row-top, .row-bot { grid-template-columns: 1fr; }
    .hero-photo-wrap { aspect-ratio: 16 / 9; }
    #race-svg { max-block-size: 240px; }
    #mem-svg { min-block-size: 250px; }
    #scatter-svg { min-block-size: 230px; }
  }

  @media (max-width: 520px) {
    .hero-kpis, .race-legend-row, .mtp-metrics, .stack-strip { grid-template-columns: 1fr; }
    .topbar { flex-wrap: wrap; }
  }

  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { transition-duration: 0.01ms !important; animation-duration: 0.01ms !important; }
  }

  @media (forced-colors: active) {
    .panel, .kpi, .rl-col, .duel, .stream-lane, .mm-box, .st-chip, .badge, .ctrl-btn { border: 1px solid CanvasText; }
  }
</style>
</head>
<body>
<div class="stage">

  <!-- TOP BAR -->
  <header class="topbar">
    <div class="brand">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="2" y="2" width="9" height="9" rx="2.5" fill="#22d3ee"/>
        <rect x="13" y="2" width="9" height="9" rx="2.5" fill="#fb7185"/>
        <rect x="2" y="13" width="9" height="9" rx="2.5" fill="#a78bfa"/>
        <rect x="13" y="13" width="9" height="9" rx="2.5" fill="#34d399"/>
      </svg>
      <span>QFlash Engine</span>
      <span class="brand-tag">128K Max-Context Benchmark · M1 Ultra</span>
    </div>

    <div class="top-right">
      <div class="live-pill" id="live-pill" data-live="offline">
        <span class="live-dot" aria-hidden="true"></span>
        <span id="live-pill-text">131,072 Context · Qwen3.8-Flash-Next</span>
      </div>
      <button type="button" class="ctrl-btn" id="btn-replay">
        <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true">
          <path d="M2.5 8a5.5 5.5 0 1 0 1.4-3.7M2.5 2.8v2.5H5"/>
        </svg>
        Replay
      </button>
      <button type="button" class="ctrl-btn" id="btn-pause">Pause</button>
    </div>
  </header>

  <!-- ==================== ROW 1 ==================== -->
  <section class="row-top" aria-label="128K Mac Studio hero, 120K decode race, and 128K memory footprint">

    <!-- 1. HERO + REAL MAC STUDIO PHOTO -->
    <article class="panel hero-panel">
      <div class="hero-top">
        <h1 class="hero-h1"><span class="c">QFlash</span> <span class="v">vs</span> mlx-serve <span style="color: var(--coral)">@ 128K</span></h1>
        <span class="badge b-emerald">Sweeps 4 / 4</span>
      </div>

      <div class="hero-photo-wrap">
        <img src="__MAC_STUDIO_DATA_URI__" alt="Apple Mac Studio M1 Ultra brushed aluminum workstation on dark surface with cyan and coral rim lighting" width="1120" height="630">
      </div>

      <div class="hero-kpis">
        <div class="kpi">
          <span class="kpi-val" style="color: var(--cyan)">59.5 tok/s</span>
          <span class="kpi-vs">vs 23.7 · 2.51×</span>
          <span class="kpi-lbl">120K Decode</span>
        </div>
        <div class="kpi">
          <span class="kpi-val" style="color: var(--coral)">192.8 tok/s</span>
          <span class="kpi-vs">vs 136.0 · 1.42×</span>
          <span class="kpi-lbl">120K Prefill</span>
        </div>
        <div class="kpi">
          <span class="kpi-val" style="color: var(--emerald)">1.05 s</span>
          <span class="kpi-vs">vs 4.34 s · 4.11×</span>
          <span class="kpi-lbl">120K Cached TTFT</span>
        </div>
      </div>
    </article>

    <!-- 2. LIVE 1,000-TOKEN RACE AT 120K CONTEXT -->
    <article class="panel">
      <div class="p-head">
        <h2 class="p-title">1,000-Token Race @ 120K Ctx</h2>
        <span class="badge b-cyan">▲ 25.3 s faster</span>
      </div>

      <div class="race-legend-row">
        <div class="rl-col">
          <span class="rl-name"><span class="dot" style="background: var(--cyan)"></span>QFlash T2</span>
          <span class="rl-time" style="color: var(--cyan)" id="t-mix">16.8 s</span>
          <span class="rl-tps">59.5 tok/s</span>
        </div>
        <div class="rl-col">
          <span class="rl-name"><span class="dot" style="background: var(--coral)"></span>QFlash 120K</span>
          <span class="rl-time" style="color: var(--coral)" id="t-4b">17.3 s</span>
          <span class="rl-tps">57.8 tok/s</span>
        </div>
        <div class="rl-col">
          <span class="rl-name"><span class="dot" style="background: var(--mlx)"></span>mlx-serve</span>
          <span class="rl-time" style="color: var(--ink-2)" id="t-mlx">42.1 s</span>
          <span class="rl-tps">23.7 tok/s</span>
        </div>
      </div>

      <div class="race-svg-wrap">
        <svg id="race-svg" viewBox="0 0 320 268" aria-label="Animated concentric 1,000-token decode race at 120K context comparing QFlash and mlx-serve">
          <g stroke="#223247" stroke-width="1.2">
            <line x1="160" y1="18" x2="160" y2="27"/>
            <line x1="272" y1="134" x2="281" y2="134"/>
            <line x1="160" y1="241" x2="160" y2="250"/>
            <line x1="39"  y1="134" x2="48"  y2="134"/>
          </g>
          <g fill="#8ca2ba" font-size="11" font-family="IBM Plex Mono, monospace" text-anchor="middle">
            <text x="160" y="13">0</text>
            <text x="286" y="138" text-anchor="start">250</text>
            <text x="160" y="264">500 tok</text>
            <text x="34"  y="138" text-anchor="end">750</text>
          </g>

          <circle cx="160" cy="134" r="98" fill="none" stroke="#182332" stroke-width="13"/>
          <circle cx="160" cy="134" r="78" fill="none" stroke="#182332" stroke-width="13"/>
          <circle cx="160" cy="134" r="58" fill="none" stroke="#182332" stroke-width="13"/>

          <circle id="arc-mlx" cx="160" cy="134" r="98" fill="none" stroke="#64748b" stroke-width="13" stroke-linecap="round" transform="rotate(-90 160 134)"/>
          <circle id="arc-4b"  cx="160" cy="134" r="78" fill="none" stroke="#fb7185" stroke-width="13" stroke-linecap="round" transform="rotate(-90 160 134)"/>
          <circle id="arc-mix" cx="160" cy="134" r="58" fill="none" stroke="#22d3ee" stroke-width="13" stroke-linecap="round" transform="rotate(-90 160 134)"/>

          <text x="160" y="130" text-anchor="middle" fill="#f1f5f9" font-size="22" font-weight="700" font-family="IBM Plex Mono, monospace" id="race-center">1,000</text>
          <text x="160" y="148" text-anchor="middle" fill="#8ca2ba" font-size="11" font-family="Schibsted Grotesk, sans-serif">tokens · 5×</text>
        </svg>
      </div>
    </article>

    <!-- 3. 128K MEMORY FOOTPRINT COMPARISON -->
    <article class="panel">
      <div class="p-head">
        <h2 class="p-title">Memory @ 120K Context</h2>
        <span class="badge b-violet">▼ −5.0 GB vs mlx</span>
      </div>

      <div class="mem-svg-wrap">
        <svg id="mem-svg" viewBox="0 0 360 288" aria-label="Memory footprint comparison at 120K context between naive RAM Engram, mlx-serve, and QFlash">
          <!-- Naive RAM 108 GB -->
          <g class="mem-g">
            <circle cx="56" cy="40" r="33" fill="rgba(251,191,36,0.16)" stroke="#fbbf24" stroke-width="1.6"/>
            <circle class="mem-inner" cx="56" cy="40" r="33" fill="#fbbf24" opacity="0.72"/>
            <text x="106" y="36" fill="#fbbf24" font-family="IBM Plex Mono, monospace" font-size="14" font-weight="700">108+ GB</text>
            <text x="106" y="53" fill="#a3b6ca" font-size="12">Naive RAM-loaded 32 GB Engram</text>
          </g>

          <!-- mlx-serve @ 120K: 79.0 GB -->
          <g class="mem-g">
            <circle cx="56" cy="110" r="29" fill="rgba(100,116,139,0.18)" stroke="#64748b" stroke-width="1.6"/>
            <circle class="mem-inner" cx="56" cy="110" r="29" fill="#64748b" opacity="0.78"/>
            <text x="106" y="106" fill="#cbd5e1" font-family="IBM Plex Mono, monospace" font-size="14" font-weight="700">79.0 GB</text>
            <text x="106" y="123" fill="#a3b6ca" font-size="12">mlx-serve 26.8.11 @ 117K ctx</text>
          </g>

          <!-- QFlash @ 120K: 74.0 GB -->
          <g class="mem-g">
            <circle cx="56" cy="174" r="27" fill="rgba(34,211,238,0.16)" stroke="#22d3ee" stroke-width="1.6"/>
            <circle class="mem-inner" cx="56" cy="174" r="27" fill="#22d3ee" opacity="0.86"/>
            <text x="106" y="170" fill="#22d3ee" font-family="IBM Plex Mono, monospace" font-size="14" font-weight="700">74.0 GB  <tspan fill="#34d399" font-size="12">−5.0 GB</tspan></text>
            <text x="106" y="187" fill="#a3b6ca" font-size="12">QFlash @ 123K ctx (+5G vs 32K)</text>
          </g>

          <!-- 128K KV+QSA Cache: 3.85 GB -->
          <g class="mem-g">
            <circle cx="56" cy="228" r="14" fill="rgba(167,139,250,0.18)" stroke="#a78bfa" stroke-width="1.6"/>
            <circle class="mem-inner" cx="56" cy="228" r="14" fill="#a78bfa" opacity="0.86"/>
            <text x="106" y="224" fill="#a78bfa" font-family="IBM Plex Mono, monospace" font-size="14" font-weight="700">3.85 GB  <tspan fill="#cbd5e1" font-size="12">30 KB/tok</tspan></text>
            <text x="106" y="241" fill="#a3b6ca" font-size="12">Full 131K KV + QSA (13 layers)</text>
          </g>

          <!-- Engram SSD cache: 0.34 GB -->
          <g class="mem-g">
            <circle cx="56" cy="270" r="8" fill="rgba(52,211,153,0.22)" stroke="#34d399" stroke-width="1.6"/>
            <circle class="mem-inner" cx="56" cy="270" r="8" fill="#34d399"/>
            <text x="106" y="268" fill="#34d399" font-family="IBM Plex Mono, monospace" font-size="14" font-weight="700">0.34 GB  <tspan fill="#a78bfa" font-size="12">95.7% hit</tspan></text>
            <text x="106" y="283" fill="#a3b6ca" font-size="12">Engram F_NOCACHE NVMe cache</text>
          </g>
        </svg>
      </div>
    </article>

  </section>

  <!-- ==================== ROW 2 ==================== -->
  <section class="row-bot" aria-label="128K prefill and TTFT duels, 120K token burst comparison, and 32K to 120K scaling curves">

    <!-- 4. 128K PREFILL & CACHED TTFT DUELS -->
    <article class="panel">
      <div class="p-head">
        <h2 class="p-title">128K Prefill &amp; Cached TTFT</h2>
        <span class="badge b-emerald">▲ up to 4.11×</span>
      </div>

      <div class="duel-stack">
        <div class="duel">
          <div class="duel-top">
            <span class="duel-name">120K Cached Turn 2 TTFT</span>
            <span class="duel-stat"><strong style="color: var(--emerald)">1.05 s</strong> <span style="color: var(--ink-3)">vs 4.34 s</span> <span class="badge b-emerald">4.11×</span></span>
          </div>
          <div class="track-pair">
            <div class="t-row"><span class="t-lbl">QFlash</span><div class="rail"><div class="fill anim-bar" style="background: var(--emerald); inline-size: 24.3%"></div></div></div>
            <div class="t-row"><span class="t-lbl">mlx-serve</span><div class="rail"><div class="fill anim-bar" style="background: var(--mlx); inline-size: 100%"></div></div></div>
          </div>
        </div>

        <div class="duel">
          <div class="duel-top">
            <span class="duel-name">120K Prefill Speed (+57K)</span>
            <span class="duel-stat"><strong style="color: var(--coral)">192.8</strong> <span style="color: var(--ink-3)">vs 136.0 tok/s</span> <span class="badge b-coral">1.42×</span></span>
          </div>
          <div class="track-pair">
            <div class="t-row"><span class="t-lbl">QFlash AMX</span><div class="rail"><div class="fill anim-bar" style="background: var(--coral); inline-size: 100%"></div></div></div>
            <div class="t-row"><span class="t-lbl">mlx-serve</span><div class="rail"><div class="fill anim-bar" style="background: var(--mlx); inline-size: 70.5%"></div></div></div>
          </div>
        </div>

        <div class="duel">
          <div class="duel-top">
            <span class="duel-name">64K Prefill Speed (+33K)</span>
            <span class="duel-stat"><strong style="color: var(--cyan)">197.1</strong> <span style="color: var(--ink-3)">vs 180.1 tok/s</span> <span class="badge b-cyan">1.09×</span></span>
          </div>
          <div class="track-pair">
            <div class="t-row"><span class="t-lbl">QFlash AMX</span><div class="rail"><div class="fill anim-bar" style="background: var(--cyan); inline-size: 100%"></div></div></div>
            <div class="t-row"><span class="t-lbl">mlx-serve</span><div class="rail"><div class="fill anim-bar" style="background: var(--mlx); inline-size: 91.4%"></div></div></div>
          </div>
        </div>

        <div class="duel">
          <div class="duel-top">
            <span class="duel-name">Full 32K→120K Suite Time</span>
            <span class="duel-stat"><strong style="color: var(--violet)">10m 49s</strong> <span style="color: var(--ink-3)">vs 12m 21s</span> <span class="badge b-violet">−92 s</span></span>
          </div>
          <div class="track-pair">
            <div class="t-row"><span class="t-lbl">QFlash</span><div class="rail"><div class="fill anim-bar" style="background: var(--violet); inline-size: 87.6%"></div></div></div>
            <div class="t-row"><span class="t-lbl">mlx-serve</span><div class="rail"><div class="fill anim-bar" style="background: var(--mlx); inline-size: 100%"></div></div></div>
          </div>
        </div>
      </div>
    </article>

    <!-- 5. 120K TOKEN BURST VISUALIZER -->
    <article class="panel">
      <div class="p-head">
        <h2 class="p-title">120K Decode: 2.51× Faster</h2>
        <span class="badge b-emerald">✓ flat O(1) QSA</span>
      </div>

      <div class="mtp-body">
        <div class="stream-lane">
          <div class="lane-head">
            <span style="font-weight: 600; color: var(--cyan)">QFlash @ 123K · 59.5 tok/s</span>
            <span class="num" style="color: var(--cyan)" id="mtp-qf-cnt">32 / 32 tok · 16.81 ms/tok</span>
          </div>
          <div class="tok-grid" id="grid-qf" aria-label="QFlash 120K context token burst grid"></div>
        </div>

        <div class="stream-lane">
          <div class="lane-head">
            <span style="font-weight: 600; color: var(--ink-2)">mlx-serve @ 117K · 23.7 tok/s</span>
            <span class="num" style="color: var(--ink-2)" id="mtp-mlx-cnt">13 / 32 tok · 42.12 ms/tok</span>
          </div>
          <div class="tok-grid" id="grid-mlx" aria-label="mlx-serve 120K context token emission grid"></div>
        </div>

        <div class="mtp-metrics">
          <div class="mm-box">
            <strong style="color: var(--cyan)">1.97×</strong>
            <span>@ 32K (56.5 vs 28.8)</span>
          </div>
          <div class="mm-box">
            <strong style="color: var(--violet)">1.96×</strong>
            <span>@ 64K (52.4 vs 26.8)</span>
          </div>
          <div class="mm-box">
            <strong style="color: var(--emerald)">2.51×</strong>
            <span>@ 120K (59.5 vs 23.7)</span>
          </div>
        </div>
      </div>
    </article>

    <!-- 6. 32K -> 64K -> 120K PREFILL & DECODE SCALING -->
    <article class="panel">
      <div class="p-head">
        <h2 class="p-title">Scaling 32K → 64K → 120K</h2>
        <span class="badge b-coral">QFlash stays flat</span>
      </div>

      <div class="scatter-wrap">
        <svg id="scatter-svg" viewBox="0 0 380 218" aria-label="Dual scaling curves comparing QFlash vs mlx-serve decode and prefill across 32K, 64K, and 120K context">
          <rect x="46" y="14" width="320" height="162" rx="8" fill="#090f17" stroke="#1d2b3c" stroke-width="1"/>
          <g stroke="#152130" stroke-width="1">
            <line x1="46" y1="54"  x2="366" y2="54"/>
            <line x1="46" y1="95"  x2="366" y2="95"/>
            <line x1="46" y1="136" x2="366" y2="136"/>
          </g>

          <!-- Legend cleanly positioned in bottom empty band (zero overlap!) -->
          <circle cx="64" cy="162" r="4.5" fill="#22d3ee"/>
          <text x="73" y="166" font-size="11" fill="#e2e8f0" font-weight="600">QFlash</text>
          <circle cx="132" cy="162" r="4.5" fill="#64748b"/>
          <text x="141" y="166" font-size="11" fill="#94a3b8">mlx-serve</text>

          <!-- Y axis: 0..70 tok/s -> y=176..14 (2.31 px per tok/s) -->
          <text x="14" y="96" text-anchor="middle" font-size="11" fill="#8ca2ba" transform="rotate(-90 14 96)">Decode (tok/s ↑)</text>
          <g font-family="IBM Plex Mono, monospace" font-size="11" fill="#7f95ad" text-anchor="end">
            <text x="40" y="20">70</text>
            <text x="40" y="64">50</text>
            <text x="40" y="110">30</text>
            <text x="40" y="156">10</text>
          </g>

          <g font-family="IBM Plex Mono, monospace" font-size="10.5" fill="#8ca2ba" text-anchor="middle">
            <text x="86"  y="194">32K</text>
            <text x="166" y="194">64K</text>
            <text x="246" y="194">120K</text>
            <text x="326" y="194">120K T2</text>
          </g>
          <text x="206" y="212" text-anchor="middle" font-size="10.5" fill="#7f95ad">Same model: mixed-4-8bit · 131K ctx · temp=0</text>

          <!-- mlx-serve decode: 28.8 (y=109), 26.8 (y=114), 23.6 (y=121), 23.7 (y=121) -->
          <path d="M 86 109 L 166 114 L 246 121 L 326 121" fill="none" stroke="#64748b" stroke-width="2" stroke-dasharray="4 4" opacity="0.88"/>
          <circle cx="86"  cy="109" r="5" fill="#64748b" stroke="#0c121a" stroke-width="1.5"/>
          <circle cx="166" cy="114" r="5" fill="#64748b" stroke="#0c121a" stroke-width="1.5"/>
          <circle cx="246" cy="121" r="5" fill="#64748b" stroke="#0c121a" stroke-width="1.5"/>
          <circle cx="326" cy="121" r="5" fill="#64748b" stroke="#0c121a" stroke-width="1.5"/>
          <g font-family="IBM Plex Mono, monospace" font-size="10.5" fill="#94a3b8" text-anchor="middle">
            <text x="86"  y="128">28.8</text>
            <text x="166" y="133">26.8</text>
            <text x="246" y="140">23.6</text>
            <text x="326" y="140">23.7</text>
          </g>

          <!-- QFlash decode: 56.5 (y=45), 52.4 (y=55), 57.8 (y=42), 59.5 (y=38) -->
          <path id="scatter-path" d="M 86 45 L 166 55 L 246 42 L 326 38" fill="none" stroke="#22d3ee" stroke-width="2.5"/>
          <circle id="pt-peak-ring" cx="326" cy="38" r="11" fill="rgba(52,211,153,0.22)"/>
          <circle cx="86"  cy="45" r="6" fill="#22d3ee" stroke="#0c121a" stroke-width="1.8"/>
          <circle cx="166" cy="55" r="6" fill="#a78bfa" stroke="#0c121a" stroke-width="1.8"/>
          <circle cx="246" cy="42" r="6" fill="#fb7185" stroke="#0c121a" stroke-width="1.8"/>
          <circle cx="326" cy="38" r="6.5" fill="#34d399" stroke="#0c121a" stroke-width="1.8"/>
          <g font-family="IBM Plex Mono, monospace" font-size="11" font-weight="700" text-anchor="middle">
            <text x="86"  y="36" fill="#22d3ee">56.5</text>
            <text x="166" y="46" fill="#a78bfa">52.4</text>
            <text x="246" y="33" fill="#fb7185">57.8</text>
            <text x="326" y="60" fill="#34d399">59.5</text>
          </g>
        </svg>

        <div class="stack-strip">
          <div class="st-chip">
            <span>Prefill @ 120K</span>
            <strong style="color: var(--coral)">192.8 vs 136.0</strong>
          </div>
          <div class="st-chip">
            <span>RAM @ 120K</span>
            <strong style="color: var(--emerald)">74.0 vs 79.0 GB</strong>
          </div>
        </div>
      </div>
    </article>

  </section>

</div>

<script>
(() => {
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let paused = prefersReduced;
  const btnPause = document.getElementById('btn-pause');
  const btnReplay = document.getElementById('btn-replay');

  function syncPause() { btnPause.textContent = paused ? 'Play' : 'Pause'; }
  syncPause();
  btnPause.addEventListener('click', () => { paused = !paused; syncPause(); });

  // 1. Concentric 1,000-Token Decode Race at 120K Context
  const RINGS = [
    { id: 'arc-mix', tId: 't-mix', r: 58, dur: 16.81 },
    { id: 'arc-4b',  tId: 't-4b',  r: 78, dur: 17.31 },
    { id: 'arc-mlx', tId: 't-mlx', r: 98, dur: 42.12 }
  ];
  const RACE_MAX = 42.12;
  const RACE_SPD = 5.0;
  const RACE_HOLD = 2.6;
  let raceSim = prefersReduced ? RACE_MAX : 11.5;

  RINGS.forEach(c => {
    const el = document.getElementById(c.id);
    const circ = 2 * Math.PI * c.r;
    el.dataset.circ = circ;
    el.setAttribute('stroke-dasharray', circ.toFixed(2));
  });

  function renderRace(simSec) {
    let leadToks = 0;
    RINGS.forEach((c, idx) => {
      const el = document.getElementById(c.id);
      const circ = parseFloat(el.dataset.circ);
      const t = Math.min(simSec, c.dur);
      const f = t / c.dur;
      el.setAttribute('stroke-dashoffset', (circ * (1 - f)).toFixed(2));
      document.getElementById(c.tId).textContent = t.toFixed(1) + ' s';
      if (idx === 0) leadToks = Math.round(f * 1000);
    });
    document.getElementById('race-center').textContent = leadToks.toLocaleString();
  }
  renderRace(raceSim);

  // 2. Live 120K MTP-3 (59.5 tok/s = 16.81 ms/tok) vs mlx-serve (23.7 tok/s = 42.12 ms/tok) Token Grid
  const N_CELLS = 32;
  const gridQf = document.getElementById('grid-qf');
  const gridMlx = document.getElementById('grid-mlx');
  const qfCells = [], mlxCells = [];
  for (let i = 0; i < N_CELLS; i++) {
    const a = document.createElement('div'); a.className = 'tok-cell'; gridQf.appendChild(a); qfCells.push(a);
    const b = document.createElement('div'); b.className = 'tok-cell'; gridMlx.appendChild(b); mlxCells.push(b);
  }
  const qfCntEl = document.getElementById('mtp-qf-cnt');
  const mlxCntEl = document.getElementById('mtp-mlx-cnt');

  const STREAM_CYCLE = 5.6;
  let streamT = prefersReduced ? 4.5 : 2.3;

  function renderStream(t) {
    const simMs = t * 300;
    const qPasses = Math.min(8, Math.floor(simMs / 67.2));
    const qToks = Math.min(N_CELLS, qPasses * 4);
    const mToks = Math.min(N_CELLS, Math.floor(simMs / 42.12));

    for (let i = 0; i < N_CELLS; i++) {
      qfCells[i].className = 'tok-cell' + (i < qToks ? ((i % 4 === 3) ? ' qf-bonus' : ' qf-draft') : '');
      mlxCells[i].className = 'tok-cell' + (i < mToks ? ' mlx-on' : '');
    }
    qfCntEl.textContent = `${qToks} / ${N_CELLS} tok · 16.81 ms/tok`;
    mlxCntEl.textContent = `${mToks} / ${N_CELLS} tok · 42.12 ms/tok`;
  }
  renderStream(streamT);

  // 3. Entrance animations
  const animBars = document.querySelectorAll('.anim-bar');
  const memInners = document.querySelectorAll('.mem-inner');
  const scatterPath = document.getElementById('scatter-path');
  const pathLen = scatterPath.getTotalLength();

  function triggerEntrance() {
    if (prefersReduced) return;
    animBars.forEach(b => { b.style.transition = 'none'; b.style.transform = 'scaleX(0)'; });
    memInners.forEach(c => {
      c.style.transition = 'none';
      c.style.transformBox = 'fill-box';
      c.style.transformOrigin = 'center';
      c.style.transform = 'scale(0.15)';
    });
    scatterPath.style.transition = 'none';
    scatterPath.style.strokeDasharray = `${pathLen}`;
    scatterPath.style.strokeDashoffset = `${pathLen}`;

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        animBars.forEach((b, i) => {
          b.style.transition = `transform 700ms cubic-bezier(0.16, 1, 0.3, 1) ${i * 45}ms`;
          b.style.transform = 'scaleX(1)';
        });
        memInners.forEach((c, i) => {
          c.style.transition = `transform 680ms cubic-bezier(0.16, 1, 0.3, 1) ${i * 65}ms`;
          c.style.transform = 'scale(1)';
        });
        scatterPath.style.transition = 'stroke-dashoffset 1100ms cubic-bezier(0.16, 1, 0.3, 1) 120ms';
        scatterPath.style.strokeDashoffset = '0';
      });
    });
  }
  triggerEntrance();

  const peakRing = document.getElementById('pt-peak-ring');
  let lastTs = null;
  let clock = 0;

  btnReplay.addEventListener('click', () => {
    raceSim = 0;
    streamT = 0;
    renderRace(0);
    renderStream(0);
    triggerEntrance();
    if (paused) { paused = false; syncPause(); }
  });

  function tick(now) {
    if (lastTs === null) lastTs = now;
    const dt = Math.max(0, Math.min(0.05, (now - lastTs) / 1000));
    lastTs = now;

    if (!paused) {
      clock += dt;
      raceSim += dt * RACE_SPD;
      if (raceSim > RACE_MAX + RACE_HOLD * RACE_SPD) raceSim = 0;
      renderRace(raceSim);

      streamT += dt;
      if (streamT > STREAM_CYCLE) streamT = 0;
      renderStream(streamT);

      const pulseR = 10 + 3.5 * (0.5 + 0.5 * Math.sin(clock * 3.0));
      peakRing.setAttribute('r', pulseR.toFixed(1));
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  // 4. Live /health telemetry pill
  async function checkLiveServer() {
    const pill = document.getElementById('live-pill');
    const txt = document.getElementById('live-pill-text');
    try {
      const healthUrl = (location.protocol === 'http:' || location.protocol === 'https:')
        ? `${location.origin}/health`
        : 'http://127.0.0.1:8080/health';
      const res = await fetch(healthUrl, { signal: AbortSignal.timeout(900) });
      if (!res.ok) return;
      const j = await res.json();
      if (j.status === 'ready') {
        pill.dataset.live = 'ready';
        const ctx = j.max_seq ? ` · ${Math.round(j.max_seq / 1024)}k live` : '';
        txt.textContent = `qflash live · ${j.mapped_gb.toFixed(1)} GB${ctx} · 128K tested`;
      }
    } catch {
      pill.dataset.live = 'offline';
      txt.textContent = '131,072 Context · Qwen3.8-Flash-Next';
    }
  }
  checkLiveServer();
  setInterval(checkLiveServer, 5000);
})();
</script>
</body>
</html>
"""

OUT_PATH.write_text(HTML.replace("__MAC_STUDIO_DATA_URI__", IMG_DATA_URI), encoding="utf-8")
print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")
