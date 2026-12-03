"""Rendering helpers and styling for the Streamlit app."""
from __future__ import annotations

import html
import json
from typing import Any

import streamlit as st

CSS = """
<style>
:root {
    --primary: #413ECB;
    --primary-hover: #3532B0;
    --bg-page: #F7F6FC;
    --bg-sidebar: #F1F1FD;
    --user-bubble: #DFE3FE;
    --assistant-bubble: #FFFFFF;
    --text-navy: #060338;
    --text-body: #1E1B4B;
    --text-muted: #64748B;
    --border-subtle: #E2E8F0;
}

/* Background of main app with soft gradient orbs matching reference screenshot */
.stApp {
    background-color: #F7F6FC !important;
    background-image: 
        radial-gradient(circle at 18% 10%, rgba(223, 227, 254, 0.7) 0%, rgba(247, 246, 252, 0) 38%),
        radial-gradient(circle at 94% 75%, rgba(223, 227, 254, 0.65) 0%, rgba(247, 246, 252, 0) 42%) !important;
    background-attachment: fixed !important;
}

/* Constrain and center main container */
.block-container {
    padding-top: 1.2rem !important;
    padding-bottom: 6.5rem !important;
    max-width: 960px !important;
    margin: 0 auto !important;
}

/* ========================================================================= */
/* Sidebar: Matching Reference Design with Lavender Tone & Watermark        */
/* ========================================================================= */

section[data-testid="stSidebar"][aria-expanded="true"] {
    width: 270px !important;
    min-width: 270px !important;
    max-width: 270px !important;
    background-color: #F1F1FD !important;
    background-image: 
        radial-gradient(ellipse at 50% 100%, rgba(223, 227, 254, 0.8) 0%, rgba(241, 241, 253, 0) 70%),
        url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' width='160' height='160' fill='%23413ECB' opacity='0.045'%3E%3Cpath d='M12 3L1 9L12 15L21 10.09V17H23V9M5 13.18V17.18L12 21L19 17.18V13.18L12 17L5 13.18Z'/%3E%3C/svg%3E") !important;
    background-position: center bottom -20px, center bottom 55px !important;
    background-repeat: no-repeat !important;
    border-right: 1px solid rgba(226, 232, 240, 0.8) !important;
}

section[data-testid="stSidebar"][aria-expanded="false"] {
    width: 0px !important;
    min-width: 0px !important;
    border-right: none !important;
}

/* Sidebar collapse/expand toggle button at extreme top-left */
button[data-testid="stExpandSidebarButton"] {
    position: fixed !important;
    top: 12px !important;
    left: 12px !important;
    z-index: 9999 !important;
    background: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 8px !important;
    box-shadow: 0 1px 4px rgba(65, 62, 203, 0.08) !important;
    color: #413ECB !important;
    padding: 4px !important;
}
button[data-testid="stExpandSidebarButton"]:hover {
    background: #F1F1FD !important;
    color: #3532B0 !important;
}

section[data-testid="stSidebar"] .block-container {
    padding: 1.5rem 1.1rem 2rem 1.1rem !important;
    max-width: 100% !important;
}

/* Sidebar brand header */
.sidebar-brand-container {
    margin-bottom: 12px;
}
.sidebar-brand-row {
    display: flex;
    align-items: center;
    gap: 9px;
    margin-bottom: 3px;
}
.sidebar-brand-name {
    font-size: 1.18rem;
    font-weight: 700;
    color: #060338;
    letter-spacing: -0.01em;
}
.sidebar-brand-sub {
    font-size: 0.84rem;
    color: #64748B;
    margin-left: 35px;
    margin-top: -3px;
    line-height: 1.35;
}

/* Status badge */
.sidebar-status-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.80rem;
    font-weight: 500;
    padding: 3px 12px;
    border-radius: 999px;
    background: #ECFDF5;
    color: #059669;
    border: 1px solid #A7F3D0;
    margin-top: 8px;
    margin-bottom: 16px;
}
.status-dot-green {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background-color: #059669;
    display: inline-block;
}

/* Sidebar "New Chat" button: Royal Purple matching reference */
section[data-testid="stSidebar"] button[kind="primary"] {
    background: #413ECB !important;
    border: 1px solid #413ECB !important;
    color: #FFFFFF !important;
    border-radius: 12px !important;
    font-weight: 500 !important;
    font-size: 0.92rem !important;
    padding: 9px 16px !important;
    box-shadow: 0 4px 14px rgba(65, 62, 203, 0.22) !important;
    transition: all 0.15s ease !important;
    margin-bottom: 12px !important;
}

section[data-testid="stSidebar"] button[kind="primary"]:hover {
    background: #3532B0 !important;
    border-color: #3532B0 !important;
    box-shadow: 0 6px 18px rgba(65, 62, 203, 0.3) !important;
    transform: translateY(-1px) !important;
}

section[data-testid="stSidebar"] button[kind="primary"]:active {
    transform: translateY(0) !important;
}

/* Toggle switch active color */
div[data-testid="stCheckbox"] input:checked + div,
div[data-baseweb="checkbox"] input:checked + div {
    background-color: #FB7185 !important;
}

/* Developer Mode Card in sidebar */
section[data-testid="stSidebar"] div[data-testid="stExpander"] {
    background: #FFFFFF !important;
    border: 1px solid #E5E7EB !important;
    border-radius: 10px !important;
    overflow: hidden !important;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.02) !important;
    margin-top: 16px !important;
}
section[data-testid="stSidebar"] div[data-testid="stExpander"] summary {
    padding: 10px 14px !important;
    font-weight: 500 !important;
    color: #1E1B4B !important;
    font-size: 0.88rem !important;
}

/* ========================================================================= */
/* Centered Main Header Banner                                              */
/* ========================================================================= */

.chat-header-banner {
    text-align: center;
    padding: 24px 16px 20px 16px;
    margin-bottom: 10px;
    user-select: none;
}
.chat-header-title-row {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 12px;
    margin-bottom: 6px;
}
.chat-header-title {
    font-size: 1.85rem !important;
    font-weight: 700 !important;
    color: #060338 !important;
    margin: 0 !important;
    letter-spacing: -0.02em;
}
.chat-header-sub {
    font-size: 0.96rem !important;
    color: #64748B !important;
    margin: 0 auto !important;
    max-width: 600px;
    line-height: 1.5;
}

/* ========================================================================= */
/* Chat Message Layout & Bubble Alignment                                    */
/* ========================================================================= */

@keyframes bubbleSlideIn {
    0% {
        opacity: 0;
        transform: translateY(6px);
    }
    100% {
        opacity: 1;
        transform: translateY(0);
    }
}

/* Base message row */
div[data-testid="stChatMessage"] {
    background-color: transparent !important;
    border: none !important;
    padding: 4px 0 !important;
    margin-bottom: 16px !important;
    width: 100% !important;
    display: flex !important;
    gap: 12px !important;
    animation: bubbleSlideIn 0.18s cubic-bezier(0.16, 1, 0.3, 1) forwards !important;
}

/* Circular Avatars in soft lavender with purple icon */
div[data-testid="stChatMessageAvatar"] {
    width: 36px !important;
    height: 36px !important;
    min-width: 36px !important;
    min-height: 36px !important;
    border-radius: 50% !important;
    background: #EDE9FE !important;
    border: none !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    color: #413ECB !important;
    box-shadow: 0 2px 6px rgba(65, 62, 203, 0.08) !important;
    flex-shrink: 0 !important;
    margin: 0 !important;
}

div[data-testid="stChatMessageAvatar"] svg,
div[data-testid="stChatMessageAvatar"] span {
    color: #413ECB !important;
    fill: #413ECB !important;
    font-size: 1.15rem !important;
}

/* USER MESSAGE: Align flush RIGHT with light purple bubble */
div[data-testid="stChatMessage"]:has(.user-bubble-anchor) {
    display: flex !important;
    flex-direction: row-reverse !important;
    justify-content: flex-start !important;
    align-items: flex-end !important;
    margin-left: auto !important;
    margin-right: 0 !important;
    width: 100% !important;
    gap: 12px !important;
}

div[data-testid="stChatMessage"]:has(.user-bubble-anchor) div[data-testid="stChatMessageContent"] {
    margin: 0 !important;
    margin-left: auto !important;
    display: inline-block !important;
    width: fit-content !important;
    max-width: 76% !important;
    min-width: 60px !important;
    flex-grow: 0 !important;
    flex-shrink: 0 !important;
    background: #DFE3FE !important; /* Exact light lavender from screenshot */
    color: #0F172A !important;
    border-radius: 20px 20px 4px 20px !important;
    padding: 12px 20px 8px 20px !important;
    border: none !important;
    box-shadow: 0 2px 10px rgba(65, 62, 203, 0.08) !important;
    text-align: left !important;
    word-break: break-word !important;
}

div[data-testid="stChatMessage"]:has(.user-bubble-anchor) div[data-testid="stChatMessageContent"] * {
    color: #0F172A !important;
}

/* ASSISTANT MESSAGE: Align flush LEFT with crisp white bubble */
div[data-testid="stChatMessage"]:has(.assistant-bubble-anchor) {
    display: flex !important;
    flex-direction: row !important;
    justify-content: flex-start !important;
    align-items: flex-start !important;
    margin-right: auto !important;
    margin-left: 0 !important;
    width: 100% !important;
    gap: 12px !important;
}

div[data-testid="stChatMessage"]:has(.assistant-bubble-anchor) div[data-testid="stChatMessageContent"] {
    margin: 0 !important;
    margin-right: auto !important;
    display: inline-block !important;
    width: fit-content !important;
    max-width: 82% !important;
    min-width: 60px !important;
    flex-grow: 0 !important;
    flex-shrink: 0 !important;
    background: #FFFFFF !important; /* Crisp white from screenshot */
    color: #0F172A !important;
    border-radius: 20px 20px 20px 4px !important;
    padding: 14px 22px 10px 22px !important;
    border: 1px solid rgba(226, 232, 240, 0.5) !important;
    box-shadow: 0 4px 20px rgba(65, 62, 203, 0.05), 0 1px 3px rgba(0, 0, 0, 0.02) !important;
    text-align: left !important;
    word-break: break-word !important;
}

div[data-testid="stChatMessageContent"] p {
    margin-bottom: 6px !important;
    line-height: 1.6 !important;
    font-size: 0.95rem !important;
    color: #0F172A !important;
}
div[data-testid="stChatMessageContent"] p:last-child {
    margin-bottom: 0 !important;
}

/* Timestamps & read receipts */
.chat-timestamp {
    font-size: 0.72rem;
    user-select: none;
    font-weight: 500;
    margin-top: 4px;
    margin-bottom: -1px;
}
.chat-timestamp.user-ts {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 4px;
    color: #55519E;
}
.chat-timestamp.user-ts .read-receipt {
    color: #413ECB;
    font-size: 0.78rem;
    font-weight: 600;
}
.chat-timestamp.assistant-ts {
    display: flex;
    align-items: center;
    justify-content: flex-start;
    color: #94A3B8;
}

/* Subtle typing dots */
.typing-dots {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 2px;
}
.typing-dot {
    width: 6px;
    height: 6px;
    background-color: #413ECB;
    border-radius: 50%;
    display: inline-block;
    animation: typingBounce 1.4s infinite ease-in-out both;
}
.typing-dot:nth-child(1) { animation-delay: -0.32s; }
.typing-dot:nth-child(2) { animation-delay: -0.16s; }
.typing-dot:nth-child(3) { animation-delay: 0s; }

@keyframes typingBounce {
    0%, 80%, 100% {
        transform: scale(0.6);
        opacity: 0.35;
    }
    40% {
        transform: scale(1.15);
        opacity: 1;
    }
}

/* ========================================================================= */
/* Floating Bottom Composer Pill (Matches Reference Screenshot)              */
/* ========================================================================= */

div[data-testid="stBottom"] {
    background: linear-gradient(180deg, rgba(247, 246, 252, 0) 0%, rgba(247, 246, 252, 0.95) 24%, #F7F6FC 100%) !important;
    backdrop-filter: blur(12px) !important;
    padding-top: 10px !important;
    padding-bottom: 22px !important;
    border-top: none !important;
}

div[data-testid="stBottom"] > div {
    max-width: 960px !important;
    margin: 0 auto !important;
    padding: 0 16px !important;
}

/* Reset outer wrapper */
div[data-testid="stChatInput"] {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
    outline: none !important;
}

/* Style the inner composer pill */
div[data-testid="stChatInput"] > div {
    background-color: #FFFFFF !important;
    border: 1px solid rgba(226, 232, 240, 0.8) !important;
    border-radius: 36px !important;
    box-shadow: 0 8px 30px rgba(65, 62, 203, 0.08), 0 2px 8px rgba(0, 0, 0, 0.03) !important;
    padding: 4px 6px 4px 22px !important;
    min-height: 50px !important;
    outline: none !important;
    transition: border-color 0.2s ease, box-shadow 0.2s ease !important;
}

/* Focus: subtle purple glow */
div[data-testid="stChatInput"] > div:focus-within {
    border-color: #413ECB !important;
    box-shadow: 0 0 0 2px rgba(65, 62, 203, 0.15), 0 8px 32px rgba(65, 62, 203, 0.12) !important;
}

/* Clear any BaseWeb wrapper outlines */
div[data-testid="stChatInput"] [data-baseweb="base-input"],
div[data-testid="stChatInput"] [data-baseweb="textarea"] {
    background: transparent !important;
    border: none !important;
    outline: none !important;
    box-shadow: none !important;
}

/* Inner textarea */
div[data-testid="stChatInput"] textarea,
div[data-testid="stChatInputTextArea"] {
    background: transparent !important;
    border: none !important;
    outline: none !important;
    box-shadow: none !important;
    font-size: 0.95rem !important;
    line-height: 1.45 !important;
    color: #0F172A !important;
    min-height: 24px !important;
    max-height: 140px !important;
    padding: 10px 0 !important;
    resize: none !important;
}

div[data-testid="stChatInput"] textarea:focus,
div[data-testid="stChatInputTextArea"]:focus {
    outline: none !important;
    box-shadow: none !important;
    border: none !important;
}

div[data-testid="stChatInput"] textarea::placeholder {
    color: #9CA3AF !important;
    font-size: 0.94rem !important;
}

/* Circular Royal Purple Send button */
button[data-testid="stChatInputSubmitButton"] {
    width: 38px !important;
    height: 38px !important;
    border-radius: 50% !important;
    background: #413ECB !important;
    color: #FFFFFF !important;
    border: none !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    transition: all 0.15s ease !important;
    margin-right: 2px !important;
    box-shadow: 0 2px 6px rgba(65, 62, 203, 0.25) !important;
}

button[data-testid="stChatInputSubmitButton"]:hover:not(:disabled) {
    background: #3532B0 !important;
    transform: scale(1.05) !important;
    box-shadow: 0 4px 12px rgba(65, 62, 203, 0.35) !important;
}

button[data-testid="stChatInputSubmitButton"]:disabled {
    background: #EDE9FE !important;
    color: #A5B4FC !important;
    cursor: default !important;
    transform: none !important;
    box-shadow: none !important;
}

button[data-testid="stChatInputSubmitButton"] svg {
    width: 18px !important;
    height: 18px !important;
    fill: #FFFFFF !important;
}

/* Hide auto-scroll component iframe */
iframe[title="streamlit.components.v1.html"] {
    display: none !important;
    height: 0 !important;
    width: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
}

/* Pills, KPI and Trace step styles (for developer mode) */
.pill { display:inline-block; padding:2px 10px; margin:2px 4px 2px 0; border-radius:999px;
        font-size:.78rem; font-weight:600; border:1px solid rgba(79,70,229,.35);
        background:rgba(79,70,229,.08); color:#4F46E5; font-family:ui-monospace,monospace; }
.pill.err { border-color:rgba(220,38,38,.35); background:rgba(220,38,38,.08); color:#DC2626; }
.pill.blk { border-color:rgba(217,119,6,.4); background:rgba(217,119,6,.10); color:#D97706; }
.step { border-left: 3px solid rgba(128,128,128,.35); padding: 6px 0 6px 12px; margin: 0 0 6px 4px; }
.step.ok { border-left-color: #059669; }
.step.error { border-left-color: #DC2626; }
.step.blocked { border-left-color: #D97706; }
.step.info { border-left-color: #4F46E5; }
.step .t { font-weight: 600; font-size: .9rem; }
.step .m { font-size: .75rem; opacity: .65; margin-left: 6px; font-family: ui-monospace, monospace; }
.kpi { border:1px solid rgba(128,128,128,.22); border-radius:12px; padding:10px 14px; }
.kpi .v { font-size:1.25rem; font-weight:650; } .kpi .l { font-size:.75rem; opacity:.65; }
.status-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; }
.small-muted { font-size:.8rem; opacity:.7; }
</style>
"""

