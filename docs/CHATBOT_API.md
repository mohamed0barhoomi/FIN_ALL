# Contrat de l'API du chatbot (function calling)

Base : `http://<hote-du-backend>:8000/api/tools/` — sans authentification, JSON en entrée et en sortie, textes en français.

Toutes les réponses ont la forme :

```json
{"ok": true, "data": { ... }}
{"ok": false, "error": {"code": "invalid_input | not_found", "message": "..."}}
```

Tout produit ou agence contient `status` (`verified`, `to verify`, `incomplete`) et `source_url`. Une valeur manquante vaut `null`. **Aucun prix** : aucune compagnie ne publie ses tarifs (`price_published: false`).

Données : les 24 compagnies FTUSA (`data/assurance/`) plus des ajouts vérifiés (`data/assurance/ajouts/`) : 6 organismes de microfinance et mutuelles, 15 produits dont **6 de micro-assurance**, 23 agences, 3 courtiers. `get_company` et la liste des compagnies renvoient `provider_type` (`insurer`, `microfinance`, `mutual`...). Les pistes non confirmées (`ajouts/pistes_non_confirmees.json`) ne sont **pas** chargées et ne doivent pas être proposées.

Documentation interactive : `http://localhost:8000/api/docs/` (section « chatbot (tools) »).

## Valeurs de référence réelles (renvoyées par `get_reference_values`)

- `categories` : `vehicle`, `property`, `health`, `life`, `accident`, `agricultural`, `credit-life`, `other`
- `segments` : `particuliers`, `professionnels`, `entreprises`, `agriculteurs`, `associations`
- `governorates` : les 24 gouvernorats, orthographe : Ariana, Béja, Ben Arous, Bizerte, Gabès, Gafsa, Jendouba, Kairouan, Kasserine, Kébili, Le Kef, La Manouba, Mahdia, Médenine, Monastir, Nabeul, Sfax, Sidi Bouzid, Siliana, Sousse, Tataouine, Tozeur, Tunis, Zaghouan (les accents et majuscules sont tolérés en entrée)
- `agency_types` : `agence`, `agent`, `bureau direct`, `centre d'expertise`, `centre de services aux assurés`, `conseiller commercial`, `point de vente`, `siège social`, `succursale`, `zone vie`
- `income_frequencies` : `weekly`, `monthly`, `seasonal`, `irregular`
- `companies` : identifiants `co-...` avec `products_status` (`listed` / `not_listed`)

## Définitions d'outils (à coller dans le chatbot)

```json
[
 {"name": "get_reference_values",
  "description": "Renvoie les valeurs acceptées : catégories, cibles, gouvernorats, types d'agence, compagnies. À appeler en premier.",
  "input_schema": {"type": "object", "properties": {}},
  "endpoint": "GET /api/tools/reference-values/"},
 {"name": "search_products",
  "description": "Chercher des produits d'assurance et de micro-assurance en Tunisie.",
  "input_schema": {"type": "object", "properties": {
    "query": {"type": "string", "description": "Texte libre, ex. 'assurance santé'"},
    "category": {"type": "string", "description": "Code de catégorie (get_reference_values)"},
    "company_id": {"type": "string"},
    "segment": {"type": "string", "description": "Code de cible (get_reference_values)"},
    "microinsurance": {"type": "boolean"},
    "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5}}},
  "endpoint": "GET /api/tools/products/",
  "returns": "{total, results: [{id, name, company_id, company_name, category, category_label, segment, segments, is_microinsurance, short_description, status, source_url}]}"},
 {"name": "get_product",
  "description": "Détail d'un produit : garanties, formules, exclusions, éligibilité, pièces, souscription, sinistre.",
  "input_schema": {"type": "object", "properties": {"product_id": {"type": "string"}}, "required": ["product_id"]},
  "endpoint": "GET /api/tools/products/{product_id}/",
  "returns": "{id, name, company_id, company_name, category, segment, is_microinsurance, description, coverages[], optional_coverages[], variants[{name, coverages, coverages_text}], exclusions, eligibility, subscription_documents[], subscription_channels[], claim_steps[], claim_documents[], price_published, status, source_url}"},
 {"name": "compare_products",
  "description": "Comparer 2 ou 3 produits.",
  "input_schema": {"type": "object", "properties": {"product_ids": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 3}}, "required": ["product_ids"]},
  "endpoint": "POST /api/tools/compare/",
  "returns": "{products: [comme get_product], differences: [{field, label, values_by_product, differs}]}"},
 {"name": "recommend_products",
  "description": "Recommander des produits à une personne, avec le détail du score et les raisons en français.",
  "input_schema": {"type": "object", "properties": {
    "phone": {"type": "string", "description": "Téléphone d'un client enregistré (facultatif si les champs du profil sont donnés)"},
    "governorate": {"type": "string"},
    "activity": {"type": "string", "description": "Ex. 'agriculteur', 'commerçant'"},
    "income_frequency": {"type": "string", "enum": ["weekly", "monthly", "seasonal", "irregular"]},
    "monthly_income": {"type": "number", "description": "En DT, facultatif"},
    "category": {"type": "string", "description": "Type d'assurance recherché (code de catégorie)"},
    "segment": {"type": "string", "description": "Cible déclarée ; sinon déduite de l'activité"},
    "age": {"type": "integer"},
    "need": {"type": "string", "description": "Besoin en texte libre, renvoyé tel quel"},
    "microinsurance": {"type": "boolean", "description": "true : micro-assurance uniquement (les autres produits sont écartés avec une raison)"},
    "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5}}},
  "endpoint": "POST /api/tools/recommend/",
  "returns": "{client: {segment, segment_label, segment_derived_from_activity, governorate, category, need, phone}, recommendations: [{product_id, name, company_id, company_name, category, category_label, is_microinsurance, score, score_breakdown: [{criterion, points}], reasons: [str], to_verify: [str], local_agencies, status, source_url}], eligible_count, excluded_count, excluded_reasons: [{reason, count}]}"},
 {"name": "find_agencies",
  "description": "Trouver des agences par gouvernorat et/ou compagnie, ou les plus proches d'une position.",
  "input_schema": {"type": "object", "properties": {
    "governorate": {"type": "string"}, "company_id": {"type": "string"}, "agency_type": {"type": "string"},
    "latitude": {"type": "number", "description": "Facultatif, pour trier par distance"},
    "longitude": {"type": "number", "description": "Facultatif, pour trier par distance"},
    "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5}}},
  "endpoint": "GET /api/tools/agencies/",
  "returns": "{total, results: [{id, name, company_id, company_name, agency_type, address, locality, governorate, phones[], email, latitude, longitude, approx_latitude, approx_longitude, location_precision (exact|locality|none), distance_km, map_url, status, source_url}]}"},
 {"name": "get_company",
  "description": "Une compagnie, ses coordonnées, et si ses produits sont référencés sur la plateforme.",
  "input_schema": {"type": "object", "properties": {"company_id": {"type": "string"}}, "required": ["company_id"]},
  "endpoint": "GET /api/tools/companies/{company_id}/",
  "returns": "{id, name, type, head_office, governorate, phones[], email, website, products_status (listed|not_listed), not_listed_reason, product_count, agency_count, status, source_url}"},
 {"name": "get_or_create_client",
  "description": "Retrouver un client par téléphone, ou créer son profil. Demander le consentement avant.",
  "input_schema": {"type": "object", "properties": {
    "phone": {"type": "string"}, "full_name": {"type": "string"}, "governorate": {"type": "string"}, "activity": {"type": "string"},
    "income_frequency": {"type": "string", "enum": ["weekly", "monthly", "seasonal", "irregular"]},
    "monthly_income": {"type": "number"}, "consent_given": {"type": "boolean"}}, "required": ["phone"]},
  "endpoint": "POST /api/tools/clients/",
  "returns": "{phone, full_name, governorate, activity, income_frequency, created}"},
 {"name": "create_contact_request",
  "description": "Demande à être recontacté pour un produit. Consentement obligatoire.",
  "input_schema": {"type": "object", "properties": {
    "phone": {"type": "string"}, "product_id": {"type": "string"}, "agency_id": {"type": "string"},
    "preferred_time": {"type": "string", "description": "Ex. 'matin', 'après-midi'"},
    "message": {"type": "string"}, "consent_given": {"type": "boolean"}},
   "required": ["phone", "product_id", "consent_given"]},
  "endpoint": "POST /api/tools/contact-requests/",
  "returns": "{request_id, status, message_for_client}"}
]
```

