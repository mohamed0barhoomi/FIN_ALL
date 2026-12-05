# FinAll — chatbot API contract (for Yassine)

All example responses below are **real**, captured from the running backend on 5 December 2026. Long lists are shortened and marked with "…"; nothing else is edited.

## 0. Who owns what (confirmed)

| Part | Owner |
| --- | --- |
| Data collection, MariaDB, Django backend, REST API + chatbot tools API, website (React, FR + Derja) | **Mohamed** |
| Chatbot (LLM, prompts, tool calling, Derja answers, widget content) | **Yassine** |

The handoff document is correct: Mohamed = backend and website, Yassine = chatbot.

## 1. Base URL and auth

- **Base URL:** `http://localhost:8000/api/tools/`. Dev and demo are the same: both run on Mohamed's laptop (`DEMARRER_FINALL.bat` starts the backend on `:8000` and the site on `:5173`).
- **Simplest demo setup:** run the chatbot service on the same laptop and call `localhost:8000` server to server. No CORS setup is needed.
- **If the chatbot runs on another laptop:** Mohamed must start Django on `0.0.0.0:8000` and add his LAN IP to `DJANGO_ALLOWED_HOSTS` in `lloyd-backend/.env`. Then use `http://<mohamed-ip>:8000/api/tools/`. Tell Mohamed before the demo.
- **Auth:** none. Everything is JSON. Texts come back in French.
- **Interactive docs (OpenAPI):** `http://localhost:8000/api/docs/`, section "chatbot (tools)". Raw schema: `http://localhost:8000/api/schema/`.

## 2. Is there a tool-calling surface? Yes: 9 tools

They were built for LLM function calling. The JSON tool definitions (name, description, `input_schema`) are ready to paste, in `docs/CHATBOT_API.md` of the project. **Use them directly; don't rename them.**

| Tool | HTTP | Purpose |
| --- | --- | --- |
| `get_reference_values` | GET `reference-values/` | Accepted codes. Call it first. |
| `search_products` | GET `products/` | Filters: `query`, `category`, `company_id`, `segment`, `microinsurance`, `limit` (1–20, default 5) |
| `get_product` | GET `products/{product_id}/` | Full product |
| `compare_products` | POST `compare/` | `{"product_ids": [2 or 3 ids]}` |
| `recommend_products` | POST `recommend/` | Ranked products with score, reasons and points to check |
| `find_agencies` | GET `agencies/` | By `governorate`, `company_id`, `agency_type`, or nearest to `latitude` + `longitude` |
| `get_company` | GET `companies/{company_id}/` | Company or organisation details |
| `get_or_create_client` | POST `clients/` | Profile by phone. Creating one needs consent. |
| `create_contact_request` | POST `contact-requests/` | Callback request. Consent required; the profile must exist first. |

GET tools take query-string parameters; POST tools take a JSON body.

**Envelope.** Every response is `{"ok": true, "data": …}` or `{"ok": false, "error": {"code": "invalid_input" | "not_found", "message": "…"}}`. Always check `ok` first.

## 3. Exact strings to map intents onto

**Categories** (`category`):
```json
[
  {
    "code": "vehicle",
    "label": "Automobile et véhicules"
  },
  {
    "code": "property",
    "label": "Habitation et biens"
  },
  {
    "code": "health",
    "label": "Santé"
  },
  {
    "code": "life",
    "label": "Vie, épargne et prévoyance"
  },
  {
    "code": "accident",
    "label": "Accidents et protection"
  },
  {
    "code": "agricultural",
    "label": "Agricole"
  },
  {
    "code": "credit-life",
    "label": "Assurance liée à un prêt"
  },
  {
    "code": "other",
    "label": "Autres assurances"
  }
]
```

**Target audience** (`segment`):
```json
[
  {
    "code": "particuliers",
    "label": "Particuliers"
  },
  {
    "code": "professionnels",
    "label": "Professionnels et artisans"
  },
  {
    "code": "entreprises",
    "label": "Entreprises"
  },
  {
    "code": "agriculteurs",
    "label": "Agriculteurs"
  },
  {
    "code": "associations",
    "label": "Associations et corporations"
  }
]
```

