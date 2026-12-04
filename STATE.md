# STATE — live progress

Last updated: 2026-12-05, end of Phase 0.

## Current phase

**Phase 0 — DONE.** Next: **Phase 1** (not started).

## Finished and how it was verified

Phase 0 — scaffolding:
- Folder tree from SPEC.md created; empty `__init__.py` in `assistant/` and in `providers/`, `knowledge/`, `guard/`, `lang/`, `tests/`. `prompts/`, `frontend/` empty (`.gitkeep`).
- Copied, unmodified, from `D:\dev\hackatons\agentic_ai_AFI` (source is read-only, never modify it):
  - `backend/services/{quantities,derja,language,tunisian_lexicon,conversation_intents}.py` → `assistant/lang/`
  - `backend/services/runtime.py` → `assistant/runtime.py`
  - `backend/services/{egress,learning,router,discovery}.py` → `reference/`
  - `data/derja_lexicon.json`, `backend/resources/tunisian_lexicon.json`, `backend/resources/TUNISIAN_LEXICON_SOURCES.txt` → `data/`
  - `TUNISIAN_LEXICON_SOURCES.txt` also copied to repo root (tracked; `data/` is git-ignored).
- `.env.example` (all values empty), `.env` (copy of it), `.gitignore`, `requirements.txt`.
- `.venv` created with Python 3.14.7; `pip install -r requirements.txt` succeeded fully (uvicorn[standard] included, no fallback needed).
- Verified: `langdetect` in the venv detects `fr` and `en` correctly; `pytest -q` → 2 passed (`assistant/tests/test_scaffold.py`, file-presence check).
- git repo initialised on `main`, one commit.

## Next phase: Phase 1 — make assistant/lang/ import and run under the new paths

Work (fix imports and file paths only, never logic — ask the user before any logic change):
1. Write `assistant/settings.py` (pydantic-settings, reads `.env`) with at least `derja_lexicon_file` (default `data/derja_lexicon.json`) and `tunisian_lexicon_file` (default `data/tunisian_lexicon.json`), resolved relative to the repo root. Empty `.env` values must fall back to defaults.
2. `lang/derja.py`: repoint its settings import so `settings.derja_lexicon_file` comes from `assistant.settings`.
3. `lang/tunisian_lexicon.py`: line 12 hardcodes `PATH = Path(__file__).resolve().parents[1] / 'resources/tunisian_lexicon.json'` (→ nonexistent `assistant/resources/`). Repoint to `settings.tunisian_lexicon_file`.
4. `lang/language.py` and `lang/tunisian_lexicon.py`: change only their derja import path.
5. Create `assistant/lang/advice.py` containing exactly `advice_requested` plus its three module-level regexes `_ADVICE_PHRASE_RE`, `_ADVICE_ARABIC_RE`, `_ADVICE_TOKEN_RE`, copied from `reference/discovery.py`. Nothing else from discovery.py. Then change the lazy import at `lang/conversation_intents.py` line 145 to point at `assistant.lang.advice`.
6. `quantities.py` and `runtime.py`: pure stdlib, zero internal imports — touch nothing.

**Acceptance test (Phase 1):** a new `assistant/tests/test_lang.py`, and `.\.venv\Scripts\python.exe -m pytest -q` all green, with:
- every module in `assistant/lang/` imports (`import assistant.lang.X` for all 6 modules incl. advice);
- the language detector returns exactly `'fr'` for a French sentence and exactly `'en'` for an English sentence — **assert equality, never just "returned something"**, and never `'und'` (that is the silent-failure signature of a missing langdetect);
- a Derja Arabic-script sentence and an Arabizi sentence are each detected as Derja/Arabizi (use whatever labels language.py actually returns — read it first);
- the Tunisian lexicon loads from `data/` (non-empty), and the Derja lexicon loads from `data/`;
- `advice_requested` returns True on an advice-seeking phrase and False on a neutral one.