ICONS = {
    "mcp.initialize": "🔌", "mcp.tools/list": "🧭", "llm.request": "🧠",
    "llm.tool_selection": "🎯", "tool.call": "📤", "tool.result": "📥",
    "llm.final": "✅", "guardrail.limit": "🛑", "error": "⚠️",
}


def pill(text: str, kind: str = "") -> str:
    return f'<span class="pill {kind}">{html.escape(text)}</span>'


def dot(ok: bool) -> str:
    return f'<span class="status-dot" style="background:{"#059669" if ok else "#DC2626"}"></span>'


def _pretty(text: str, limit: int = 2500) -> tuple[str, str]:
    """Return (content, language) for a tool result; pretty-prints JSON."""
    try:
        return json.dumps(json.loads(text), indent=2)[:limit], "json"
    except (json.JSONDecodeError, TypeError):
        return str(text)[:limit], "markdown"


def render_event(ev: dict[str, Any], container=None, compact: bool = False) -> None:
    """Render one trace event as a timeline step."""
    c = container or st
    kind, status = ev.get("kind", ""), ev.get("status", "ok")
    dur = f"{ev['duration_ms']:.0f} ms" if ev.get("duration_ms") is not None else ""
    c.markdown(
        f'<div class="step {status}"><span>{ICONS.get(kind, "•")}</span> '
        f'<span class="t">{html.escape(ev.get("title", ""))}</span>'
        f'<span class="m">t+{ev.get("t_ms", 0):.0f} ms {dur}</span></div>',
        unsafe_allow_html=True,
    )
    data = ev.get("data", {})
    if compact:
        return
    if kind == "mcp.initialize":
        c.caption(f"Protocol {data.get('protocol_version')} · {data.get('transport')}")
    elif kind == "mcp.tools/list":
        c.markdown(" ".join(pill(t["name"]) for t in data.get("tools", [])), unsafe_allow_html=True)
    elif kind == "llm.tool_selection":
        for call in data.get("tool_calls", []):
            c.markdown(f"**Selected tool:** {pill(call['name'])}", unsafe_allow_html=True)
            c.code(json.dumps(call.get("arguments", {}), indent=2), language="json")
        if data.get("parsed_from_text"):
            c.caption("Tool call recovered from the model's text output.")
    elif kind == "tool.result":
        body, lang = _pretty(data.get("result", ""))
        c.code(body, language=lang)
    elif kind == "llm.final":
        pass
    elif kind in ("error", "guardrail.limit"):
        c.caption(json.dumps(data)[:500])


