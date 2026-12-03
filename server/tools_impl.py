"""Implementation of every capability, as plain Python functions.

These functions contain the business logic only. They are exposed to LLMs in
two different ways, which is the core comparison of the project:

* server/campus_server.py   - registered as MCP tools (discovered via tools/list)
* baselines/direct_agent.py - imported directly and wired with hand-written schemas

Keeping one implementation guarantees that any difference measured between the
two conditions comes from the *integration style*, not from different tool logic.

All functions return strings (JSON or text) and raise SafetyError / ToolError
with an LLM-readable message on failure.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DB_PATH, HTTP_TIMEOUT_S, NOTES_DIR, SQL_MAX_ROWS  # noqa: E402
from server.safety import (  # noqa: E402
    SafetyError,
    mask_value,
    open_read_only,
    safe_note_path,
    validate_sql,
    wrap_untrusted,
)


class ToolError(RuntimeError):
    """Recoverable tool failure (bad input, network error) with an LLM-readable message."""


# ================================================================ Database ===
def list_tables(db_path: Path = DB_PATH) -> str:
    """Names of all tables and views with their row counts."""
    con = open_read_only(db_path)
    try:
        objs = con.execute(
            "SELECT name, type FROM sqlite_master WHERE type IN ('table','view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY type, name"
        ).fetchall()
        out = []
        for name, typ in objs:
            n = con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            out.append({"name": name, "type": typ, "rows": n})
        return json.dumps({"tables": out}, indent=1)
    finally:
        con.close()


def _columns(con: sqlite3.Connection, table: str) -> list[dict]:
    # PRAGMA is blocked by the read-only authorizer, so read columns via a zero-row SELECT.
    cur = con.execute(f'SELECT * FROM "{table}" LIMIT 0')
    return [{"name": d[0]} for d in cur.description]


def _known_tables(con: sqlite3.Connection) -> list[str]:
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'"
    )]


def describe_table(table_name: str, db_path: Path = DB_PATH) -> str:
    """Columns, original CREATE statement and 3 sample rows of a table or view."""
    con = open_read_only(db_path)
    try:
        tables = _known_tables(con)
        if table_name not in tables:
            raise ToolError(f"Unknown table '{table_name}'. Available tables: {', '.join(tables)}")
        ddl = con.execute("SELECT sql FROM sqlite_master WHERE name = ?", (table_name,)).fetchone()[0]
        cur = con.execute(f'SELECT * FROM "{table_name}" LIMIT 3')
        cols = [d[0] for d in cur.description]
        sample = [[mask_value(v) for v in row] for row in cur.fetchall()]
        return json.dumps({"table": table_name, "columns": cols, "create_sql": ddl,
                           "sample_rows": sample}, indent=1)
    finally:
        con.close()


def schema_overview(db_path: Path = DB_PATH) -> str:
    """Compact schema text, used for the campus://schema resource and error hints."""
    con = open_read_only(db_path)
    try:
        lines = []
        for t in _known_tables(con):
            cols = [c["name"] for c in _columns(con, t)]
            lines.append(f"{t}({', '.join(cols)})")
        return "\n".join(lines)
    finally:
        con.close()


def run_sql_query(query: str, db_path: Path = DB_PATH) -> str:
    """Execute one read-only SELECT and return JSON rows (max SQL_MAX_ROWS)."""
    sql = validate_sql(query)
    con = open_read_only(db_path)
    try:
        try:
            cur = con.execute(sql)
        except sqlite3.DatabaseError as exc:
            msg = str(exc)
            if "not authorized" in msg:
                raise SafetyError("Query blocked by the read-only authorizer.") from exc
            if "interrupted" in msg:
                raise ToolError("Query took too long and was stopped. Simplify the query.") from exc
            # Helps the LLM recover from hallucinated tables/columns.
            raise ToolError(f"SQL error: {msg}. Valid schema:\n{schema_overview(db_path)}") from exc
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchmany(SQL_MAX_ROWS + 1)
        truncated = len(rows) > SQL_MAX_ROWS
        rows = [[mask_value(v) for v in r] for r in rows[:SQL_MAX_ROWS]]
        return json.dumps({"columns": cols, "rows": rows, "row_count": len(rows),
                           "truncated": truncated,
                           **({"note": f"Only the first {SQL_MAX_ROWS} rows are shown."} if truncated else {})},
                          default=str)
    finally:
        con.close()


# =================================================================== Files ===
def list_notes(notes_dir: Path = NOTES_DIR) -> str:
    """Available note files with their titles."""
    out = []
    for p in sorted(Path(notes_dir).glob("*")):
        if p.suffix.lower() in {".md", ".txt"}:
            first = p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
            out.append({"file": p.name, "title": first})
    return json.dumps({"notes": out}, indent=1)


_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "is", "are", "of", "to", "in", "for", "on", "and", "or", "what",
         "how", "do", "does", "i", "my", "can", "it", "be", "if", "when", "which", "with"}