**Governorates.** The 24 governorates, exact spelling: Ariana, Béja, Ben Arous, Bizerte, Gabès, Gafsa, Jendouba, Kairouan, Kasserine, Kébili, Le Kef, La Manouba, Mahdia, Médenine, Monastir, Nabeul, Sfax, Sidi Bouzid, Siliana, Sousse, Tataouine, Tozeur, Tunis, Zaghouan. Accents and capitals are tolerated in input (`gabes` works).

**Income frequency** (`income_frequency`): `weekly`, `monthly`, `seasonal`, `irregular`.

**Status** (on every product, agency and company): `verified`, `to verify`, `incomplete`.

**Organisation type** (`provider_type` on companies): `insurer` (the 24 FTUSA insurers), `microfinance`, `mutual`.

**Full `get_reference_values` response:**
```json
{
  "ok": true,
  "data": {
    "categories": [
      {
        "code": "vehicle",
        "label": "Automobile et véhicules"
      },
      {
        "code": "property",
        "label": "Habitation et biens"
      },
      {
        "code": "health",
        "label": "Santé"
      },
      {
        "code": "life",
        "label": "Vie, épargne et prévoyance"
      },
      {
        "code": "accident",
        "label": "Accidents et protection"
      },
      {
        "code": "agricultural",
        "label": "Agricole"
      },
      {
        "code": "credit-life",
        "label": "Assurance liée à un prêt"
      },
      {
        "code": "other",
        "label": "Autres assurances"
      }
    ],
    "segments": [
      {
        "code": "particuliers",
        "label": "Particuliers"
      },
      {
        "code": "professionnels",
        "label": "Professionnels et artisans"
      },
      {
        "code": "entreprises",
        "label": "Entreprises"
      },
      {
        "code": "agriculteurs",
        "label": "Agriculteurs"
      },
      {
        "code": "associations",
        "label": "Associations et corporations"
      }
    ],
    "governorates": [
      "Ariana",
      "Béja",
      "Ben Arous",
      "… 24 in total"
    ],
    "agency_types": [
      {
        "code": "agence",
        "label": "Agence"
      },
      {
        "code": "agent",
        "label": "Agent général"
      },
      {
        "code": "bureau direct",
        "label": "Bureau direct"
      },
      "… 10 in total"
    ],
    "statuses": [
      {
        "code": "verified",
        "label": "Vérifié"
      },
      {
        "code": "to verify",
        "label": "À vérifier"
      },
      {
        "code": "incomplete",
        "label": "Incomplet"
      }
    ],
    "income_frequencies": [
      {
        "code": "weekly",
        "label": "Hebdomadaire"
      },
      {
        "code": "monthly",
        "label": "Mensuel"
      },
      {
        "code": "seasonal",
        "label": "Saisonnier"
      },
      {
        "code": "irregular",
        "label": "Irrégulier"
      }
    ],
    "companies": [
      {
        "code": "co-bna-assurances",
        "label": "BNA ASSURANCES",
        "products_status": "not_listed"
      },
      {
        "code": "co-assurances-biat",
        "label": "ASSURANCES BIAT",
        "products_status": "listed"
      },
      "… 30 in total"
    ]
  }
}
```

## 4. One real response per tool

### search_products — `GET products/?query=hospitalisation&microinsurance=true&limit=2`
```json
{
  "ok": true,
  "data": {
    "total": 1,
    "results": [
      {
        "id": "pr-new-enda-micro-assurance-hosp",
        "name": "Micro-assurance hospitalisation Enda Tamweel",
        "company_id": "imf-enda-tamweel",
        "company_name": "Enda Tamweel",
        "category": "health",
        "category_label": "Santé",
        "segment": "particuliers",
        "segments": [
          "particuliers"
        ],
        "is_microinsurance": true,
        "short_description": "Allocation journalière de 100 dinars en cas d'hospitalisation, dans la limite de deux hospitalisations par an.",
        "status": "incomplete",
        "source_url": "https://www.endatamweel.tn/micro-assurance-sante-vie-hospitalisation/"
      }
    ]
  }
}
```

