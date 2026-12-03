# Final package notes

- Original project source preserved except the previously verified UI test, descriptive developer UI labels, launcher robustness and default light theme.
- Gemini runner copied from the paced script used for both complete benchmark runs. Original Ollama runner preserved.
- The original evaluation files and pytest log are copied byte-for-byte from the team's uploaded evidence archive. They describe the pre-packaging application; no new test result is claimed for this package.
- Old draft IEEE paper removed from source archive to prevent accidental submission; use the separately corrected academic files.
- `.env`, `.venv`, bytecode and test caches are excluded. Use a new API key; revoke earlier exposed keys. The included `.env.example` contains only a placeholder.
- Dependency ranges are retained from the original requirements, not an exact lockfile. Python 3.12.5 was used for the reported Windows tests. Re-run pytest after installing dependencies.
- The final archive was checked for readable ZIP entries, Python syntax and completeness of the two evidence sets. The Windows launcher and live Gemini requests have not been executed in the packaging environment.
