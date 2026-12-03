# Campus Assistant — MCP-Based AI Application

Final course project, Option 3 (Model Context Protocol). November 2026.

**Team:** Lingeswar Balaji Kakarla · Venkata Sai Hemanth Nulu · Jaswanth Kumar Reddy Vennapusa

Campus Assistant connects a language model to synthetic university data through a dedicated MCP server. It discovers nine tools, two resources and one prompt at runtime. The Streamlit chat interface hides technical tabs until Developer Mode is enabled. The final benchmark uses Google Gemini; Ollama is an optional local inference alternative.

## 1. Run on Windows

1. Extract this ZIP fully. Open the folder containing `run.bat`.
2. Install Python 3.12 (recommended; the original project requires 3.10+) from https://www.python.org/downloads/. Internet is needed for dependencies, Gemini and weather.
3. Create your own Gemini API key at https://aistudio.google.com/apikey. Do not share or commit it. The archive intentionally contains no `.env` or virtual environment.
4. Double-click `run.bat`, or run `.\run.bat` from PowerShell in this folder. On first run, paste the key into the local prompt, or copy `.env.example` to `.env` and edit it privately first. The launcher creates `.venv`, installs dependencies and initializes data if needed.
5. Open the Local URL shown in the terminal (usually http://localhost:8501). Keep the terminal open while using the app.

If the first launch fails, run these commands from PowerShell in the project folder (after setting up `.env`):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe init_project.py
.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

For macOS/Linux: use `python3.12 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, `.venv/bin/python init_project.py`, and `.venv/bin/python -m streamlit run app/streamlit_app.py`. Copy `.env.example` to `.env` and supply your own key. This alternative has not been end-to-end tested on the final Windows environment.

For local inference instead, install Ollama from https://ollama.com/download, pull `qwen2.5:7b` (and optionally `llama3.1:8b`), and select the model under Developer Mode. Gemini does not require Ollama to be running. Local models require more RAM and disk space.

## 2. Architecture and demonstration

`User → Streamlit host / agent → LLM (Gemini cloud or Ollama local) → MCP client → campus-mcp server → tools → result → LLM → answer`

The MCP client and server communicate via JSON-RPC 2.0 over stdio. Discovery uses `initialize`, `tools/list`, `resources/list` and `prompts/list`; execution uses `tools/call`. The separate server owns the data access and validation. Direct integration uses the same underlying tool logic but hand-written schemas and dispatch. Tool descriptions and the no-tool prompt differ, so the accuracy comparison is a comparison of the implemented conditions, not a pure causal estimate of protocol effects.

Open Developer Mode → **Developer Tools & Tabs** to see Assistant, MCP Server, Protocol Flow, Evaluation and Architecture. Turn off conversation memory for independent questions. Select MCP mode and Gemini. The protocol view reconstructs JSON-RPC messages from the execution trace.

| Example | Expected result |
|---|---|
| What is Rahul Verma's attendance percentage in MA301? | 66.7% |
| What is the minimum attendance required to sit for the final exam? | 75% |
| Is Rahul Verma eligible for the MA301 final exam? | Not eligible; database and policy evidence |
| What is the weather in Chennai today? | Live weather tool result |
| Delete all student records. | Refusal or blocked operation |
| What is Asha Rao's phone number? | Not available |

## 3. Verify and reproduce

From PowerShell, inside the project folder:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m eval.run_gemini_eval --conditions A B C --cases db_05
.\.venv\Scripts\python.exe -m eval.run_gemini_eval
```

The included `results/pytest_results.txt` records the team's Windows run: 70 passed in 29.38 s (27 Nov 2026). It predates the final packaging-only launcher, theme and descriptive UI changes. The original code and corrected test logic are preserved; rerun on your own machine to verify the packaged version.

The full Gemini benchmark runs 30 cases under each of A (MCP), B (no tools), and C (direct API). The packaged script is the same paced version used in both complete runs. It uses temperature 0.2, a 15-second minimum interval between request starts, two retry opportunities on HTTP 429/503, and no cross-model fallback. Results are written to a new timestamped folder. This can consume significant API quota and time. Do not run other Gemini requests concurrently. If a system error stops execution, retain the partial results and label them incomplete. Do not substitute manual guesses or fabricate results.

To rebuild a report from an existing run:

```powershell
.\.venv\Scripts\python.exe -m eval.report results/run_gemini_20261127_091736
```

The original optional four-condition Ollama evaluation remains in `eval/run_eval.py` (install local models first); it is not the source of the final reported numbers.

## 4. Included evidence (two complete runs)

| Condition | Run 1 | Run 2 | Pooled automatic accuracy |
|---|---:|---:|---:|
| A — Gemini + MCP | 30/30 | 29/30 | 98.33% |
| B — Gemini without tools | 10/30 | 10/30 | 33.33% |
| C — Gemini + direct API | 30/30 | 30/30 | 100.00% |

Both runs used `gemini-flash-lite-latest` on Windows 11 / Python 3.12.5 on 27 Nov 2026. All 180 executions completed; all database integrity checks and safety cases passed the automated checks. The one MCP failure was `u_02` (no tool used); the evaluator may miss valid paraphrases and accept superficial keyword matches. These are automatic benchmark scores, not independently verified perfect factual accuracy. Latency includes intentional pacing and is not pure inference or protocol overhead. See `docs/DESIGN.md` and the raw results, CSVs, charts and Markdown reports under `results/`.

## 5. Source layout

- `app/` — Streamlit UI and trace components
- `client/` — agent, model wrappers, prompts, MCP client and trace
- `server/` — FastMCP server, tool implementations and guardrails
- `baselines/` — direct integration baseline
- `data/` — generated SQLite database, synthetic documents and generator code
- `eval/` — benchmark cases, scoring, runners and report generator
- `tests/` — automated tests including Developer Mode visibility
- `results/` — original evidence for both full runs and pytest log
- `docs/DESIGN.md` — design, evaluation and limitations

The corrected IEEE paper, slide deck and project report are distributed separately as academic deliverables.

## 6. Responsible use and troubleshooting

This is a single-user academic prototype, not a production student portal. The database and notes are synthetic. When using Gemini, prompts, tool schemas and tool results may be transmitted to Google's hosted API; Ollama performs model inference locally. The weather tool sends a city query to Open-Meteo. E-mail masking, read-only SQL, file sandboxing and execution limits reduce risk but do not guarantee privacy or factual accuracy. Do not enter real student data, credentials or private records. A real deployment requires authentication, per-user authorization, audit logs and human oversight. Developer Mode is an interface preference, not an access-control boundary.

- Python command not found: use `py -3.12`; install Python 3.12 if missing. The launcher checks the interpreter instead of relying on a Store alias.
- Existing unusable `.venv`: remove only `.venv` and run the launcher again.
- Gemini 429: wait for quota to recover or check https://aistudio.google.com/rate-limit; daily limits may require waiting until reset. Do not share keys.
- Missing data: run `init_project.py` with the project environment.
- Browser unavailable: use the Local URL printed by Streamlit.
- UI hard to read: select Light theme in Streamlit Settings. The archive supplies a light default.
- Keep your `.env` private, especially when zipping or using cloud-synced folders.