### get_product — `GET products/pr-new-enda-micro-assurance-hosp/`
```json
{
  "ok": true,
  "data": {
    "id": "pr-new-enda-micro-assurance-hosp",
    "name": "Micro-assurance hospitalisation Enda Tamweel",
    "company_id": "imf-enda-tamweel",
    "company_name": "Enda Tamweel",
    "category": "health",
    "category_label": "Santé",
    "segment": "particuliers",
    "segments": [
      "particuliers"
    ],
    "is_microinsurance": true,
    "short_description": "Allocation journalière de 100 dinars en cas d'hospitalisation, dans la limite de deux hospitalisations par an.",
    "status": "incomplete",
    "source_url": "https://www.endatamweel.tn/micro-assurance-sante-vie-hospitalisation/",
    "description": "Allocation journalière de 100 dinars en cas d'hospitalisation, dans la limite de deux hospitalisations par an.",
    "coverages": [
      "Allocation journalière de 100 dinars (limite de deux hospitalisations par an)"
    ],
    "optional_coverages": [],
    "variants": [],
    "exclusions": null,
    "eligibility": null,
    "subscription_documents": [],
    "subscription_channels": [
      "Agence Enda Tamweel"
    ],
    "claim_steps": [],
    "claim_documents": [],
    "price_published": false
  }
}
```

### compare_products — `POST compare/` with `{"product_ids": ["pr-new-enda-micro-assurance-hosp", "pr-new-mnet-maladie-complementaire"]}`
```json
{
  "ok": true,
  "data": {
    "products": [
      "… same object as get_product, one per id …"
    ],
    "differences": [
      {
        "field": "company",
        "label": "Compagnie",
        "values_by_product": {
          "pr-new-enda-micro-assurance-hosp": "Enda Tamweel",
          "pr-new-mnet-maladie-complementaire": "MNET"
        },
        "differs": true
      },
      {
        "field": "category",
        "label": "Catégorie",
        "values_by_product": {
          "pr-new-enda-micro-assurance-hosp": "Santé",
          "pr-new-mnet-maladie-complementaire": "Santé"
        },
        "differs": false
      },
      {
        "field": "segments",
        "label": "Cibles",
        "values_by_product": {
          "pr-new-enda-micro-assurance-hosp": "particuliers",
          "pr-new-mnet-maladie-complementaire": "particuliers"
        },
        "differs": false
      },
      "… one entry per compared field …"
    ]
  }
}
```

### recommend_products — `POST recommend/` with `{"governorate": "Kairouan", "activity": "agricultrice", "income_frequency": "seasonal", "category": "health", "limit": 2}`
```json
{
  "ok": true,
  "data": {
    "client": {
      "segment": "agriculteurs",
      "segment_label": "Agriculteurs",
      "segment_derived_from_activity": true,
      "governorate": "Kairouan",
      "category": "health",
      "need": null,
      "phone": null
    },
    "recommendations": [
      {
        "product_id": "pr-mae-sahtek",
        "name": "Sahtek",
        "company_id": "co-m-a-e",
        "company_name": "M A E",
        "category": "health",
        "category_label": "Santé",
        "is_microinsurance": false,
        "score": 7,
        "score_breakdown": [
          {
            "criterion": "category",
            "points": 3
          },
          {
            "criterion": "open_to_individuals",
            "points": 1
          },
          {
            "criterion": "local_agency",
            "points": 2
          },
          {
            "criterion": "coverages_published",
            "points": 1
          }
        ],
        "reasons": [
          "Type d'assurance demandé : Santé",
          "Offre ouverte aux particuliers : couverture personnelle",
          "2 agences M A E dans votre gouvernorat (Kairouan)",
          "Garanties détaillées publiées par la compagnie"
        ],
        "to_verify": [
          "Exclusions non publiées : demandez les conditions générales.",
          "Procédure de sinistre non publiée : renseignez-vous à l'agence.",
          "Tarif non publié : demandez un devis à l'agence.",
          "Revenus irréguliers : demandez si la prime peut être payée en plusieurs fois."
        ],
        "local_agencies": 2,
        "status": "incomplete",
        "source_url": "https://www.mae.tn/fr/particuliers/sante-individuelle"
      }
    ],
    "eligible_count": 26,
    "excluded_count": 312,
    "excluded_reasons": [
      {
        "reason": "Catégorie Autres assurances, vous cherchez : Santé",
        "count": 116
      },
      {
        "reason": "Catégorie Vie, épargne et prévoyance, vous cherchez : Santé",
        "count": 75
      },
      {
        "reason": "Catégorie Habitation et biens, vous cherchez : Santé",
        "count": 65
      },
      {
        "reason": "Catégorie Automobile et véhicules, vous cherchez : Santé",
        "count": 22
      },
      {
        "reason": "Catégorie Accidents et protection, vous cherchez : Santé",
        "count": 17
      },
      {
        "reason": "Catégorie Agricole, vous cherchez : Santé",
        "count": 9
      },
      {
        "reason": "Catégorie Assurance liée à un prêt, vous cherchez : Santé",
        "count": 8
      }
    ]
  }
}
```

