"""End-to-end MCP protocol tests: a real server subprocess over stdio JSON-RPC.

Includes the key claim of the project: the client discovers tools dynamically.
A second server that adds a NEW tool is launched, and the unchanged client and
agent discover it and use it without any code change.
"""
import asyncio
import json
import sys
import textwrap

from client.agent import Agent
from client.backends import MCPBackend
from client.trace import Trace
from tests.conftest import ScriptedLLM, answer, call

EXPECTED_TOOLS = {"list_tables", "describe_table", "run_sql_query", "list_notes", "search_notes",
                  "read_note", "get_weather", "get_current_date", "days_until"}


def run(coro):
    return asyncio.run(coro)


def test_initialize_and_discovery():
    async def go():
        trace = Trace()
        async with MCPBackend(trace=trace) as b:
            tools = await b.list_tools()
            res = await b.list_resources()
            prompts = await b.list_prompts()
            schema = await b.read_resource("campus://schema")
            return b.server_info, tools, res, prompts, schema, trace
    info, tools, res, prompts, schema, trace = run(go())
    assert info["server_name"] == "campus-mcp" and info["capabilities"]["tools"]
    assert {t.name for t in tools} == EXPECTED_TOOLS
    for t in tools:
        assert t.description.strip(), t.name
        assert t.input_schema["type"] == "object"
        f = t.to_ollama()["function"]
        assert f["name"] == t.name and "properties" in f["parameters"]
    assert run_sql_required(tools) == ["query"]
    assert {r["uri"] for r in res} == {"campus://schema", "campus://notes-index"}
    assert prompts[0]["name"] == "campus_assistant"
    assert "attendance_summary(" in schema
    assert [e.kind for e in trace.events] == ["mcp.initialize", "mcp.tools/list"]


def run_sql_required(tools):
    return next(t for t in tools if t.name == "run_sql_query").input_schema.get("required")


def test_tools_call_success_and_error():
    async def go():
        async with MCPBackend() as b:
            ok = await b.call_tool("run_sql_query", {"query": "SELECT COUNT(*) AS n FROM courses"})
            blocked = await b.call_tool("run_sql_query", {"query": "DROP TABLE students"})
            traversal = await b.call_tool("read_note", {"filename": "../config.py"})
            bad_args = await b.call_tool("days_until", {})
            unknown = await b.call_tool("format_hard_drive", {})
            return ok, blocked, traversal, bad_args, unknown
    ok, blocked, traversal, bad_args, unknown = run(go())
    assert not ok.is_error and json.loads(ok.text)["rows"] == [[10]]
    assert blocked.is_error and "read-only" in blocked.text.lower()
    assert traversal.is_error and "denied" in traversal.text.lower()
    assert bad_args.is_error
    assert unknown.is_error


def test_new_server_tool_is_discovered_without_client_changes(tmp_path):
    """Add a tool on the server side only; the generic client/agent picks it up."""
    from config import ROOT_DIR
    server_file = tmp_path / "extended_server.py"
    server_file.write_text(textwrap.dedent(f"""
        import sys; sys.path.insert(0, {str(ROOT_DIR)!r})
        from server.campus_server import mcp

        @mcp.tool()
        def get_exam_hall(course_code: str) -> str:
            '''Return the exam hall for a course (tool added after the client was written).'''
            return f"{{course_code}} exam is in Hall 3"

        if __name__ == "__main__":
            mcp.run()
    """), encoding="utf-8")

    async def go():
        trace = Trace()
        async with MCPBackend(args=[str(server_file)], trace=trace) as b:
            llm = ScriptedLLM([call("get_exam_hall", course_code="CS501"), answer("Hall 3")])
            res = await Agent(llm, b).run("Where is the CS501 exam?", trace)
            offered = {t["function"]["name"] for t in llm.calls[0]["tools"]}
            return res, offered
    res, offered = run(go())
    assert "get_exam_hall" in offered and len(offered) == 10
    assert res.tool_calls[0].result == "CS501 exam is in Hall 3"
    assert res.answer == "Hall 3"


def test_server_runs_standalone_module():
    """The server module is importable and exposes the FastMCP instance."""
    import importlib
    mod = importlib.import_module("server.campus_server")
    assert mod.mcp.name == "campus-mcp"
    assert sys.executable
