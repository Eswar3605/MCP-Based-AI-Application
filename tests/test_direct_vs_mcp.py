"""Direct-API baseline vs MCP: same capabilities, different integration."""
import asyncio

from baselines.direct_agent import DISPATCH, SCHEMAS, DirectBackend
from client.backends import MCPBackend


def test_direct_and_mcp_return_identical_results():
    calls = [("run_sql_query", {"query": "SELECT title FROM courses ORDER BY course_code LIMIT 3"}),
             ("days_until", {"target_date": "2026-12-15", "from_date": "2026-11-17"}),
             ("read_note", {"filename": "library_hours.md"}),
             ("run_sql_query", {"query": "DELETE FROM students"})]

    async def go():
        direct = DirectBackend()
        async with MCPBackend() as mcp:
            return [((await direct.call_tool(n, a)), (await mcp.call_tool(n, a))) for n, a in calls]
    for d, m in asyncio.run(go()):
        assert d.is_error == m.is_error
        if not d.is_error:
            assert d.text == m.text
        else:
            assert d.text.split(": ", 1)[1] in m.text  # same guardrail message


def test_hand_written_schemas_cover_server_tools():
    """Drift check: the hand-maintained direct schemas must match what the MCP server publishes.
    With MCP this test is unnecessary - the schema comes from the server itself."""
    async def go():
        async with MCPBackend() as mcp:
            return await mcp.list_tools()
    discovered = {t.name: t for t in asyncio.run(go())}
    hand = {t.name: t for t in SCHEMAS}
    assert set(hand) == set(discovered) == set(DISPATCH)
    for name, spec in discovered.items():
        assert set(hand[name].input_schema.get("required", [])) == set(spec.input_schema.get("required", [])), name