Rephrase `reasons` and `to_verify` into the user's language, but **don't change the order or the score**. The website's "Trouver mon assurance" page uses the same engine, so the bot and the site give the same ranking.

### find_agencies — nearest to a point: `GET agencies/?latitude=35.8256&longitude=10.6369&limit=2`
```json
{
  "ok": true,
  "data": {
    "total": 925,
    "results": [
      {
        "id": "ag-ctama-agence-melle-chragua-faten-esidence-sidi-dhaher-zei",
        "name": "Agence Melle .Chragua Faten",
        "company_id": "co-ctama",
        "company_name": "CTAMA",
        "agency_type": "agent",
        "address": "ésidence Sidi Dhaher-Zeitouna II N°11-Khézama-Est 4051 Sousse",
        "locality": "Sousse",
        "governorate": "Sousse",
        "phones": [
          "+21673270946",
          "+21673240946",
          "+21697457765",
          "+21640170197",
          "+21650457764",
          "+21628657765"
        ],
        "email": null,
        "latitude": 35.82539,
        "longitude": 10.63699,
        "approx_latitude": null,
        "approx_longitude": null,
        "location_precision": "exact",
        "distance_km": 0.02,
        "map_url": "https://www.openstreetmap.org/?mlat=35.82539&mlon=10.63699#map=17/35.82539/10.63699",
        "status": "verified",
        "source_url": "https://ctama.com.tn/agences"
      }
    ]
  }
}
```

### find_agencies — by governorate: `GET agencies/?governorate=Kasserine&limit=2`
```json
{
  "ok": true,
  "data": {
    "total": 7,
    "results": [
      {
        "id": "ag-ctama-agence-ctama-kasserine-rue-taieb-m-hiri-1200-ka",
        "name": "Agence CTAMA KASSERINE",
        "company_id": "co-ctama",
        "company_name": "CTAMA",
        "agency_type": "agence",
        "address": "Rue Taieb M'Hiri 1200 Kasserine",
        "locality": "Kasserine",
        "governorate": "Kasserine",
        "phones": [
          "+21677470875",
          "+21658342460"
        ],
        "email": null,
        "latitude": 35.1682138,
        "longitude": 8.8323478,
        "approx_latitude": null,
        "approx_longitude": null,
        "location_precision": "exact",
        "distance_km": null,
        "map_url": "https://www.openstreetmap.org/?mlat=35.1682138&mlon=8.8323478#map=17/35.1682138/8.8323478",
        "status": "verified",
        "source_url": "https://ctama.com.tn/agences"
      }
    ]
  }
}
```

**GPS fields:**
- `location_precision` = `exact`: the official site gives coordinates, in `latitude` / `longitude`. This is the case for 925 of the 1,058 agencies.
- `location_precision` = `locality`: an approximate point at the town centre, in `approx_latitude` / `approx_longitude`. Say "approximate position".
- `location_precision` = `none`: no position. Give the address and phone numbers instead.
- `distance_km` is filled only when you send a position.
- `map_url` is an OpenStreetMap link you can show to the user.