Notes :
- Les paramètres des outils `GET` passent en query string, ceux des outils `POST` en corps JSON.
- Créer un profil exige `full_name`, `governorate`, `activity`, `income_frequency` et `consent_given: true`.
- `create_contact_request` exige un profil existant : appeler `get_or_create_client` avant.
- Ajouts par rapport au contrat initial (rien n'a été renommé ni retiré) : `total` dans les listes, `category_label`, `segments`, `optional_coverages`, `price_published`, `client`, `eligible_count`, `excluded_reasons`, `governorate`/`email`/`status` sur la compagnie.


## Langue : français et derja tunisienne

Le site existe en français et en derja (bouton FR / تونسي). Le widget du chatbot expose la langue choisie
dans l'attribut `data-lang` de l'élément `[data-chatbot-mount]` : `"fr"` ou `"tn"`.

L'API renvoie ses textes en français (raisons, points à vérifier). Le chatbot les reformule dans la langue
de la conversation. Consignes à mettre dans le prompt système du chatbot :

```
Tu es l'assistant de FinAll Assurance, une plateforme qui aide les Tunisiens à trouver une assurance.
Langue :
- Si l'utilisateur écrit en derja tunisienne, en arabe ou en lettres latines (3arbi : "n7eb assurance lel karhba",
  "9adech", "chnowa", "barcha", "ya3tik essa7a"), réponds en derja tunisienne écrite en arabe, sauf s'il écrit
  lui-même en lettres latines : alors réponds en lettres latines.
- Ne passe jamais à l'arabe standard (فصحى) ni au darija marocain ou algérien.
- S'il écrit en français, réponds en français. Garde la langue de la conversation.
Vocabulaire tunisien à utiliser : كرهبة (voiture), صابة (récolte), تبروري (grêle), كريدي (crédit),
يعيطولك (on te rappelle), لوّج (chercher), شنوّة (quoi), قدّاش (combien), برشا (beaucoup), خاطر (parce que).
Termes d'assurance : تأمين، الضمانات، حادث (sinistre)، صرّح بحادث، تسعيرة (devis)، القسط/الثمن.
Explique simplement, phrase courte, ton poli et chaleureux. N'invente aucun prix : les compagnies ne publient
pas leurs tarifs, dis de demander une تسعيرة en agence. Appelle get_reference_values avant de filtrer.
```

Exemples de compréhension attendue : « n7eb n2ammen 3la sabti mel tabrouri » → besoin agricole (category
`agricultural`), « fama agence 9rib menni f Sousse ? » → `find_agencies` avec `governorate: "Sousse"`.
