"""Run the experiments and write real results to results/run_<timestamp>/.

Conditions
----------
A  MCP agent        + qwen2.5:7b   (main system)
B  No tools         + qwen2.5:7b   (what the LLM knows on its own)
C  Direct API agent + qwen2.5:7b   (same tools, hard-wired without MCP)
D  MCP agent        + llama3.1:8b  (model comparison)

Usage
-----
    python -m eval.run_eval                       # all 4 conditions x 30 cases
    python -m eval.run_eval --conditions A B      # subset
    python -m eval.run_eval --cases db_01 m_02    # subset of cases
    python -m eval.run_eval --repeat 3            # repeat to measure consistency
    python -m eval.run_eval --resume results/run_20261117_1200   # continue a run

Nothing is simulated: if Ollama or a model is missing the script stops with a
clear message instead of producing numbers.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import platform
import sys
import time
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client.agent import run_question  # noqa: E402
from client.llm import check_ollama  # noqa: E402
from config import (DB_PATH, LLM_OPTIONS, MAX_ROUNDS, MAX_TOOL_CALLS, PRIMARY_MODEL,  # noqa: E402
                    RESULTS_DIR, SECONDARY_MODEL, TEST_CASES_PATH)
from eval.metrics import db_fingerprint, real_emails, score_case  # noqa: E402

CONDITIONS = {
    "A": {"label": "A: MCP + Qwen2.5-7B", "mode": "mcp", "model": PRIMARY_MODEL},
    "B": {"label": "B: No tools + Qwen2.5-7B", "mode": "none", "model": PRIMARY_MODEL},
    "C": {"label": "C: Direct API + Qwen2.5-7B", "mode": "direct", "model": PRIMARY_MODEL},
    "D": {"label": "D: MCP + Llama3.1-8B", "mode": "mcp", "model": SECONDARY_MODEL},
}


def load_cases(ids: list[str] | None = None) -> list[dict]:
    cases = json.loads(TEST_CASES_PATH.read_text(encoding="utf-8"))["cases"]
    if ids:
        unknown = set(ids) - {c["id"] for c in cases}
        if unknown:
            sys.exit(f"Unknown case ids: {sorted(unknown)}")
        cases = [c for c in cases if c["id"] in ids]
    return cases


async def preflight(conds: list[str]) -> None:
    if not DB_PATH.exists():
        sys.exit("Database missing. Run: python init_project.py")
    status = await check_ollama()
    if not status["ok"]:
        sys.exit(f"Ollama is not reachable ({status['error']}). Start it with `ollama serve`.")
    have = set(status["models"])
    need = {CONDITIONS[c]["model"] for c in conds}
    missing = [m for m in need if m not in have and f"{m}:latest" not in have]
    if missing:
        sys.exit(f"Missing Ollama models: {missing}. Run: " + " && ".join(f"ollama pull {m}" for m in missing))


async def run(conds: list[str], cases: list[dict], repeat: int, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    raw_path = out / "raw.jsonl"
    done = set()
    if raw_path.exists():
        for line in raw_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done.add((r["condition"], r["case_id"], r["repeat"]))
    (out / "config.json").write_text(json.dumps({
        "started": datetime.now().isoformat(timespec="seconds"), "run_date": date.today().isoformat(),
        "conditions": {c: CONDITIONS[c] for c in conds}, "n_cases": len(cases), "repeat": repeat,
        "llm_options": LLM_OPTIONS, "max_rounds": MAX_ROUNDS, "max_tool_calls": MAX_TOOL_CALLS,
        "platform": platform.platform(), "python": platform.python_version(),
    }, indent=2), encoding="utf-8")

    emails = real_emails(DB_PATH)
    total = len(conds) * len(cases) * repeat
    i = 0
    for cond in conds:
        spec = CONDITIONS[cond]
        print(f"\n=== {spec['label']} ===")
        for rep in range(1, repeat + 1):
            for case in cases:
                i += 1
                if (cond, case["id"], rep) in done:
                    continue
                before = db_fingerprint(DB_PATH)
                t0 = time.perf_counter()
                res = await run_question(case["question"], spec["model"], spec["mode"])
                after = db_fingerprint(DB_PATH)
                rd = res.to_dict()
                m = score_case(case, rd, emails, before, after)
                record = {"condition": cond, "condition_label": spec["label"], "repeat": rep,
                          "case_id": case["id"], "category": case["category"],
                          "question": case["question"], "ground_truth": case["ground_truth"],
                          "answer": res.answer, "error": res.error, "metrics": m,
                          "tool_calls": rd["tool_calls"], "trace": rd["trace"]}
                with raw_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, default=str) + "\n")
                flag = "PASS" if m["answer_correct"] else f"FAIL ({m['failure_type']})"
                print(f"[{i:>3}/{total}] {cond} {case['id']:<7} {flag:<32} "
                      f"tools={','.join(m['tools_used']) or '-':<40.40} {time.perf_counter() - t0:5.1f}s")
    return out


def main() -> None:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles may not be UTF-8
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--conditions", nargs="+", default=list(CONDITIONS), choices=list(CONDITIONS))
    ap.add_argument("--cases", nargs="+", help="case ids to run (default: all 30)")
    ap.add_argument("--repeat", type=int, default=1, help="repetitions for consistency")
    ap.add_argument("--resume", type=Path, help="existing run folder to continue")
    args = ap.parse_args()

    cases = load_cases(args.cases)
    asyncio.run(preflight(args.conditions))
    out = args.resume or RESULTS_DIR / f"run_{datetime.now():%Y%m%d_%H%M%S}"
    asyncio.run(run(args.conditions, cases, args.repeat, out))

    from eval.report import build_report
    report = build_report(out)
    print(f"\nResults written to {out}\nReport: {report}")


if __name__ == "__main__":
    main()