## Commands

    # from D:\Hackathon\Hackathon 3 FinAll
    .\.venv\Scripts\Activate.ps1              # or call .\.venv\Scripts\python.exe directly
    .\.venv\Scripts\python.exe -m pytest -q   # tests
    # app (from Phase 3 on, assistant/api.py does not exist yet):
    .\.venv\Scripts\python.exe -m uvicorn assistant.api:app --reload --port 8000

## Files touched so far

- `START_HERE.md`, `SPEC.md`, `STATE.md`, `DECISIONS.md`
- `.env.example`, `.env` (never read/commit), `.gitignore`, `requirements.txt`, `TUNISIAN_LEXICON_SOURCES.txt`
- `assistant/__init__.py`, `assistant/{providers,knowledge,guard,lang,tests}/__init__.py`, `assistant/prompts/.gitkeep`, `frontend/.gitkeep`
- `assistant/runtime.py`, `assistant/lang/{quantities,derja,language,tunisian_lexicon,conversation_intents}.py` (copied, untouched)
- `reference/{egress,learning,router,discovery}.py` (copied, untouched)
- `data/{derja_lexicon.json,tunisian_lexicon.json,TUNISIAN_LEXICON_SOURCES.txt}` (copied, git-ignored)
- `assistant/tests/test_scaffold.py`

## Open questions for the user

- Fill in `.env` yourself (agent never reads it). For testing, the two values needed are `GROQ_API_KEY` and `GROQ_MODEL`. Everything else falls back to SPEC defaults (Phase 1 settings.py). `OLLAMA_MODEL` will be needed in Phase 5; `ANTHROPIC_API_KEY` only in Phase 7.

## Known issues / traps (read before touching code)

Verified against the Dalila source:
- `lang/conversation_intents.py` lazily imports `advice_requested` from `backend.services.discovery` (line 145). Fix: Phase 1 step 5 above (new `lang/advice.py`, 3 regexes + 1 function only).
- `lang/derja.py` reads its lexicon via `settings.derja_lexicon_file` → repoint at `assistant.settings` / `data/`.
- `lang/tunisian_lexicon.py` line 12 hardcodes `parents[1] / 'resources/tunisian_lexicon.json'` → must use `settings.tunisian_lexicon_file` (`TUNISIAN_LEXICON_PATH`).
- `lang/language.py` line 31 lazily imports `langdetect.detector_factory` inside `try/except Exception` returning `('und', 0.0)`. Missing package = silent degradation, not a crash. langdetect==1.0.9 is in requirements and verified working; Phase 1 tests must assert exact `'fr'`/`'en'`.
- `quantities.py` and `runtime.py`: pure stdlib, zero internal imports — copy untouched, no fixes needed. `derja.py` and `tunisian_lexicon.py` are the only modules needing a settings path; `language.py` and `tunisian_lexicon.py` need only their derja import path changed.
- `reference/egress.py` depends on `anonymize_text` from `learning.py`, which drags in the database and ontology. In Phase 5, extract only `anonymize_text` and its regexes into `guard/pii.py`. Never import from `reference/`.
- Dalila's frontend `ChatPanel.jsx` is tied to voice, accessibility and app-state code. Phase 8 writes a fresh small chat instead.
- `data/` is git-ignored: a fresh clone has no lexicons; copy them again from the Dalila source paths above. `test_scaffold.py` will fail loudly if they are missing.

Notes for later phases:
- The AFI curated lexicon (`data/derja_lexicon.json`) is industrial-land vocabulary (terrain, lot, zone, hypothèque). We reuse only the domain-neutral machinery: elongation collapse, Arabizi variants, protected spans, quantity parsing. Finance terms (crédit, prime, épargne, garant, taux, wallet, nano-crédit) are absent. In Phase 2, add them in a separate project lexicon file. **Never edit the AFI lexicon.**
- `data/tunisian_lexicon.json` is CC BY-SA 4.0 (adapted from Derja.Ninja); `TUNISIAN_LEXICON_SOURCES.txt` must stay next to it.
- Python 3.14 contingency (not triggered): if a wheel fails for uvicorn[standard], fall back to plain uvicorn and record it here. Do not hunt for compiler toolchains.
