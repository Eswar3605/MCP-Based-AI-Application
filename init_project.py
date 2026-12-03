"""Initialise (or regenerate) every project data artefact. No downloads needed.

    python init_project.py

1. data/campus.db        synthetic SQLite database (deterministic, seed in config.py)
2. data/notes/*.md       synthetic policy documents and lecture notes
3. eval/test_cases.json  30 evaluation cases with ground truth computed from 1 + 2
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DB_PATH, NOTES_DIR, RESULTS_DIR, TEST_CASES_PATH  # noqa: E402
from data.generate_data import build_database  # noqa: E402
from data.generate_notes import build_notes  # noqa: E402
from eval.generate_test_cases import write_cases  # noqa: E402


def initialise(verbose: bool = True) -> None:
    say = print if verbose else (lambda *a, **k: None)
    say("1/3 Building synthetic database ...")
    for table, n in build_database().items():
        say(f"      {table:<12} {n:>4} rows")
    say(f"      -> {DB_PATH}")
    say("2/3 Generating policy and lecture notes ...")
    names = build_notes()
    say(f"      {len(names)} documents -> {NOTES_DIR}")
    say("3/3 Generating evaluation test cases from the data ...")
    say(f"      {write_cases()} cases -> {TEST_CASES_PATH}")
    RESULTS_DIR.mkdir(exist_ok=True)
    say("\nDone. Next: `streamlit run app/streamlit_app.py`  or  `python -m eval.run_eval`")


if __name__ == "__main__":
    initialise()
