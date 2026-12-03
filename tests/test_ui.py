"""Streamlit UI smoke tests (no LLM needed)."""
import asyncio

from streamlit.testing.v1 import AppTest

from app.ui_components import jsonrpc_messages
from client.agent import run_question
from config import ROOT_DIR
from tests.conftest import ScriptedLLM, answer, call

APP = str(ROOT_DIR / "app" / "streamlit_app.py")


def test_app_renders_and_discovers_tools():
    at = AppTest.from_file(APP, default_timeout=90).run()
    assert not at.exception

    # Verify that technical tabs are hidden by default.
    assert len(at.tabs) == 0

    # Enable Developer Mode.
    toggle = next(
        t for t in at.toggle
        if t.label == "Developer Tools & Tabs"
    )
    assert toggle.value is False
    toggle.set_value(True).run()

    # Verify that technical tabs are now accessible.
    assert not at.exception
    assert [t.label for t in at.tabs][:2] == [
        "💬 Assistant", "🧰 MCP Server"
    ]

    # Verify MCP server discovery.
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Server"] == "campus-mcp"
    assert metrics["Tools discovered"] == "9"

    # Disable Developer Mode and verify tabs are hidden again.
    toggle = next(
        t for t in at.toggle
        if t.label == "Developer Tools & Tabs"
    )
    toggle.set_value(False).run()

    assert not at.exception
    assert len(at.tabs) == 0


def test_question_without_ollama_shows_error_not_crash():
    at = AppTest.from_file(APP, default_timeout=90).run()
    at.chat_input[0].set_value("Who teaches CS510?").run()
    assert not at.exception
    assert len(at.chat_message) == 2  # user + assistant (answer or readable error)


def test_jsonrpc_reconstruction_from_real_trace():
    llm = ScriptedLLM([call("list_tables"), answer("ok")])
    res = asyncio.run(run_question("x", "x", "mcp", llm=llm)).to_dict()
    methods = [m.get("method") for _, m in jsonrpc_messages(res["trace"])]
    assert methods[:4] == ["initialize", None, "notifications/initialized", "tools/list"]
    assert "tools/call" in methods
