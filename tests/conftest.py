"""Shared fixtures. The synthetic data is deterministic, so rebuilding it is safe."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from client.llm import LLMReply, ToolCallRequest  # noqa: E402
from config import DB_PATH, NOTES_DIR, TEST_CASES_PATH  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def project_data():
    """Make sure database, notes and test cases exist before any test runs."""
    if not DB_PATH.exists() or not any(NOTES_DIR.glob("*.md")) or not TEST_CASES_PATH.exists():
        from init_project import initialise
        initialise(verbose=False)
    yield


class ScriptedLLM:
    """Test double for the LLM: returns pre-defined replies in order.

    Used ONLY in unit tests to exercise the agent loop deterministically without a
    model. All tool calls it requests are executed by the real backends.
    """
    model = "scripted-test-llm"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def chat(self, messages, tools=None):
        self.calls.append({"messages": [dict(m) for m in messages], "tools": tools})
        if not self.replies:
            return LLMReply("(no more scripted replies)")
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def call(name, **args):
    return LLMReply("", [ToolCallRequest(name, args)])


def answer(text):
    return LLMReply(text)
