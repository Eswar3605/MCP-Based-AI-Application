"""Terminal chat client - prints the live MCP trace for every question.

    python -m client.cli                     # qwen2.5:7b over MCP
    python -m client.cli --model llama3.1:8b
    python -m client.cli --mode direct       # direct-API baseline
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client.agent import run_question  # noqa: E402
from client.trace import TraceEvent  # noqa: E402
from config import PRIMARY_MODEL  # noqa: E402

ICON = {"ok": "+", "error": "x", "blocked": "!", "info": ">"}


def show(ev: TraceEvent) -> None:
    line = f"  [{ICON.get(ev.status, '-')}] {ev.t_ms:>8.0f} ms  {ev.title}"
    if ev.kind == "tool.call":
        line += f"  args={json.dumps(ev.data.get('arguments'))}"
    if ev.kind == "tool.result":
        line += "\n" + "\n".join("        " + s for s in str(ev.data.get("result", ""))[:400].splitlines())
    print(line, flush=True)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles may not be UTF-8
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=PRIMARY_MODEL)
    ap.add_argument("--mode", default="mcp", choices=["mcp", "direct", "none"])
    args = ap.parse_args()
    print(f"Campus Assistant ({args.model}, mode={args.mode}). Type 'exit' to quit.\n")
    while True:
        try:
            q = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"exit", "quit"}:
            break
        if not q:
            continue
        res = asyncio.run(run_question(q, args.model, args.mode, on_event=show))
        print(f"\nAssistant: {res.answer or res.error}\n"
              f"  ({len(res.tool_calls)} tool calls, {res.rounds} rounds, {res.latency_ms / 1000:.1f}s)\n")


if __name__ == "__main__":
    main()
