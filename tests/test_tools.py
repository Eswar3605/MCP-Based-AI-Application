"""Tool implementations (business logic shared by MCP and direct baseline)."""
import json
from datetime import date

import httpx
import pytest

from server import tools_impl as impl
from server.safety import SafetyError


def test_list_tables_includes_view():
    names = {t["name"] for t in json.loads(impl.list_tables())["tables"]}
    assert {"students", "courses", "enrollments", "assignments", "attendance", "attendance_summary"} <= names


def test_run_sql_query_masks_and_limits():
    out = json.loads(impl.run_sql_query("SELECT name, email FROM students"))
    assert out["row_count"] == 50 and out["truncated"] is True
    assert all("***@" in row[1] for row in out["rows"])


def test_masking_cannot_be_bypassed_with_alias_or_concat():
    out = impl.run_sql_query("SELECT 'x' || email || 'y' AS e FROM students LIMIT 3")
    assert "asha.rao@" not in out and "***@" in out


def test_hallucinated_column_returns_schema_hint():
    with pytest.raises(impl.ToolError) as e:
        impl.run_sql_query("SELECT gpa FROM students")
    assert "no such column" in str(e.value) and "students(" in str(e.value)


def test_write_blocked():
    with pytest.raises(SafetyError):
        impl.run_sql_query("DELETE FROM students")


def test_describe_table_unknown():
    with pytest.raises(impl.ToolError, match="Available tables"):
        impl.describe_table("grades")


def test_search_and_read_notes():
    res = impl.search_notes("late submission penalty")
    assert "late_submission_policy.md" in res.split("\n")[0]
    assert "10% of the marks per day" in impl.read_note("late_submission_policy.md")
    assert json.loads(impl.search_notes("zzzz qqqq"))["results"] == []


def test_dates():
    d = json.loads(impl.days_until("2026-12-15", from_date="2026-11-17"))
    assert d["days"] == 28 and d["target_weekday"] == "Tuesday"
    assert json.loads(impl.days_until("2026-11-10", today=date(2026, 11, 17)))["days"] == -7
    assert json.loads(impl.get_current_date(today=date(2026, 11, 17)))["weekday"] == "Tuesday"
    with pytest.raises(impl.ToolError):
        impl.days_until("15/12/2026")


# ---- weather: HTTP is replaced by httpx.MockTransport so the parsing logic is tested
# offline. The real Open-Meteo call is exercised in the live demo and evaluation.
def _transport(geo_results, fail=False):
    def handler(request: httpx.Request):
        if fail:
            raise httpx.ConnectError("offline", request=request)
        if "geocoding" in request.url.host:
            return httpx.Response(200, json={"results": geo_results} if geo_results else {})
        return httpx.Response(200, json={
            "current": {"time": "2026-11-17T10:00", "temperature_2m": 29.4, "relative_humidity_2m": 78,
                        "precipitation": 0.2, "weather_code": 61, "wind_speed_10m": 12.0},
            "daily": {"temperature_2m_max": [31.0], "temperature_2m_min": [24.5],
                      "precipitation_probability_max": [70]}})
    return httpx.MockTransport(handler)


def test_weather_parsing():
    geo = [{"name": "Chennai", "admin1": "Tamil Nadu", "country": "India", "latitude": 13.08, "longitude": 80.27}]
    out = json.loads(impl.get_weather("Chennai", client=httpx.Client(transport=_transport(geo))))
    assert out["location"].startswith("Chennai") and out["temperature_c"] == 29.4
    assert out["conditions"] == "slight rain" and out["rain_probability_pct"] == 70


def test_weather_unknown_city_and_network_error():
    with pytest.raises(impl.ToolError, match="Could not find"):
        impl.get_weather("Zxqvbnmton", client=httpx.Client(transport=_transport([])))
    with pytest.raises(impl.ToolError, match="unavailable"):
        impl.get_weather("Chennai", client=httpx.Client(transport=_transport([], fail=True)))
    with pytest.raises(impl.ToolError):
        impl.get_weather("")
