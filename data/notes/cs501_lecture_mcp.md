# CS501 Lecture 11: Model Context Protocol (MCP)

MCP is an open protocol, introduced by Anthropic in November 2024, that standardises how
LLM applications connect to external tools and data.

## Roles
- **Host**: the user-facing application (chat app, IDE).
- **Client**: lives inside the host and keeps a 1:1 connection with one server.
- **Server**: exposes capabilities.

## The three server capability types
1. **Tools**: functions the model can call (model-controlled).
2. **Resources**: read-only data identified by URIs (application-controlled).
3. **Prompts**: reusable prompt templates (user-controlled).

## Transport and discovery
Messages use JSON-RPC 2.0 over stdio (local) or Streamable HTTP (remote).
Discovery happens at runtime with `tools/list`, `resources/list` and `prompts/list`,
and tools are executed with `tools/call`. A client therefore does not need to be changed
when a server adds a new tool.

## MCP versus direct function calling
With direct calling, each application hard-codes each tool's schema and implementation
(an N x M integration problem). With MCP, any compliant client can use any compliant
server (N + M).