### get_company — `GET companies/imf-enda-tamweel/`
```json
{
  "ok": true,
  "data": {
    "id": "imf-enda-tamweel",
    "name": "Enda Tamweel",
    "type": "Microfinance et distribution de micro-assurance (partenaire Maghrebia Vie)",
    "provider_type": "microfinance",
    "head_office": "Rue de l'Assistance, Cité El Khadra, 1003 Tunis",
    "governorate": "Tunis",
    "phones": [
      "+21680100349"
    ],
    "email": null,
    "website": "https://www.endatamweel.tn",
    "products_status": "listed",
    "not_listed_reason": null,
    "product_count": 4,
    "agency_count": 0,
    "status": "verified",
    "source_url": "https://www.endatamweel.tn/micro-assurance-3/"
  }
}
```

### Errors (real)
```json
{
  "ok": false,
  "error": {
    "code": "invalid_input",
    "message": "category: Valeur inconnue. Valeurs : vehicle, property, health, life, accident, agricultural, credit-life, other"
  }
}
```
```json
{
  "ok": false,
  "error": {
    "code": "not_found",
    "message": "Produit inconnu introuvable."
  }
}
```
```json
{
  "ok": false,
  "error": {
    "code": "invalid_input",
    "message": "phone: Aucun profil pour ce numéro : créez d'abord le profil client."
  }
}
```

The last error means: call `get_or_create_client` with `full_name`, `governorate`, `activity`, `income_frequency` and `consent_given: true` (ask the user for consent first), then retry `create_contact_request`.

## 5. Prices: confirmed, none

- There is no price field in any tool response. The only related field is `price_published`, which is `false` on every product, and `compare_products` has a "Tarif publié" row that is always `false`.
- **One trap:** some descriptions and coverages contain **benefit amounts**, for example "Allocation journalière de 100 dinars" (Enda) or "indemnise 2000 DT" (prévoyance). These are what the insurance **pays out**, not what it costs. The bot may quote them as coverage, never as a price. For cost, always say: ask for a quote (تسعيرة) at an agency.

## 6. Limits, timeouts, statuses

- **No rate limit and no auth.** It's a local Django server. Responses take tens of milliseconds; `recommend_products` takes a few hundred ms at most. A 10-second timeout with one retry is enough.
- **Statuses.** Products and agencies marked `to verify` or `incomplete` are returned normally, with the same fields and their `status`; nothing is filtered out. The bot must:
  - say "information to confirm at the agency" when `status` isn't `verified`;
  - show `source_url`;
  - say "not published" for a `null` field, never fill it in.
- **Unconfirmed leads** (`data/assurance/ajouts/pistes_non_confirmees.json`) are not loaded into the API and must never be presented as products.

## 7. Current data (after the last import)

- **338 products**: 6 micro-insurance, from Enda Tamweel, Taysir and Microcred. No credit or microcredit products.
- **30 organisations**: the 24 FTUSA insurers plus 5 microfinance institutions and 1 mutual (`provider_type`).
- **1,058 agencies**, all 24 governorates covered.
- **28 brokers.**

## 8. Decisions after Yassine's answers (5 December 2026)

- **Chatbot service:** FastAPI on `:8001`. The website proxies **`/assistant`** to `http://localhost:8001`, so the widget calls `POST /assistant/chat` on its own origin (`http://localhost:5173`). No `/chat` alias needed. Change the target with `VITE_CHATBOT_URL` in `frontend/.env` if the service moves.
- **No model tool-calling:** fine. Your code calls the tools and the model only rephrases. The tool definitions stay the contract for the parameters and fields.
- **`recommend_products` now accepts `"microinsurance": true`.** Only micro-insurance products are ranked; the others are counted in `excluded_reasons` with the reason "Pas une micro-assurance (filtre micro-assurance uniquement)". There are 6 eligible products today.
- **Write paths** (`get_or_create_client`, `create_contact_request`): yes, call them only after the user explicitly agrees in the conversation, and send `consent_given: true` only then.
- **Chat history** in memory with no phone number stored: agreed.
- **Ports:** the backend stays on `:8000`. For a two-laptop demo, Mohamed will add his LAN IP to `DJANGO_ALLOWED_HOSTS` and start Django on `0.0.0.0:8000`.

