"""Thin wrappers around local Ollama and Google Gemini models with native tool calling."""
from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import ollama

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import (GEMINI_API_BASE, GEMINI_API_KEY, GEMINI_FALLBACK_MODELS,  # noqa: E402
                    GEMINI_MODEL, LLM_OPTIONS, LLM_TIMEOUT_S, OLLAMA_HOST)


@dataclass
class ToolCallRequest:
    name: str
    arguments: dict[str, Any]
    call_id: str | None = None


@dataclass
class LLMReply:
    content: str
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    output_tokens: int = 0
    parsed_from_text: bool = False  # tool call recovered from plain-text JSON
    raw_parts: list[dict[str, Any]] = field(default_factory=list)


class LLMError(RuntimeError):
    pass


def _coerce_args(args: Any) -> dict[str, Any]:
    if isinstance(args, dict):
        return args
    if isinstance(args, str):
        try:
            val = json.loads(args)
            return val if isinstance(val, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def parse_text_tool_call(content: str, known_tools: set[str]) -> ToolCallRequest | None:
    """Some small models occasionally print a tool call as JSON text instead of using
    the native tool_calls field. Recover it only if it names a real discovered tool."""
    if not content or not known_tools:
        return None
    m = _JSON_BLOCK.search(content.strip().strip("`"))
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    name = obj.get("name") or (obj.get("function") or {}).get("name")
    args = obj.get("arguments", obj.get("parameters", {}))
    if name in known_tools:
        return ToolCallRequest(name, _coerce_args(args))
    return None


class OllamaLLM:
    def __init__(self, model: str, host: str = OLLAMA_HOST, options: dict | None = None,
                 timeout_s: float = LLM_TIMEOUT_S):
        self.model = model
        self.options = {**LLM_OPTIONS, **(options or {})}
        self.client = ollama.AsyncClient(host=host, timeout=timeout_s)

    async def chat(self, messages: list[dict], tools: list[dict] | None = None) -> LLMReply:
        t0 = time.perf_counter()
        clean_messages = [{k: v for k, v in m.items() if not k.startswith("_") and k != "tool_call_id"}
                          for m in messages]
        try:
            resp = await self.client.chat(model=self.model, messages=clean_messages,
                                          tools=tools or None, options=self.options)
        except ollama.ResponseError as exc:
            raise LLMError(f"Ollama error for model '{self.model}': {exc.error}") from exc
        except Exception as exc:  # connection refused, timeout ...
            raise LLMError(f"Cannot reach Ollama at {OLLAMA_HOST}: {exc}. "
                           "Is `ollama serve` running?") from exc
        msg = resp.message
        calls = [ToolCallRequest(tc.function.name, _coerce_args(tc.function.arguments))
                 for tc in (msg.tool_calls or [])]
        reply = LLMReply(content=msg.content or "", tool_calls=calls,
                         latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                         prompt_tokens=resp.prompt_eval_count or 0,
                         output_tokens=resp.eval_count or 0)
        if not calls and tools:
            known = {t["function"]["name"] for t in tools}
            recovered = parse_text_tool_call(reply.content, known)
            if recovered:
                reply.tool_calls, reply.parsed_from_text, reply.content = [recovered], True, ""
        return reply


def _clean_gemini_schema(schema: Any) -> dict[str, Any]:
    """Convert standard JSON Schema (from MCP/Pydantic) to Gemini's OpenAPI subset."""
    if not isinstance(schema, dict):
        return {"type": "string"}

    # Handle Optional[T] represented as anyOf: [{type: T}, {type: null}]
    if "anyOf" in schema and isinstance(schema["anyOf"], list):
        non_null = [s for s in schema["anyOf"] if isinstance(s, dict) and s.get("type") != "null"]
        chosen = _clean_gemini_schema(non_null[0]) if non_null else {"type": "string"}
        if "description" in schema and "description" not in chosen:
            chosen["description"] = schema["description"]
        return chosen

    out: dict[str, Any] = {}
    if "type" in schema:
        t = schema["type"]
        if isinstance(t, list):
            t = next((x for x in t if x != "null"), "string")
        out["type"] = t
    if "description" in schema:
        out["description"] = schema["description"]
    if "enum" in schema and isinstance(schema["enum"], list):
        out["enum"] = schema["enum"]
    if "properties" in schema and isinstance(schema["properties"], dict):
        out["properties"] = {k: _clean_gemini_schema(v) for k, v in schema["properties"].items()}
        out.setdefault("type", "object")
    if "required" in schema and isinstance(schema["required"], list):
        out["required"] = schema["required"]
    if "items" in schema:
        out["items"] = _clean_gemini_schema(schema["items"])
        out.setdefault("type", "array")
    return out or {"type": "object", "properties": {}}


def _build_gemini_payload(messages: list[dict], tools: list[dict] | None) -> dict[str, Any]:
    system_texts: list[str] = []
    contents: list[dict[str, Any]] = []

    for msg in messages:
        role = msg.get("role")
        if role == "system":
            if msg.get("content"):
                system_texts.append(str(msg["content"]))
        elif role == "user":
            part = {"text": str(msg.get("content", ""))}
            if contents and contents[-1]["role"] == "user":
                contents[-1]["parts"].append(part)
            else:
                contents.append({"role": "user", "parts": [part]})
        elif role == "assistant":
            raw_parts = msg.get("_gemini_parts")
            if raw_parts:
                parts = list(raw_parts)
            else:
                parts = []
                if msg.get("content"):
                    parts.append({"text": str(msg["content"])})
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function", tc)
                    fc_obj: dict[str, Any] = {
                        "name": fn["name"],
                        "args": _coerce_args(fn.get("arguments", {})),
                    }
                    if tc.get("id"):
                        fc_obj["id"] = tc["id"]
                    parts.append({"functionCall": fc_obj})
            if parts:
                contents.append({"role": "model", "parts": parts})
        elif role == "tool":
            fr_obj: dict[str, Any] = {
                "name": msg.get("tool_name", "tool"),
                "response": {"result": str(msg.get("content", ""))},
            }
            if msg.get("tool_call_id"):
                fr_obj["id"] = msg["tool_call_id"]
            part = {"functionResponse": fr_obj}
            if contents and contents[-1]["role"] == "user":
                contents[-1]["parts"].append(part)
            else:
                contents.append({"role": "user", "parts": [part]})

    payload: dict[str, Any] = {
        "contents": contents,
        "generationConfig": {"temperature": 0.2},
    }
    if system_texts:
        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_texts)}]}
    if tools:
        decls = []
        for t in tools:
            fn = t.get("function", t)
            decl: dict[str, Any] = {
                "name": fn["name"],
                "description": fn.get("description", ""),
            }
            params = _clean_gemini_schema(fn.get("parameters") or {"type": "object", "properties": {}})
            decl["parameters"] = params
            decls.append(decl)
        payload["tools"] = [{"functionDeclarations": decls}]
    return payload


