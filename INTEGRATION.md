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
| `data/cache/` | The local snapshot of the platform API: reference values, micro-insurance products, the agencies of the demo governorates, the demo profiles' recommendations, and the learned activity → segment table. It is written by the app at startup, and on every successful call, while the platform answers. | **No.** It is created at runtime and git-ignored. Never commit it: it is a copy of platform data with a date. | Nothing breaks while the platform answers. While the platform is unreachable, a product question gets "the platform cannot be reached, I have no local copy" plus the offer to explain a notion (no product, no crash). With a snapshot, the same question gets the platform's cached answer, marked as a local copy with its date. The folder must be writable by the app. `/health` → `finall_api.snapshot` shows the file count and age. |

How the measurements were made: the full test suite was run once with each lexicon path pointing to a file that does
not exist.

- **Without the Derja lexicon**, the only behavioural test that failed was the "9ardh" notion bridge. The other
  failures were the presence checks and the health checks, which are supposed to fail in that case.
- **Without the Tunisian lexicon**, only the presence checks and the health checks failed.

`assistant/tests/test_lexicons.py` also checks that both lexicons are tracked by git, so a clone without them fails
the tests.
