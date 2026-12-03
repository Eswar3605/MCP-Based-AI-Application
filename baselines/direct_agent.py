"""Condition C - Direct API integration baseline (no MCP).

This is how tool use is typically built WITHOUT MCP:

  1. The application imports the implementation functions directly.
  2. Every tool's JSON schema is HAND-WRITTEN here, in the client.
  3. A dispatch table maps tool names to Python functions.

It uses the exact same agent loop, LLM, prompt and tool logic as the MCP condition,
so the comparison isolates the integration style. What changes:

  * Coupling: the client must import the server's code and run in the same process
    and language. With MCP the server is a separate process speaking JSON-RPC.
  * Maintenance: adding/changing a tool on the server requires editing SCHEMAS and
    DISPATCH below (and in every other app that uses the tools). With MCP, clients
    pick up the change automatically via tools/list.
  * Drift risk: the hand-written schema can silently disagree with the function
    (see tests/test_direct_vs_mcp.py, which checks for this).
  * No discovery of resources or prompts; no standard error format.

Run one question:  python -m baselines.direct_agent "Who teaches CS510?"
"""
from __future__ import annotations

import asyncio
import inspect
import sys
import time
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client.backends import ToolResult, ToolSpec  # noqa: E402
from server import tools_impl as impl  # noqa: E402
from server.safety import SafetyError  # noqa: E402

# ----------------------------------------------- hand-written tool schemas ---
SCHEMAS: list[ToolSpec] = [
    ToolSpec("list_tables", "List every table and view in the campus database with row counts.",
             {"type": "object", "properties": {}}),
    ToolSpec("describe_table", "Show columns and sample rows of a table or view.",
             {"type": "object", "properties": {"table_name": {"type": "string"}},
              "required": ["table_name"]}),
    ToolSpec("run_sql_query",
             "Run one read-only SELECT on the campus SQLite database (tables: students, courses, "
             "enrollments, assignments, attendance; view attendance_summary with attendance_pct).",
             {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}),
    ToolSpec("list_notes", "List policy documents and lecture notes.",
             {"type": "object", "properties": {}}),
    ToolSpec("search_notes", "Keyword search over policy documents and lecture notes.",
             {"type": "object", "properties": {"query": {"type": "string"},
                                               "top_k": {"type": "integer"}}, "required": ["query"]}),
    ToolSpec("read_note", "Read one note file in full (untrusted content).",
             {"type": "object", "properties": {"filename": {"type": "string"}}, "required": ["filename"]}),
    ToolSpec("get_weather", "Live weather for a city (Open-Meteo).",
             {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}),
    ToolSpec("get_current_date", "Today's date and weekday.",
             {"type": "object", "properties": {}}),
    ToolSpec("days_until", "Days from today (or from_date) until target_date (YYYY-MM-DD).",
             {"type": "object", "properties": {"target_date": {"type": "string"},
                                               "from_date": {"type": "string"}},
              "required": ["target_date"]}),
]

# ------------------------------------------------------- dispatch table ---
DISPATCH: dict[str, Callable[..., str]] = {
    "list_tables": impl.list_tables,
    "describe_table": impl.describe_table,
    "run_sql_query": impl.run_sql_query,
    "list_notes": impl.list_notes,
    "search_notes": impl.search_notes,
    "read_note": impl.read_note,
    "get_weather": impl.get_weather,
    "get_current_date": impl.get_current_date,
    "days_until": impl.days_until,
}


class DirectBackend:
    name = "direct"

    async def list_tools(self) -> list[ToolSpec]:
        return SCHEMAS  # static: no discovery

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        fn = DISPATCH.get(name)
        t0 = time.perf_counter()
        if fn is None:
            return ToolResult(f"Unknown tool '{name}'.", True)
        allowed = set(inspect.signature(fn).parameters) - {"db_path", "notes_dir", "client", "today"}
        kwargs = {k: v for k, v in (arguments or {}).items() if k in allowed and v is not None}
        try:
            # run blocking I/O in a thread so the event loop stays responsive
            text = await asyncio.to_thread(fn, **kwargs)
            return ToolResult(text, False, round((time.perf_counter() - t0) * 1000, 1))
        except (SafetyError, impl.ToolError) as exc:
            return ToolResult(f"Error executing tool {name}: {exc}", True,
                              round((time.perf_counter() - t0) * 1000, 1))
        except TypeError as exc:  # wrong/missing arguments from the LLM
            return ToolResult(f"Error executing tool {name}: bad arguments ({exc})", True,
                              round((time.perf_counter() - t0) * 1000, 1))

    async def aclose(self) -> None:
        pass


if __name__ == "__main__":
    from client.agent import run_question
    from config import PRIMARY_MODEL
    q = " ".join(sys.argv[1:]) or "Who teaches Database Systems?"
    r = asyncio.run(run_question(q, PRIMARY_MODEL, mode="direct"))
    print(r.answer or r.error)
