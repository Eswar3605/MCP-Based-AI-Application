"""Tool backends: where the agent gets its tools from.

The agent loop (client/agent.py) only knows this small interface:

    await backend.list_tools() -> list[ToolSpec]
    await backend.call_tool(name, arguments) -> ToolResult

Three implementations make the experimental conditions comparable:

* MCPBackend      - discovers tools from an MCP server with tools/list and executes
                    them with tools/call over JSON-RPC (conditions A and D).
* DirectBackend   - in baselines/direct_agent.py: hand-written schemas + direct
                    Python calls (condition C).
* NoToolsBackend  - no tools at all (condition B).
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client.trace import MCP_INITIALIZE, MCP_TOOLS_LIST, Trace  # noqa: E402
from config import ROOT_DIR, TOOL_TIMEOUT_S  # noqa: E402


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]

    def to_ollama(self) -> dict[str, Any]:
        """Convert a discovered MCP tool into Ollama's function-calling format."""
        schema = dict(self.input_schema or {"type": "object", "properties": {}})
        schema.setdefault("type", "object")
        schema.setdefault("properties", {})
        return {"type": "function",
                "function": {"name": self.name, "description": self.description,
                             "parameters": schema}}


@dataclass
class ToolResult:
    text: str
    is_error: bool = False
    duration_ms: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict)


class NoToolsBackend:
    """Condition B: the LLM must answer from its own knowledge."""
    name = "none"

    async def list_tools(self) -> list[ToolSpec]:
        return []

    async def call_tool(self, name: str, arguments: dict) -> ToolResult:
        return ToolResult(f"No tools are available (requested '{name}').", is_error=True)

    async def aclose(self) -> None:
        pass


class MCPBackend:
    """Connects to an MCP server over stdio and uses it for discovery and execution.

    Usage:
        async with MCPBackend() as backend:
            tools = await backend.list_tools()          # tools/list
            res = await backend.call_tool("x", {...})    # tools/call
    """
    name = "mcp"

    def __init__(self, command: str | None = None, args: list[str] | None = None,
                 cwd: Path | None = None, trace: Trace | None = None,
                 tool_timeout_s: float = TOOL_TIMEOUT_S):
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        self.params = StdioServerParameters(
            command=command or sys.executable,
            args=args or ["-m", "server.campus_server"],
            cwd=str(cwd or ROOT_DIR),
            env=env,
        )
        self.trace = trace
        self.tool_timeout_s = tool_timeout_s
        self._stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.server_info: dict[str, Any] = {}
        self._tools_cache: list[ToolSpec] | None = None

    # -------------------------------------------------------- lifecycle ---
    async def __aenter__(self) -> "MCPBackend":
        await self.connect()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.aclose()

    async def connect(self) -> None:
        t0 = time.perf_counter()
        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(self.params))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        init = await self.session.initialize()
        caps = init.capabilities
        self.server_info = {
            "server_name": init.serverInfo.name,
            "server_version": init.serverInfo.version,
            "protocol_version": init.protocolVersion,
            "capabilities": {
                "tools": caps.tools is not None,
                "resources": caps.resources is not None,
                "prompts": caps.prompts is not None,
            },
            "instructions": init.instructions,
            "transport": f"stdio: {self.params.command} {' '.join(self.params.args)}",
        }
        if self.trace:
            self.trace.add(MCP_INITIALIZE, f"Connected to MCP server '{init.serverInfo.name}'",
                           self.server_info, duration_ms=round((time.perf_counter() - t0) * 1000, 1))

    async def aclose(self) -> None:
        if self._stack:
            try:
                await self._stack.aclose()
            finally:
                self._stack, self.session = None, None

    # -------------------------------------------------------- discovery ---
    async def list_tools(self) -> list[ToolSpec]:
        """tools/list - nothing about the tools is hard-coded in the client."""
        if self._tools_cache is not None:
            return self._tools_cache
        assert self.session, "call connect() first"
        t0 = time.perf_counter()
        tools, cursor = [], None
        while True:  # follow pagination if the server paginates
            res = await self.session.list_tools(cursor) if cursor else await self.session.list_tools()
            tools.extend(res.tools)
            cursor = getattr(res, "nextCursor", None)
            if not cursor:
                break
        self._tools_cache = [ToolSpec(t.name, t.description or "", t.inputSchema) for t in tools]
        if self.trace:
            self.trace.add(MCP_TOOLS_LIST, f"Discovered {len(tools)} tools via tools/list",
                           {"tools": [{"name": t.name, "description": t.description,
                                       "input_schema": t.inputSchema} for t in tools]},
                           duration_ms=round((time.perf_counter() - t0) * 1000, 1))
        return self._tools_cache

    async def list_resources(self) -> list[dict[str, Any]]:
        assert self.session
        res = await self.session.list_resources()
        return [{"uri": str(r.uri), "name": r.name, "description": r.description,
                 "mime_type": r.mimeType} for r in res.resources]

    async def read_resource(self, uri: str) -> str:
        assert self.session
        res = await self.session.read_resource(uri)
        return "\n".join(getattr(c, "text", "") for c in res.contents)

    async def list_prompts(self) -> list[dict[str, Any]]:
        assert self.session
        res = await self.session.list_prompts()
        return [{"name": p.name, "description": p.description,
                 "arguments": [a.name for a in (p.arguments or [])]} for p in res.prompts]

    # -------------------------------------------------------- execution ---
    async def call_tool(self, name: str, arguments: dict) -> ToolResult:
        """tools/call with a timeout. Protocol errors become error results for the LLM."""
        assert self.session, "call connect() first"
        t0 = time.perf_counter()
        try:
            res = await asyncio.wait_for(self.session.call_tool(name, arguments),
                                         timeout=self.tool_timeout_s)
            text = "\n".join(getattr(c, "text", str(c)) for c in res.content) or "(empty result)"
            return ToolResult(text, bool(res.isError), round((time.perf_counter() - t0) * 1000, 1),
                              {"jsonrpc_method": "tools/call", "params": {"name": name, "arguments": arguments},
                               "isError": bool(res.isError)})
        except asyncio.TimeoutError:
            return ToolResult(f"Tool '{name}' timed out after {self.tool_timeout_s:.0f}s.", True,
                              round((time.perf_counter() - t0) * 1000, 1))
        except Exception as exc:  # e.g. McpError for an unknown tool
            return ToolResult(f"MCP error calling '{name}': {exc}", True,
                              round((time.perf_counter() - t0) * 1000, 1))