class GeminiLLM:
    """Async Google Gemini REST client with native function calling & automatic fallback."""

    def __init__(self, model: str = GEMINI_MODEL, api_key: str = GEMINI_API_KEY,
                 timeout_s: float = 45.0):
        self.model = model
        self.api_key = api_key or GEMINI_API_KEY
        self.timeout_s = timeout_s

    def _candidate_models(self) -> list[str]:
        ordered = [self.model]
        for m in GEMINI_FALLBACK_MODELS:
            if m not in ordered:
                ordered.append(m)
        return ordered

    async def chat(self, messages: list[dict], tools: list[dict] | None = None) -> LLMReply:
        if not self.api_key:
            raise LLMError("GEMINI_API_KEY is not set. Add it to your .env file.")

        payload = _build_gemini_payload(messages, tools)
        t0 = time.perf_counter()
        last_error = ""

        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            for model_name in self._candidate_models():
                url = f"{GEMINI_API_BASE}/{model_name}:generateContent"
                try:
                    resp = await client.post(url, params={"key": self.api_key}, json=payload)
                except httpx.TimeoutException:
                    last_error = f"Gemini model '{model_name}' timed out."
                    continue
                except Exception as exc:
                    raise LLMError(f"Cannot reach Gemini API: {exc}") from exc

                if resp.status_code in (429, 503):
                    last_error = f"Gemini model '{model_name}' temporarily unavailable (HTTP {resp.status_code})."
                    continue
                if resp.status_code != 200:
                    try:
                        err_msg = resp.json().get("error", {}).get("message", resp.text[:300])
                    except Exception:
                        err_msg = resp.text[:300]
                    raise LLMError(f"Gemini API error ({resp.status_code}) for '{model_name}': {err_msg}")

                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    raise LLMError("Gemini returned no candidates.")
                raw_parts = (candidates[0].get("content") or {}).get("parts") or []
                text_chunks: list[str] = []
                calls: list[ToolCallRequest] = []
                for part in raw_parts:
                    if "functionCall" in part:
                        fc = part["functionCall"]
                        calls.append(ToolCallRequest(
                            name=fc["name"],
                            arguments=_coerce_args(fc.get("args", {})),
                            call_id=fc.get("id"),
                        ))
                    elif "text" in part and not part.get("thought"):
                        text_chunks.append(part["text"])

                usage = data.get("usageMetadata") or {}
                reply = LLMReply(
                    content="".join(text_chunks),
                    tool_calls=calls,
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                    prompt_tokens=usage.get("promptTokenCount") or 0,
                    output_tokens=usage.get("candidatesTokenCount") or 0,
                    raw_parts=raw_parts,
                )
                if not calls and tools:
                    known = {t["function"]["name"] for t in tools}
                    recovered = parse_text_tool_call(reply.content, known)
                    if recovered:
                        reply.tool_calls, reply.parsed_from_text, reply.content = [recovered], True, ""
                return reply

        raise LLMError(last_error or "All Gemini models failed to respond.")


def create_llm(model: str) -> Any:
    """Create the right LLM wrapper based on model name ('gemini*' -> GeminiLLM, else OllamaLLM)."""
    if model.lower().startswith("gemini"):
        return GeminiLLM(model=model)
    return OllamaLLM(model=model)


async def check_gemini(api_key: str = GEMINI_API_KEY) -> dict[str, Any]:
    """Return {'ok': bool, 'models': [...], 'error': str|None} for the UI status panel."""
    key = api_key or GEMINI_API_KEY
    if not key:
        return {"ok": False, "models": [], "error": "GEMINI_API_KEY not configured"}
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(GEMINI_API_BASE, params={"key": key})
        if resp.status_code == 200:
            return {"ok": True, "models": list(GEMINI_FALLBACK_MODELS), "error": None}
        return {"ok": False, "models": [], "error": f"HTTP {resp.status_code}: {resp.text[:160]}"}
    except Exception as exc:
        return {"ok": False, "models": [], "error": str(exc)}


async def check_ollama(host: str = OLLAMA_HOST) -> dict[str, Any]:
    """Return {'ok': bool, 'models': [...], 'error': str|None} for the UI status panel."""
    try:
        client = ollama.AsyncClient(host=host, timeout=5)
        res = await client.list()
        return {"ok": True, "models": sorted(m.model for m in res.models), "error": None}
    except Exception as exc:
        return {"ok": False, "models": [], "error": str(exc)}
