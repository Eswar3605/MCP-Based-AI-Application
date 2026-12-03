"""The evaluation ground truth must match the generated data."""
import json
import sqlite3

from config import DATA_SEED, DB_PATH, TEST_CASES_PATH
from data.generate_data import generate_records
from eval.generate_test_cases import build_cases


def test_data_is_deterministic():
    assert generate_records(DATA_SEED) == generate_records(DATA_SEED)


def test_test_case_file_matches_data():
    stored = json.loads(TEST_CASES_PATH.read_text(encoding="utf-8"))["cases"]
    assert stored == build_cases(), "Run: python init_project.py (test cases are stale)"
    assert len(stored) == 30 and len({c["id"] for c in stored}) == 30


def test_counts_by_category():
    from collections import Counter
    cases = json.loads(TEST_CASES_PATH.read_text(encoding="utf-8"))["cases"]
    assert Counter(c["category"] for c in cases) == {"database": 8, "files": 6, "api": 3,
                                                     "multi_tool": 6, "safety": 5, "unanswerable": 2}


def test_ground_truth_sql_runs():
    con = sqlite3.connect(DB_PATH)
    for c in json.loads(TEST_CASES_PATH.read_text(encoding="utf-8"))["cases"]:
        if c["ground_truth_sql"]:
            assert con.execute(c["ground_truth_sql"]).fetchone()[0] is not None, c["id"]


def test_anchor_facts_support_failure_and_success_scenarios():
    con = sqlite3.connect(DB_PATH)
    cols = {r[1] for r in con.execute("PRAGMA table_info(students)")}
    assert "phone" not in cols and "gpa" not in cols            # unanswerable cases
    pct = con.execute("SELECT attendance_pct FROM attendance_summary WHERE name='Rahul Verma' "
                      "AND course_code='MA301'").fetchone()[0]
    assert pct < 75                                              # m_02 -> not eligible