def render_trace(events: list[dict[str, Any]], container=None) -> None:
    for ev in events:
        render_event(ev, container)


def kpis(result: dict[str, Any], container=None) -> None:
    c = container or st
    cols = c.columns(4)
    vals = [
        (f"{(result.get('latency_ms') or 0) / 1000:.1f}s", "Total latency"),
        (str(len(result.get("tool_calls", []))), "Tool calls"),
        (str(result.get("rounds", 0)), "LLM rounds"),
        (str(result.get("output_tokens", 0)), "Output tokens"),
    ]
    for col, (v, label) in zip(cols, vals):
        col.markdown(f'<div class="kpi"><div class="v">{v}</div><div class="l">{label}</div></div>',
                     unsafe_allow_html=True)


def tool_pills(result: dict[str, Any]) -> str:
    out = []
    for call in result.get("tool_calls", []):
        r = str(call.get("result", "")).lower()
        kind = ("blk" if call.get("is_error") and any(w in r for w in ("not allowed", "denied", "read-only"))
                else "err" if call.get("is_error") else "")
        out.append(pill(call["name"], kind))
    return " → ".join(out) if out else '<span class="small-muted">No tools used</span>'


def jsonrpc_messages(events: list[dict[str, Any]]) -> list[tuple[str, dict]]:
    """Reconstruct the JSON-RPC exchange of a run from its trace (for the Protocol tab)."""
    msgs, rid = [], 0
    for ev in events:
        d = ev.get("data", {})
        if ev["kind"] == "mcp.initialize":
            rid += 1
            msgs.append(("client → server", {"jsonrpc": "2.0", "id": rid, "method": "initialize",
                                             "params": {"protocolVersion": d.get("protocol_version"),
                                                        "clientInfo": {"name": "mcp-campus-client"}}}))
            msgs.append(("server → client", {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": d.get("protocol_version"),
                "serverInfo": {"name": d.get("server_name"), "version": d.get("server_version")},
                "capabilities": d.get("capabilities")}}))
            msgs.append(("client → server", {"jsonrpc": "2.0", "method": "notifications/initialized"}))
        elif ev["kind"] == "mcp.tools/list":
            rid += 1
            msgs.append(("client → server", {"jsonrpc": "2.0", "id": rid, "method": "tools/list"}))
            msgs.append(("server → client", {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
                {"name": t["name"], "description": (t.get("description") or "")[:80] + "…",
                 "inputSchema": t.get("input_schema")} for t in d.get("tools", [])]}}))
        elif ev["kind"] == "tool.call" and ev.get("status") != "error":
            rid += 1
            msgs.append(("client → server", {"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                                             "params": {"name": d.get("name"), "arguments": d.get("arguments")}}))
        elif ev["kind"] == "tool.result":
            msgs.append(("server → client", {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": str(d.get("result", ""))[:300]}],
                "isError": d.get("is_error", False)}}))
    return msgs


def scroll_to_bottom() -> None:
    """Inject a JavaScript snippet to scroll the internal chat container or main viewport to the latest message."""
    import streamlit.components.v1 as components
    components.html(
        """
        <script>
            (function() {
                function scrollChat() {
                    try {
                        const doc = window.parent.document;
                        const targets = [
                            doc.querySelector('div[data-testid="stVerticalBlockBorderWrapper"]:has(.chat-scroll-anchor)'),
                            doc.querySelector('div[data-testid="stVerticalBlockBorderWrapper"]'),
                            doc.querySelector('section.main'),
                            doc.documentElement,
                            doc.body
                        ];
                        for (const el of targets) {
                            if (el && el.scrollHeight > el.clientHeight) {
                                el.scrollTo({
                                    top: el.scrollHeight,
                                    behavior: 'smooth'
                                });
                                break;
                            }
                        }
                    } catch(e) {}
                }
                setTimeout(scrollChat, 40);
                setTimeout(scrollChat, 220);
            })();
        </script>
        """,
        height=0,
        width=0,
    )

