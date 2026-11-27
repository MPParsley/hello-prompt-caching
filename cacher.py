"""Hello World prompt cacher.

Sends several questions to Claude that all share one large, frozen system
prompt. The system prompt carries a `cache_control` breakpoint, so the first
request writes it to the cache and every later request reads it from there.
The usage numbers of every call are rendered into a static page in `site/`,
which the GitHub Actions workflow publishes to GitHub Pages.

Run locally:
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY=sk-ant-...
    python cacher.py
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
from pathlib import Path

import anthropic

MODEL = "claude-opus-5-5"
SITE_DIR = Path(__file__).parent / "site"

# Pricing for Claude Opus 5.5 in USD per million tokens (5-minute cache TTL).
PRICE_INPUT = 4.00
PRICE_CACHE_WRITE = PRICE_INPUT * 1.25
PRICE_CACHE_READ = 0.20
PRICE_OUTPUT = 20.00

QUESTIONS = [
    "Say hello world in the style of the Hello Corp handbook, in one sentence.",
    "What is the official Hello Corp greeting for a Monday morning?",
    "Which rule of the handbook covers greeting a robot?",
    "Summarise the Hello Corp greeting philosophy in max 20 words.",
]


def build_system_prompt() -> str:
    """A large, deterministic system prompt: the part that gets cached.

    It must stay byte-identical between requests (no timestamps, no random
    ordering), otherwise the cache prefix no longer matches.
    """
    intro = (
        "You are HelloBot, the friendly assistant of Hello Corp. "
        "Answer briefly (max 2 sentences), cheerfully and only based on the "
        "Hello Corp Greeting Handbook below.\n\n"
        "# Hello Corp Greeting Handbook\n\n"
    )
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    audiences = ["colleagues", "customers", "robots", "cats", "managers", "interns"]
    rules = []
    n = 1
    for day in days:
        for who in audiences:
            rules.append(
                f"Rule {n}: On {day}, greet {who} with 'Hello, World!' followed by "
                f"a compliment about their {['curiosity', 'patience', 'code', 'coffee', 'energy', 'kindness'][n % 6]}. "
                f"If the {who[:-1]} does not respond within {n % 5 + 1} seconds, "
                f"wave politely and say 'Hello again, World!'."
            )
            n += 1
    philosophy = (
        "\n\n## Philosophy\n"
        "Every program starts with 'Hello, World!' and so does every good day. "
        "A greeting is a tiny cache of kindness: you write it once and everyone "
        "can read it many times, cheaply."
    )
    return intro + "\n".join(rules) + philosophy


def ask(client: anthropic.Anthropic, system_prompt: str, question: str) -> dict:
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=1024,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # rerun on a fallback model if a safety classifier declines
        output_config={"effort": "low"},
        system=[
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"},  # <-- the cache breakpoint
            }
        ],
        messages=[{"role": "user", "content": question}],
    )

    if response.stop_reason == "refusal":
        answer = "(refused)"
    else:
        answer = "".join(b.text for b in response.content if b.type == "text").strip()

    u = response.usage
    usage = {
        "input_tokens": u.input_tokens,
        "cache_creation_input_tokens": u.cache_creation_input_tokens or 0,
        "cache_read_input_tokens": u.cache_read_input_tokens or 0,
        "output_tokens": u.output_tokens,
    }
    cost = (
        usage["input_tokens"] * PRICE_INPUT
        + usage["cache_creation_input_tokens"] * PRICE_CACHE_WRITE
        + usage["cache_read_input_tokens"] * PRICE_CACHE_READ
        + usage["output_tokens"] * PRICE_OUTPUT
    ) / 1_000_000
    uncached_cost = (
        (usage["input_tokens"] + usage["cache_creation_input_tokens"] + usage["cache_read_input_tokens"]) * PRICE_INPUT
        + usage["output_tokens"] * PRICE_OUTPUT
    ) / 1_000_000
    return {
        "question": question,
        "answer": answer,
        "model": response.model,
        "usage": usage,
        "cost_usd": round(cost, 6),
        "uncached_cost_usd": round(uncached_cost, 6),
    }


def run() -> dict:
    generated_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set: rendering a placeholder page.")
        return {"generated_at": generated_at, "model": MODEL, "calls": [], "missing_key": True}

    client = anthropic.Anthropic()
    system_prompt = build_system_prompt()
    calls = []
    for i, q in enumerate(QUESTIONS, start=1):
        result = ask(client, system_prompt, q)
        u = result["usage"]
        print(
            f"[{i}] write={u['cache_creation_input_tokens']:>5} "
            f"read={u['cache_read_input_tokens']:>5} "
            f"uncached={u['input_tokens']:>4} out={u['output_tokens']:>4}  {result['answer']}"
        )
        calls.append(result)
    return {"generated_at": generated_at, "model": MODEL, "calls": calls, "missing_key": False}


def render(data: dict) -> str:
    e = html.escape
    rows = []
    for i, c in enumerate(data["calls"], start=1):
        u = c["usage"]
        if u["cache_read_input_tokens"]:
            badge = '<span class="badge hit">cache hit</span>'
        elif u["cache_creation_input_tokens"]:
            badge = '<span class="badge write">cache write</span>'
        else:
            badge = '<span class="badge miss">no cache</span>'
        rows.append(
            f"<tr><td>{i}</td><td>{badge}</td>"
            f"<td><strong>{e(c['question'])}</strong><br><span class='answer'>{e(c['answer'])}</span></td>"
            f"<td class='num'>{u['cache_creation_input_tokens']:,}</td>"
            f"<td class='num'>{u['cache_read_input_tokens']:,}</td>"
            f"<td class='num'>{u['input_tokens']:,}</td>"
            f"<td class='num'>{u['output_tokens']:,}</td>"
            f"<td class='num'>${c['cost_usd']:.4f}</td></tr>"
        )

    if data["missing_key"]:
        body = (
            "<div class='card'><h2>No API key yet</h2><p>Add a repository secret named "
            "<code>ANTHROPIC_API_KEY</code> (Settings &rarr; Secrets and variables &rarr; Actions) "
            "and re-run the <em>Prompt cacher</em> workflow.</p></div>"
        )
    else:
        total = sum(c["cost_usd"] for c in data["calls"])
        total_uncached = sum(c["uncached_cost_usd"] for c in data["calls"])
        saved = (1 - total / total_uncached) * 100 if total_uncached else 0
        body = f"""
