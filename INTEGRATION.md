# INTEGRATION — the FinAll assistant inside the platform repo

## What must be present

The assistant follows one rule: it degrades, it never dies. If one of the files below is missing, the bot keeps
answering. To make that visible, the app checks the lexicons at startup:

- it logs an `ERROR` with the resolved path;
- `GET /health` returns `"status": "degraded"`, lists the component under `"degraded"`, and gives its details
  under `components.lexicons`.

Check `/health` after every deploy. If `status` is not `"ok"`, something below is missing.

| Path | What it is | In git | When it is absent |
|---|---|---|---|
| `data/derja_lexicon.json` | Derja lexicon: Arabizi ↔ Arabic script, words → canonical form, phrases, markers. Read by `assistant/lang/derja.py` (query normalisation and Arabizi transliteration). | Yes (must be) | The bot answers, but Derja words are no longer bridged to their canonical form, so fewer notions are found. Measured: "chnia el 9ardh" no longer reaches the credit notion, because "9ardh" gets there only through this lexicon. Products, the platform recommendation and the demo story are unaffected. `/health`: `degraded: ["derja_lexicon"]`. |
| `data/tunisian_lexicon.json` | Tunisian lexicon (aliases with sources), read by `assistant/lang/tunisian_lexicon.py`. | Yes (must be) | No behaviour changes today: no code path calls it yet (measured, see below). Startup still reports it, because it is part of the language layer and must ship with it. `/health`: `degraded: ["tunisian_lexicon"]`. |
| `data/TUNISIAN_LEXICON_SOURCES.txt` | Where the lexicon entries come from (licences). | Yes | Nothing at runtime; the attribution is lost. |
| `data/cache/` | The LIVE snapshot of the platform API: reference values, micro-insurance products, the agencies of the demo governorates, the demo profiles' recommendations, and the learned activity → segment table. It is written by the app at startup, and on every successful call, while the platform answers. | **No.** It is machine-local, written at runtime and git-ignored. | Nothing breaks while the platform answers. While the platform is unreachable, the app reads `data/seed/` instead (next row). The folder must be writable by the app. |
| `data/seed/` | The demo's offline SEED: the same files as `data/cache/`, captured on purpose while the platform was up, promoted with `python -m assistant.finall.promote_seed`, and committed. It is read after the live cache (the cache wins on the same key, because it is fresher), and its learned table is merged under the live one. The running app never writes it. | **Yes**, on purpose (`*.tmp` ignored). | If it is empty and the live cache is empty (a fresh clone), a product question while the platform is unreachable gets "the platform cannot be reached, I have no local copy" plus the offer to explain a notion: no product, no crash. If it is filled, the same question gets the platform's captured answer, marked « copie locale du <date of capture> ». `/health` → `finall_api.snapshot.per_tool` gives, per tool, how many entries come from the cache and how many from the seed, with the oldest date of each. |

How the measurements were made: the full test suite was run once with each lexicon path pointing to a file that does
not exist.

- **Without the Derja lexicon**, the only behavioural test that failed was the "9ardh" notion bridge. The other
  failures were the presence checks and the health checks, which are supposed to fail in that case.
- **Without the Tunisian lexicon**, only the presence checks and the health checks failed.

`assistant/tests/test_lexicons.py` also checks that both lexicons are tracked by git, so a clone without them fails
the tests.

### Capturing the offline seed (one manual step)

On the machine where the platform runs, with Django up, from the root of this repo:

    python capture_seed.py
    git add data/seed/ && git commit -m "Offline seed captured from the platform"

The same thing through the running assistant instead:

1. Start the platform (Django) and then the assistant. The startup preload fetches the demo profiles × governorates ×
   8 categories, with and without the micro filter, plus the agencies and the reference values.
2. Optionally rehearse the demo conversation once, so its exact calls are in the cache too.
3. Run `python -m assistant.finall.promote_seed`. It prints every file it adds or replaces in `data/seed/`.
4. Commit `data/seed/`.
5. Check `/health`: `finall_api.snapshot.per_tool` should show `seed` > 0 for `recommend_segment` and
   `find_agencies`.


## Before the pitch: the preflight

`python check_providers.py --preflight` checks everything above and the demo-day settings, without calling any model
and without sending any text anywhere:

| Row | FAIL when | WARN / SKIP |
|---|---|---|
| `LLM_MODE` | it is `test` (the model layers are not loaded) | — |
| `FORCE_PROVIDER` | it is set (the chain is pinned to one provider) | — |
| `SECURE_MODE` | — | WARN when on: no Groq, no Claude, no edge-tts |
| `groq` / `claude` | — | shows the key count and the pitch key; SKIP in test mode |
| `ollama` | the configured model is not served, or Ollama does not answer | SKIP when no model is configured |
| lexicons | a lexicon is missing, empty or not tracked by git | — |
| `seed` | `data/seed/` has no `recommend_segment` entry (`python capture_seed.py`) | — |
| `edge-tts` | — | WARN when unreachable (the browser voice takes over); SKIP in secure mode |
| `port 8765` | the port is taken by another program | PASS when the assistant itself is already there |

The assistant listens on `API_PORT` (8765 by default) and `API_HOST`; start it with `python -m assistant`.
