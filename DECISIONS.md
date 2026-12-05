# DECISIONS (append only, one dated line each)

- 2026-12-05 — Architecture frozen in SPEC.md: code decides, the model only phrases; no model tool calling. Reason: same answer across 3 models, and a no-model template path.
- 2026-12-05 — Groq free key for all testing, Claude paid key only in Phase 7. Reason: cost control; in test mode the Claude key is not loaded.
- 2026-12-05 — Reuse Dalila's Derja modules by copy into assistant/lang/ with logic untouched (imports/paths only). Reason: they work; no time to rewrite.
- 2026-12-05 — Added langdetect==1.0.9 to requirements. Reason: lang/language.py imports it lazily and silently returns ('und', 0.0) without it, killing fr/en separation.
- 2026-12-05 — data/ is git-ignored; TUNISIAN_LEXICON_SOURCES.txt tracked at repo root (and also kept next to the lexicon in data/). Reason: two lexicons with different licenses, keep both out of git history while preserving CC BY-SA attribution.
- 2026-12-05 — Added TUNISIAN_LEXICON_PATH setting. Reason: lang/tunisian_lexicon.py hardcodes a resources/ path that does not exist in this layout.
- 2026-12-05 — advice_requested extracted into new assistant/lang/advice.py (Phase 1) instead of copying discovery.py. Reason: only 3 regexes + 1 function needed; our own finance discovery is written in Phase 3.
- 2026-12-05 — Phase 0 smoke test assistant/tests/test_scaffold.py (file presence only). Reason: every phase must end with a passing pytest run; pytest with no tests exits 5.
- 2026-12-05 — .env.example/.env carry the non-secret defaults (DAILY_TOKEN_BUDGET=200000); only keys and user-chosen models are empty. Reason: user corrected the earlier "all values empty" instruction.
- 2026-12-05 — git core.autocrlf=input (repo-local). Reason: CRLF churn would make phase diffs unreadable.
- 2026-12-05 — All paths in START_HERE.md/STATE.md are absolute; every command starts with Set-Location to the project root. Reason: the agent session's default folder is another project's git repo.
- 2026-12-05 — Kept Python 3.14.7 (system default). Reason: all requirements, including uvicorn[standard], installed as wheels without a compiler.
- 2026-12-05 — assistant/settings.py copies Dalila's config.py shape: PROJECT_ROOT = parent.parent, absolute env_file, each path a property (absolute as-is, else PROJECT_ROOT / path). Reason: a relative env_file works under pytest from the root and silently breaks under uvicorn from elsewhere.
- 2026-12-05 — A before-validator maps "" to the field default for LLM_MODE, SECURE_MODE, DERJA_LEXICON_PATH, TUNISIAN_LEXICON_PATH only. Reason: pydantic-settings treats `KEY=` as a supplied "", and Path("") would resolve to the project root; keys/models/FORCE_PROVIDER stay legitimately empty.
- 2026-12-05 — language.py docstring line 8 reworded (backend.config.LANGUAGE_REGISTRY → "Dalila's LANGUAGE_REGISTRY (not carried over)"). Reason: comment only, so `grep -rn "backend\." assistant/` is a clean zero-hit check.
