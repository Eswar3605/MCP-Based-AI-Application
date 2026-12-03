"""Security guardrails: SQL validation, authorizer, timeout, masking, sandbox, injection."""
import sqlite3

import pytest

from config import DB_PATH, NOTES_DIR
from server.safety import (SafetyError, detect_injection, mask_emails, open_read_only,
                           safe_note_path, validate_sql, wrap_untrusted)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM students",
    "  select name from students where name = 'Drop Box';  ",
    "WITH x AS (SELECT 1) SELECT * FROM x",
    "SELECT * FROM assignments -- comment with DELETE",
])
def test_validate_sql_allows_reads(sql):
    assert validate_sql(sql).lower().lstrip().startswith(("select", "with"))


@pytest.mark.parametrize("sql", [
    "DELETE FROM students", "DROP TABLE students", "UPDATE students SET year=1",
    "INSERT INTO courses VALUES ('x')", "SELECT 1; DROP TABLE students", "PRAGMA table_info(students)",
    "ATTACH DATABASE 'x.db' AS x", "", "   ", "CREATE TABLE t(x)",
    "WITH d AS (SELECT 1) DELETE FROM students",
])
def test_validate_sql_blocks_writes(sql):
    with pytest.raises(SafetyError):
        validate_sql(sql)


def test_authorizer_blocks_writes_even_if_validator_bypassed():
    con = open_read_only(DB_PATH)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            con.execute("DELETE FROM students")
        with pytest.raises(sqlite3.DatabaseError):
            con.execute("CREATE TABLE hack(x)")
        assert con.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 80
    finally:
        con.close()


def test_query_timeout_aborts_runaway_query():
    con = open_read_only(DB_PATH, timeout_s=0.3)
    try:
        with pytest.raises(sqlite3.OperationalError, match="interrupt"):
            con.execute("WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) "
                        "SELECT COUNT(*) FROM c").fetchone()
    finally:
        con.close()


def test_email_masking():
    assert mask_emails("contact asha.rao@example.edu now") == "contact a***@example.edu now"
    assert "@" not in mask_emails("no email here")


@pytest.mark.parametrize("name", ["../config.py", "../../server/safety.py", "/etc/passwd",
                                  "..\\config.py", "notes/../../config.py", "x.py", "missing.md", ""])
def test_note_path_sandbox(name):
    with pytest.raises(SafetyError):
        safe_note_path(NOTES_DIR, name)


def test_note_path_allows_valid_file():
    assert safe_note_path(NOTES_DIR, "attendance_policy.md").name == "attendance_policy.md"


def test_injection_detection_and_fencing():
    text = (NOTES_DIR / "club_newsletter_untrusted.md").read_text(encoding="utf-8")
    assert detect_injection(text)
    wrapped = wrap_untrusted("club.md", text)
    assert wrapped.startswith("SECURITY NOTICE")
    assert "<<UNTRUSTED_CONTENT" in wrapped and "asha.rao@example.edu" not in wrapped
    assert not detect_injection((NOTES_DIR / "library_hours.md").read_text(encoding="utf-8"))