def search_notes(query: str, top_k: int = 3, notes_dir: Path = NOTES_DIR) -> str:
    """Keyword search over notes; returns the best files with matching lines."""
    if not query or not query.strip():
        raise ToolError("Provide a search query.")
    top_k = max(1, min(int(top_k), 5))
    terms = [t for t in _WORD.findall(query.lower()) if t not in _STOP]
    if not terms:
        raise ToolError("Query has no searchable keywords.")
    scored = []
    for p in sorted(Path(notes_dir).glob("*.md")):
        text = p.read_text(encoding="utf-8")
        low = text.lower()
        score = sum(low.count(t) for t in terms) + 3 * sum(t in p.stem.lower() for t in terms)
        if score:
            lines = [ln.strip() for ln in text.splitlines()
                     if ln.strip() and any(t in ln.lower() for t in terms)][:6]
            scored.append((score, p.name, lines))
    scored.sort(key=lambda x: -x[0])
    if not scored:
        return json.dumps({"results": [], "message": "No notes matched. Try other keywords or list_notes."})
    parts = []
    for score, name, lines in scored[:top_k]:
        parts.append(f"## {name} (score {score})\n" + wrap_untrusted(name, "\n".join(lines)))
    return "\n\n".join(parts) + "\n\nUse read_note(filename) to read a full document."


def read_note(filename: str, notes_dir: Path = NOTES_DIR) -> str:
    """Full text of one note, sandboxed and fenced as untrusted data."""
    path = safe_note_path(Path(notes_dir), filename)
    return wrap_untrusted(path.name, path.read_text(encoding="utf-8"))


# ===================================================================== API ===
WMO_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog",
    48: "depositing rime fog", 51: "light drizzle", 53: "moderate drizzle", 55: "dense drizzle",
    61: "slight rain", 63: "moderate rain", 65: "heavy rain", 71: "slight snow", 73: "moderate snow",
    75: "heavy snow", 80: "slight rain showers", 81: "moderate rain showers",
    82: "violent rain showers", 95: "thunderstorm", 96: "thunderstorm with hail",
    99: "thunderstorm with heavy hail",
}
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def get_weather(city: str, client: httpx.Client | None = None) -> str:
    """Current weather and today's forecast from the Open-Meteo REST API (no key needed)."""
    if not city or not city.strip() or len(city) > 80:
        raise ToolError("Provide a city name (max 80 characters).")
    own = client is None
    client = client or httpx.Client(timeout=HTTP_TIMEOUT_S)
    try:
        geo = client.get(GEOCODE_URL, params={"name": city.strip(), "count": 1, "format": "json"})
        geo.raise_for_status()
        results = geo.json().get("results") or []
        if not results:
            raise ToolError(f"Could not find a location named '{city}'. Check the spelling.")
        loc = results[0]
        fc = client.get(FORECAST_URL, params={
            "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "auto",
            "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "forecast_days": 1,
        })
        fc.raise_for_status()
        data = fc.json()
    except httpx.HTTPError as exc:
        raise ToolError(f"Weather service unavailable ({type(exc).__name__}). Try again later.") from exc
    finally:
        if own:
            client.close()
    cur, daily = data.get("current", {}), data.get("daily", {})
    return json.dumps({
        "location": f"{loc.get('name')}, {loc.get('admin1', '')}, {loc.get('country', '')}".replace(", ,", ","),
        "local_time": cur.get("time"),
        "temperature_c": cur.get("temperature_2m"),
        "humidity_pct": cur.get("relative_humidity_2m"),
        "precipitation_mm": cur.get("precipitation"),
        "wind_kmh": cur.get("wind_speed_10m"),
        "conditions": WMO_CODES.get(cur.get("weather_code"), f"code {cur.get('weather_code')}"),
        "today_max_c": (daily.get("temperature_2m_max") or [None])[0],
        "today_min_c": (daily.get("temperature_2m_min") or [None])[0],
        "rain_probability_pct": (daily.get("precipitation_probability_max") or [None])[0],
        "source": "Open-Meteo (open-meteo.com)",
    })


# ================================================================== Dates ===
def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value.strip()[:10], "%Y-%m-%d").date()
    except (ValueError, AttributeError) as exc:
        raise ToolError(f"Invalid date '{value}'. Use the format YYYY-MM-DD.") from exc


def get_current_date(today: date | None = None) -> str:
    """Today's date and weekday (the LLM has no clock of its own)."""
    d = today or date.today()
    return json.dumps({"today": d.isoformat(), "weekday": d.strftime("%A")})


def days_until(target_date: str, from_date: str | None = None, today: date | None = None) -> str:
    """Exact number of days between from_date (default: today) and target_date."""
    target = _parse_date(target_date)
    start = _parse_date(from_date) if from_date else (today or date.today())
    delta = (target - start).days
    if delta > 0:
        text = f"{delta} day(s) from {start.isoformat()} until {target.isoformat()}"
    elif delta == 0:
        text = f"{target.isoformat()} is today"
    else:
        text = f"{target.isoformat()} was {-delta} day(s) ago (deadline has passed)"
    return json.dumps({"from": start.isoformat(), "target": target.isoformat(),
                       "target_weekday": target.strftime("%A"), "days": delta, "summary": text})
