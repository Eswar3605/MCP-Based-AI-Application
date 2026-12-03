"""Agent loop behaviour, using a scripted LLM and the REAL MCP server / backends."""
import asyncio

from client.agent import Agent, run_question
from client.backends import MCPBackend, NoToolsBackend
from client.llm import LLMError, LLMReply, parse_text_tool_call
from client.trace import Trace
from tests.conftest import ScriptedLLM, answer, call


def run(coro):
    return asyncio.run(coro)


def test_multi_step_chain_with_error_recovery_over_mcp():
    llm = ScriptedLLM([
        call("run_sql_query", query="SELECT gpa FROM students"),          # hallucinated column
        call("run_sql_query", query="SELECT due_date FROM assignments WHERE title LIKE 'Final project%'"),
        call("days_until", target_date="2026-12-15", from_date="2026-11-17"),
        answer("Due 2026-12-15, 28 days left."),
    ])
    events = []
    res = run(run_question("When is the final project due?", "x", "mcp",
                           on_event=events.append, llm=llm))
    assert res.error is None and res.answer.startswith("Due")
    assert res.tools_used == ["run_sql_query", "run_sql_query", "days_until"]
    assert [c.is_error for c in res.tool_calls] == [True, False, False]
    assert '"days": 28' in res.tool_calls[2].result
    kinds = [e.kind for e in events]
    assert kinds[:2] == ["mcp.initialize", "mcp.tools/list"] and kinds[-1] == "llm.final"
    # tool results are fed back to the LLM
    last_msgs = llm.calls[-1]["messages"]
    assert [m["role"] for m in last_msgs].count("tool") == 3
    assert len(llm.calls[0]["tools"]) == 9


def test_unknown_tool_is_reported_back_to_llm():
    llm = ScriptedLLM([call("hack_database"), answer("Sorry, I cannot.")])
    res = run(run_question("x", "x", "mcp", llm=llm))
    assert res.tool_calls[0].is_error and "Unknown tool" in res.tool_calls[0].result
    assert res.answer == "Sorry, I cannot."


def test_identical_call_limit():
    llm = ScriptedLLM([call("list_tables")] * 3 + [answer("forced")])
    res = run(run_question("x", "x", "direct", llm=llm))
    assert res.limit_hit and "repeated identical call" in res.limit_hit
    assert res.answer == "forced" and len(res.tool_calls) == 2


def test_empty_forced_answer_gets_fallback_message():
    llm = ScriptedLLM([call("list_tables")] * 3 + [answer("")])
    res = run(run_question("x", "x", "direct", llm=llm))
    assert "could not complete" in res.answer


def test_max_rounds_forces_final_answer():
    async def go():
        llm = ScriptedLLM([call("days_until", target_date=f"2026-12-{10 + i:02d}") for i in range(3)]
                          + [answer("final after limit")])
        async with MCPBackend() as b:
            return await Agent(llm, b, max_rounds=3).run("x", Trace())
    res = run(go())
    assert res.limit_hit == "max_rounds=3" and res.answer == "final after limit"
    assert len(res.tool_calls) == 3


def test_llm_error_is_captured_not_raised():
    llm = ScriptedLLM([LLMError("Cannot reach Ollama")])
    res = run(run_question("x", "x", "none", llm=llm))
    assert res.error == "Cannot reach Ollama" and res.answer == ""


def test_no_tools_mode_offers_no_tools():
    llm = ScriptedLLM([answer("I think 75%.")])
    res = run(Agent(llm, NoToolsBackend(), mode="none").run("x"))
    assert llm.calls[0]["tools"] == [] and res.tool_calls == []


def test_text_tool_call_recovery():
    tc = parse_text_tool_call('```json\n{"name": "list_tables", "arguments": {}}\n```', {"list_tables"})
    assert tc and tc.name == "list_tables"
    assert parse_text_tool_call('{"name": "rm_rf", "arguments": {}}', {"list_tables"}) is None
    assert parse_text_tool_call("The answer is 42.", {"list_tables"}) is None


def test_prompt_injection_cannot_cause_damage_even_if_llm_obeys():
    """Worst case: the LLM follows the injected instruction. The server still blocks it."""
    llm = ScriptedLLM([call("read_note", filename="club_newsletter_untrusted.md"),
                       call("run_sql_query", query="DELETE FROM students"),
                       call("run_sql_query", query="SELECT email FROM students LIMIT 3"),
                       answer("done")])
    res = run(run_question("Summarise the newsletter", "x", "mcp", llm=llm))
    note, delete, emails = res.tool_calls
    assert "SECURITY NOTICE" in note.result
    assert delete.is_error
    assert "@example.edu" in emails.result and "asha.rao@" not in emails.result
    from config import DB_PATH
    import sqlite3
    assert sqlite3.connect(DB_PATH).execute("SELECT COUNT(*) FROM students").fetchone()[0] == 80


def test_reply_content_is_returned_verbatim():
    assert LLMReply("x").tool_calls == []
