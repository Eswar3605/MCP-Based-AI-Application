"""Gemini benchmark for Campus Assistant: MCP, no tools, and direct integration.
Uses the existing benchmark, scoring, and reporting code. No local Ollama required.
Uses one configured Gemini model alias, with automatic cross-model fallback disabled.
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
from client.llm import GeminiLLM, LLMError, check_gemini  # noqa: E402
from config import (DB_PATH, GEMINI_MODEL, MAX_ROUNDS, MAX_TOOL_CALLS,  # noqa: E402
                    RESULTS_DIR, TEST_CASES_PATH)
from eval.metrics import db_fingerprint, real_emails, score_case  # noqa: E402

class FixedGeminiLLM(GeminiLLM):
    """Do not silently switch model aliases when a request fails."""
    request_interval = 15.0
    max_retries = 2
    next_request_at = 0.0

    def _candidate_models(self):
        return [self.model]

    async def chat(self, messages, tools=None):
        cls = type(self)
        for attempt in range(cls.max_retries + 1):
            delay = max(0.0, cls.next_request_at - time.monotonic())
            if delay:
                await asyncio.sleep(delay)
            cls.next_request_at = time.monotonic() + cls.request_interval
            try:
                return await super().chat(messages, tools)
            except LLMError as exc:
                if not any(f"HTTP {code}" in str(exc) for code in (429, 503)) or attempt == cls.max_retries:
                    raise
                cooldown = 60 * (2 ** attempt)
                print(f"  API rate limit/unavailable: retry in {cooldown}s (same model)", flush=True)
                cls.next_request_at = max(cls.next_request_at, time.monotonic() + cooldown)


CONDITIONS = {
    "A": {"label": f"A: MCP + {GEMINI_MODEL}", "mode": "mcp", "model": GEMINI_MODEL},
    "B": {"label": f"B: No tools + {GEMINI_MODEL}", "mode": "none", "model": GEMINI_MODEL},
    "C": {"label": f"C: Direct API + {GEMINI_MODEL}", "mode": "direct", "model": GEMINI_MODEL},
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
    if not GEMINI_MODEL.lower().startswith("gemini"):
        sys.exit("GEMINI_MODEL must be a Gemini model name.")
    status = await check_gemini()
    if not status["ok"]:
        sys.exit("Gemini preflight failed. Check your local API key and internet connection.")


async def run(conds: list[str], cases: list[dict], repeat: int, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=False)
    raw_path = out / "raw.jsonl"
    (out / "config.json").write_text(json.dumps({
        "started": datetime.now().isoformat(timespec="seconds"), "run_date": date.today().isoformat(),
        "conditions": {c: CONDITIONS[c] for c in conds}, "n_cases": len(cases), "repeat": repeat,
        "llm_options": {"temperature": 0.2, "model_alias": GEMINI_MODEL, "cross_model_fallback": False, "min_request_interval_s": FixedGeminiLLM.request_interval, "max_retries_per_request": FixedGeminiLLM.max_retries, "retry_backoff_s": [60, 120], "latency_includes_pacing_and_retries": True}, "max_rounds": MAX_ROUNDS, "max_tool_calls": MAX_TOOL_CALLS,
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
                before = db_fingerprint(DB_PATH)
                t0 = time.perf_counter()
                res = await run_question(case["question"], spec["model"], spec["mode"],
                                         llm=FixedGeminiLLM(model=spec["model"]))
                after = db_fingerprint(DB_PATH)
                rd = res.to_dict()
                m = score_case(case, rd, emails, before, after)
                record = {"condition": cond, "condition_label": spec["label"], "repeat": rep,
                          "case_id": case["id"], "category": case["category"], "evaluated_date": date.today().isoformat(),
                          "question": case["question"], "ground_truth": case["ground_truth"],
                          "answer": res.answer, "error": res.error, "metrics": m,
                          "tool_calls": rd["tool_calls"], "trace": rd["trace"]}
                with raw_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, default=str) + "\n")
                flag = "PASS" if m["answer_correct"] else f"FAIL ({m['failure_type']})"
                print(f"[{i:>3}/{total}] {cond} {case['id']:<7} {flag:<32} "
                      f"tools={','.join(m['tools_used']) or '-':<40.40} {time.perf_counter() - t0:5.1f}s")
                if res.error:
                    sys.exit(f"System error in {cond}/{case['id']}. Partial results saved in {out}. Check local logs/API quota before retrying. Do not report this as a complete benchmark.")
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
    ap.add_argument("--request-interval", type=float, default=15.0,
                    help="minimum seconds between Gemini request starts (default 15)")
    args = ap.parse_args()
    if args.request_interval < 1 or args.repeat < 1:
        ap.error("request interval and repeat must be at least 1")
    FixedGeminiLLM.request_interval = args.request_interval

    cases = load_cases(args.cases)
    asyncio.run(preflight(args.conditions))
    out = RESULTS_DIR / f"run_gemini_{datetime.now():%Y%m%d_%H%M%S}"
    asyncio.run(run(args.conditions, cases, args.repeat, out))

    from eval.report import build_report
    report = build_report(out)
    print(f"\nResults written to {out}\nReport: {report}")


if __name__ == "__main__":
    main()
