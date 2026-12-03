"""Execution trace: an ordered record of everything the agent did.

Every protocol message (initialize, tools/list, tools/call), every LLM decision
and every limit/guardrail event becomes a TraceEvent. The Streamlit UI renders
events live through the ``on_event`` callback, and the evaluation framework
stores the full trace of every test case for failure analysis.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

# Event kinds
MCP_INITIALIZE = "mcp.initialize"
MCP_TOOLS_LIST = "mcp.tools/list"
LLM_REQUEST = "llm.request"
LLM_TOOL_SELECTION = "llm.tool_selection"
TOOL_CALL = "tool.call"
TOOL_RESULT = "tool.result"
LLM_FINAL = "llm.final"
LIMIT = "guardrail.limit"
ERROR = "error"


@dataclass
class TraceEvent:
    kind: str
    title: str
    data: dict[str, Any] = field(default_factory=dict)
    status: str = "ok"            # ok | error | blocked | info
    t_ms: float = 0.0             # time since the trace started
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Trace:
    def __init__(self, on_event: Callable[[TraceEvent], None] | None = None):
        self.events: list[TraceEvent] = []
        self._t0 = time.perf_counter()
        self._on_event = on_event

    def add(self, kind: str, title: str, data: dict | None = None, status: str = "ok",
            duration_ms: float | None = None) -> TraceEvent:
        ev = TraceEvent(kind, title, data or {}, status,
                        round((time.perf_counter() - self._t0) * 1000, 1), duration_ms)
        self.events.append(ev)
        if self._on_event:
            try:
                self._on_event(ev)
            except Exception:  # a UI callback must never break the agent
                pass
        return ev

    def to_list(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self.events]