## 9. Questions for Yassine (answered, see section 8)

1. Which language and framework will the chatbot service use, and on which port? (Proposal: `:8001`, `POST /chat`. Mohamed adds a `/chat` proxy to the site so the widget calls it on the same origin.)
2. Which model answers the user, and which one does the tool calling (Claude, Groq)? The LLM keys must stay on the chatbot server, never in the browser.
3. Do you need a tool that isn't in this list? Ask Mohamed; don't read the database or the JSON files directly.
4. Where will chat history live, and will it contain phone numbers? If so, apply the same consent rule as the platform.


## 10. What the website sends to `POST /assistant/chat` (Salima's chat window)

The chat window is built into the website: an animated robot (Salima) with text, voice and continuous voice conversation. It calls your service like this (proxied to `http://localhost:8001`):

```json
POST /assistant/chat
{"message": "je cherche une assurance santé", "lang": "fr", "session_id": "96bafa6d-…", "mode": "text"}
```

- `lang`: `"fr"` or `"tn"` (the language chosen on the site).
- `session_id`: stays the same for the whole browser tab, so you can keep the conversation history.
- `mode`: `"text"` (typed) or `"voice"` (spoken; keep the answer short and easy to say out loud).

**What the website reads from your answer:**

```json
{"reply": "…text to show…", "emotion": "happy", "audio_url": null}
```

- **Text, required.** Accepted names: `reply`, `answer`, `text`, `message`, `response` or `content`. The answer can also be wrapped in `{"data": {…}}`. Links (`https://…`) become clickable.
- **`emotion`, optional.** One of: `neutral`, `happy`, `excited`, `sad`, `angry`, `surprised`, `confused`, `thinking`, `listening`, `speaking`. The robot shows it. Without it, the website guesses from the text: "désolé" gives sad, "félicitations" gives excited, "pas compris" gives confused.
- **`audio_url`, or `audio_base64` + `audio_mime`, optional.** If you send audio (for example a Derja voice), the website plays it and the robot's mouth follows the real volume. Without audio, the website reads the text with the browser's voice: French for `fr`, Arabic for `tn`.
- **Errors.** On an error status, or after more than 25 s, the robot looks sad and suggests the "Trouver mon assurance" page.

**Voice handled by the website:**
- Chrome listens continuously: in French for `fr`, in Tunisian Arabic (`ar-TN`) for `tn`.
- A sentence is sent as soon as the user stops talking.
- The user can interrupt Salima by speaking; her own voice coming back through the microphone is ignored.


## 11. Kashy compatibility (link with the Kashy microcredit app)

- Every product now has `kashy_compatible` (true or false). It is in `search_products`, `get_product` and `recommend_products`, and in the website API.
- `search_products` accepts `kashy=true`, and so does `GET /api/products/?kashy=true`. Today 4 products qualify: the borrower insurance of CARTE VIE, STAR, MAE and MAGHREBIA VIE.
- **This is a team rule, not something the insurers publish.** A product qualifies if it is borrower insurance (`credit-life`), sold directly by an FTUSA insurer, and not reserved to one lender's loans. The rule is in `lloyd-backend/offers/kashy.py`.
- **How the bot should phrase it:** "this insurance can cover a Kashy microcredit, through a Kashy / insurer partnership; ask the agency". Never "Kashy is a partner of X".


## 12. Contrat effectif avec l'assistant de Hadded (branche `integration`)

- Port **8765**. Le site appelle `POST /assistant/chat` avec `{message, lang: "auto", session_id, mode, secure, stt}`.
- Réponse lue : `reply_text`, `choices` (boutons cliquables), `products` (cartes vers `/produits/{product_id}`),
  `data_source` / `data_snapshot_at` (« Copie locale de la plateforme » quand `cache`), `lang`, `script`.
- Voix : enregistrement du micro jusqu'au silence puis `POST /api/voice/stt` (Whisper) ; lecture par `POST /api/voice/tts`
  (voix neuronale), voix locale du navigateur en repli. En mode sécurisé (`/health` → `secure_mode`), aucune requête
  TTS n'est envoyée, la voix locale du navigateur parle et Salima l'indique sous la réponse.
