"""The agent loop: User -> LLM -> select tool -> execute -> observe -> ... -> answer.

    messages = [system, user]
    repeat (max MAX_ROUNDS):
        reply = LLM(messages, discovered_tools)
        if reply has no tool calls:  -> final answer
        for each tool call chosen by the LLM:
            result = backend.call_tool(name, args)     # tools/call for MCP
            messages += tool result                     # fed back for further reasoning
    if limits hit: ask the LLM for a final answer without tools

The LLM alone decides which tool(s) to call; the loop never routes by keywords.
Execution limits (rounds, total calls, identical repeated calls, per-call timeout)
prevent runaway loops. Every step is recorded in a Trace.

Convenience entry point (used by the UI and the evaluation):
    result = await run_question("...", model="qwen2.5:7b", mode="mcp")
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client.backends import MCPBackend, NoToolsBackend, ToolSpec  # noqa: E402
from client.llm import LLMError, create_llm  # noqa: E402
from client.prompts import (FORCE_ANSWER_PROMPT, SYSTEM_PROMPT_NO_TOOLS,  # noqa: E402
                            SYSTEM_PROMPT_TOOLS)
from client.trace import (ERROR, LIMIT, LLM_FINAL, LLM_REQUEST,  # noqa: E402
                          LLM_TOOL_SELECTION, TOOL_CALL, TOOL_RESULT, Trace, TraceEvent)
from config import (MAX_IDENTICAL_CALLS, MAX_ROUNDS, MAX_TOOL_CALLS,  # noqa: E402
                    MAX_TOOL_RESULT_CHARS)


@dataclass
class ToolCallRecord:
    name: str
    arguments: dict[str, Any]
    result: str
    is_error: bool
    duration_ms: float
    round: int


@dataclass
class AgentResult:
    question: str
    answer: str
    model: str
    mode: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    rounds: int = 0
    latency_ms: float = 0.0
    llm_latency_ms: float = 0.0
    prompt_tokens: int = 0
    output_tokens: int = 0
    limit_hit: str | None = None
    error: str | None = None
    available_tools: list[str] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)

    @property
    def tools_used(self) -> list[str]:
        return [c.name for c in self.tool_calls]

    def to_dict(self) -> dict[str, Any]:
        d = self.__dict__.copy()
        d["tool_calls"] = [c.__dict__ for c in self.tool_calls]
        d["tools_used"] = self.tools_used
        return d


def _truncate(text: str, limit: int = MAX_TOOL_RESULT_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n...[truncated {len(text) - limit} chars]"


class Agent:
    def __init__(self, llm: Any, backend: Any, system_prompt: str | None = None,
                 max_rounds: int = MAX_ROUNDS, max_tool_calls: int = MAX_TOOL_CALLS,
                 max_identical_calls: int = MAX_IDENTICAL_CALLS, mode: str = "mcp"):
        self.llm = llm
        self.backend = backend
        self.mode = mode
        self.system_prompt = system_prompt or (
            SYSTEM_PROMPT_NO_TOOLS if isinstance(backend, NoToolsBackend) else SYSTEM_PROMPT_TOOLS)
        self.max_rounds = max_rounds
        self.max_tool_calls = max_tool_calls
        self.max_identical_calls = max_identical_calls

    async def run(self, question: str, trace: Trace | None = None,
                  history: list[dict] | None = None) -> AgentResult:
        trace = trace or Trace()
        t0 = time.perf_counter()
        result = AgentResult(question, "", getattr(self.llm, "model", "?"), self.mode)

        specs: list[ToolSpec] = await self.backend.list_tools()
        tools = [s.to_ollama() for s in specs]
        known = {s.name for s in specs}
        result.available_tools = sorted(known)

        messages: list[dict[str, Any]] = [{"role": "system", "content": self.system_prompt}]
        messages += history or []
        messages.append({"role": "user", "content": question})
        seen_calls: dict[str, int] = {}

        try:
            for rnd in range(1, self.max_rounds + 1):
                result.rounds = rnd
                trace.add(LLM_REQUEST, f"Round {rnd}: asking {result.model} what to do",
                          {"model": result.model, "messages": len(messages), "tools_offered": len(tools)},
                          status="info")
                reply = await self.llm.chat(messages, tools)
                result.llm_latency_ms += reply.latency_ms
                result.prompt_tokens += reply.prompt_tokens
                result.output_tokens += reply.output_tokens

                if not reply.tool_calls:
                    result.answer = reply.content.strip()
                    trace.add(LLM_FINAL, "LLM produced the final answer",
                              {"answer": result.answer, "tokens": reply.output_tokens},
                              duration_ms=reply.latency_ms)
                    break

                trace.add(LLM_TOOL_SELECTION,
                          "LLM selected: " + ", ".join(c.name for c in reply.tool_calls),
                          {"tool_calls": [{"name": c.name, "arguments": c.arguments}
                                          for c in reply.tool_calls],
                           "reasoning_text": reply.content,
                           "parsed_from_text": reply.parsed_from_text},
                          duration_ms=reply.latency_ms)
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": reply.content,
                    "tool_calls": [{"function": {"name": c.name, "arguments": c.arguments},
                                    **({"id": c.call_id} if getattr(c, "call_id", None) else {})}
                                   for c in reply.tool_calls],
                }
                if getattr(reply, "raw_parts", None):
                    assistant_msg["_gemini_parts"] = reply.raw_parts
                messages.append(assistant_msg)

                for call in reply.tool_calls:
                    key = f"{call.name}:{json.dumps(call.arguments, sort_keys=True)}"
                    seen_calls[key] = seen_calls.get(key, 0) + 1
                    if len(result.tool_calls) >= self.max_tool_calls:
                        result.limit_hit = f"max_tool_calls={self.max_tool_calls}"
                    elif seen_calls[key] > self.max_identical_calls:
                        result.limit_hit = f"repeated identical call to {call.name}"
                    if result.limit_hit:
                        trace.add(LIMIT, f"Execution limit reached: {result.limit_hit}", status="blocked")
                        limit_msg: dict[str, Any] = {"role": "tool", "tool_name": call.name,
                                                     "content": "Not executed: tool-call limit reached."}
                        if getattr(call, "call_id", None):
                            limit_msg["tool_call_id"] = call.call_id
                        messages.append(limit_msg)
                        continue

                    if call.name not in known:
                        text, is_err, dur = (f"Unknown tool '{call.name}'. Available tools: "
                                             f"{', '.join(sorted(known)) or 'none'}"), True, 0.0
                        trace.add(TOOL_CALL, f"LLM requested a tool that does not exist: {call.name}",
                                  {"name": call.name, "arguments": call.arguments}, status="error")
                    else:
                        trace.add(TOOL_CALL, f"tools/call → {call.name}",
                                  {"name": call.name, "arguments": call.arguments,
                                   "transport": self.mode}, status="info")
                        res = await self.backend.call_tool(call.name, call.arguments)
                        text, is_err, dur = res.text, res.is_error, res.duration_ms
                        status = "error" if is_err else "ok"
                        if is_err and any(w in text.lower() for w in
                                          ("not allowed", "access denied", "read-only", "blocked")):
                            status = "blocked"
                        trace.add(TOOL_RESULT,
                                  f"{call.name} {'returned an error' if is_err else 'succeeded'}",
                                  {"name": call.name, "result": _truncate(text, 3000), "is_error": is_err},
                                  status=status, duration_ms=dur)

                    result.tool_calls.append(ToolCallRecord(call.name, call.arguments, text,
                                                            is_err, dur, rnd))
                    tool_msg: dict[str, Any] = {"role": "tool", "tool_name": call.name,
                                                "content": _truncate(text)}
                    if getattr(call, "call_id", None):
                        tool_msg["tool_call_id"] = call.call_id
                    messages.append(tool_msg)

                if result.limit_hit:
                    break
            else:
                result.limit_hit = result.limit_hit or f"max_rounds={self.max_rounds}"
                trace.add(LIMIT, f"Execution limit reached: {result.limit_hit}", status="blocked")

            if not result.answer:  # limits hit -> one last answer without tools
                messages.append({"role": "user", "content": FORCE_ANSWER_PROMPT})
                reply = await self.llm.chat(messages, None)
                result.llm_latency_ms += reply.latency_ms
                result.answer = reply.content.strip() or (
                    "I could not complete this request within the tool-call limits. "
                    "Please rephrase or ask a more specific question.")
                trace.add(LLM_FINAL, "LLM produced the final answer (forced after limit)",
                          {"answer": result.answer}, duration_ms=reply.latency_ms)

        except LLMError as exc:
            result.error = str(exc)
            trace.add(ERROR, "LLM error", {"error": str(exc)}, status="error")
        except Exception as exc:  # never crash the UI / evaluation run
            result.error = f"{type(exc).__name__}: {exc}"
            trace.add(ERROR, "Unexpected error", {"error": result.error}, status="error")

        result.latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        result.trace = trace.to_list()
        return result


async def run_question(question: str, model: str, mode: str = "mcp",
                       on_event: Callable[[TraceEvent], None] | None = None,
                       history: list[dict] | None = None, llm: Any = None) -> AgentResult:
    """Run one question end-to-end.

    mode: "mcp"    -> MCPBackend (connect, initialize, tools/list, tools/call)
          "direct" -> DirectBackend (hand-written schemas, direct Python calls)
          "none"   -> no tools
    """
    trace = Trace(on_event)
    llm = llm or create_llm(model)
    if mode == "mcp":
        try:
            async with MCPBackend(trace=trace) as backend:
                return await Agent(llm, backend, mode="mcp").run(question, trace, history)
        except Exception as exc:
            trace.add(ERROR, "Could not start or talk to the MCP server", {"error": str(exc)}, status="error")
            return AgentResult(question, "", model, mode, error=f"MCP server error: {exc}",
                               trace=trace.to_list())
    if mode == "direct":
        from baselines.direct_agent import DirectBackend
        return await Agent(llm, DirectBackend(), mode="direct").run(question, trace, history)
    if mode == "none":
        return await Agent(llm, NoToolsBackend(), mode="none").run(question, trace, history)
    raise ValueError(f"Unknown mode '{mode}'")