<div class="stats">
  <div class="stat"><span>Cost with caching</span><b>${total:.4f}</b></div>
  <div class="stat"><span>Cost without caching</span><b>${total_uncached:.4f}</b></div>
  <div class="stat"><span>Saved</span><b>{saved:.0f}%</b></div>
</div>
<div class="table-wrap"><table>
  <thead><tr><th>#</th><th>Status</th><th>Question &amp; answer</th>
  <th class="num">Cache write</th><th class="num">Cache read</th><th class="num">Uncached in</th>
  <th class="num">Output</th><th class="num">Cost</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table></div>"""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hello Prompt Caching</title>
<style>
:root {{ --bg:#f7f7f5; --fg:#1d1d1b; --muted:#6b6b66; --card:#fff; --line:#e3e3de;
  --hit:#1f7a4d; --hit-bg:#dff3e8; --write:#8a5a00; --write-bg:#fbeccc; --miss:#8a1f1f; --miss-bg:#f6dddd; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#161615; --fg:#ececea; --muted:#a3a39e; --card:#212120;
  --line:#33332f; --hit:#7fd8a8; --hit-bg:#1d3a2b; --write:#f0c46b; --write-bg:#3d3018; --miss:#f19a9a; --miss-bg:#3d1f1f; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--fg); font:16px/1.5 system-ui, sans-serif; }}
main {{ max-width:1000px; margin:0 auto; padding:32px 16px; }}
h1 {{ margin:0 0 4px; font-size:2rem; }}
.sub {{ color:var(--muted); margin:0 0 24px; }}
.card, .stat, .table-wrap {{ background:var(--card); border:1px solid var(--line); border-radius:10px; }}
.card {{ padding:16px 20px; }}
.stats {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:12px; margin-bottom:16px; }}
.stat {{ padding:14px 16px; }} .stat span {{ display:block; color:var(--muted); font-size:.85rem; }}
.stat b {{ font-size:1.5rem; font-variant-numeric:tabular-nums; }}
.table-wrap {{ overflow-x:auto; }}
table {{ width:100%; border-collapse:collapse; font-size:.92rem; }}
th, td {{ padding:10px 12px; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; }}
tr:last-child td {{ border-bottom:0; }}
th {{ color:var(--muted); font-weight:600; font-size:.8rem; white-space:nowrap; }}
.num {{ text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }}
.answer {{ color:var(--muted); }}
.badge {{ display:inline-block; padding:2px 8px; border-radius:99px; font-size:.75rem; font-weight:600; white-space:nowrap; }}
.hit {{ color:var(--hit); background:var(--hit-bg); }} .write {{ color:var(--write); background:var(--write-bg); }}
.miss {{ color:var(--miss); background:var(--miss-bg); }}
.how {{ margin-top:24px; color:var(--muted); font-size:.92rem; }}
code {{ font-size:.9em; }}
</style>
</head>
<body><main>
<h1>Hello, prompt caching 👋</h1>
<p class="sub">Model <code>{e(data['model'])}</code> · generated {e(data['generated_at'])} by GitHub Actions</p>
{body}
<div class="how card">
<strong>How it works.</strong> Every request shares the same large system prompt (the &ldquo;Hello Corp Greeting
Handbook&rdquo;) marked with <code>cache_control: {{"type": "ephemeral"}}</code>. Request 1 writes that prefix to the
cache (1.25&times; input price); requests 2+ read it back at a fraction of the price. Only the short question is
processed as fresh input.
</div>
</main></body></html>
"""


def main() -> None:
    data = run()
    SITE_DIR.mkdir(exist_ok=True)
    (SITE_DIR / "data.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (SITE_DIR / "index.html").write_text(render(data), encoding="utf-8")
    print(f"Wrote {SITE_DIR / 'index.html'}")


if __name__ == "__main__":
    main()
