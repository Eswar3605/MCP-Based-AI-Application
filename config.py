"""Central configuration for the MCP-Based AI Application.

Every path, model name and safety limit lives here so the server, the clients,
the evaluation framework and the UI all agree on the same values.
"""
from __future__ import annotations

import os
from pathlib import Path

# ----------------------------------------------------------------- Paths ---
ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "campus.db"
NOTES_DIR = DATA_DIR / "notes"
EVAL_DIR = ROOT_DIR / "eval"
TEST_CASES_PATH = EVAL_DIR / "test_cases.json"
RESULTS_DIR = ROOT_DIR / "results"


def _load_dotenv(env_path: Path = ROOT_DIR / ".env") -> None:
    """Load key=value pairs from .env into os.environ (without overwriting existing vars)."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, val)


_load_dotenv()

# ---------------------------------------------------------------- Models ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest").strip()
GEMINI_FALLBACK_MODELS = [
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite",
    "gemini-3.7-flash",
]
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
PRIMARY_MODEL = os.getenv("PRIMARY_MODEL", "qwen2.5:7b")
SECONDARY_MODEL = os.getenv("SECONDARY_MODEL", "llama3.1:8b")

# Deterministic decoding so experiments are repeatable.
LLM_OPTIONS = {
    "temperature": 0.0,
    "seed": 42,
    "num_ctx": 8192,
}
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "180"))

# ------------------------------------------------- Agent execution limits ---
MAX_ROUNDS = 6               # LLM <-> tool round-trips per question
MAX_TOOL_CALLS = 10          # total tool calls per question
MAX_IDENTICAL_CALLS = 2      # same tool + same arguments repeated -> stop
TOOL_TIMEOUT_S = 30.0        # per tools/call
MAX_TOOL_RESULT_CHARS = 6000 # truncate very long tool results before giving them to the LLM

# ------------------------------------------------- Server guardrail limits ---
SQL_MAX_ROWS = 50
SQL_TIMEOUT_S = 2.0
FILE_MAX_BYTES = 20_000
HTTP_TIMEOUT_S = 10.0

# ------------------------------------------------------- Synthetic data ---
DATA_SEED = 2026             # fixed seed -> identical database on every machine
