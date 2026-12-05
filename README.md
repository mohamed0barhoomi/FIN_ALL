# FinAll Assurance

Plateforme d'assurance et de micro-assurance en Tunisie (hackathon FinAll) : catalogue de 323 produits et 1 035 agences de 24 compagnies, recommandation explicable, carte des agences, demandes de contact, parcours de démonstration (contrat, sinistre, notifications), indicateurs d'inclusion et API pour le chatbot.

```
FIN_ALL/
├── data/assurance/        données collectées (JSON) — la source de vérité
├── lloyd-backend/         Django 5.2 + DRF + MariaDB
├── frontend/              React 19 + Vite + Tailwind CSS
└── docs/CHATBOT_API.md    contrat de l'API du chatbot
```

## Démarrer le backend (Windows, PowerShell)

Prérequis : Python 3.12+, MariaDB démarré, base `lloyd_db` et utilisateur `lloyd_user` (déjà en place sur le poste de développement).

```powershell
cd lloyd-backend
.\.venv\Scripts\activate
pip install -r requirements.txt
# .env : copier .env.example si besoin. CORS_ALLOWED_ORIGINS doit contenir http://localhost:5173
python manage.py migrate            # supprime les anciennes tables crédit, crée les tables assurance
python manage.py seed_catalogue     # charge data/assurance/*.json et vérifie la base valeur par valeur
python manage.py seed_demo          # 3 profils fictifs pour la démo (facultatif)
python manage.py createsuperuser    # pour le back-office
python manage.py runserver
```

- API : http://localhost:8000/api/ — Swagger : http://localhost:8000/api/docs/
- Back-office : http://localhost:8000/admin/ (demandes de contact, action « acceptée par l'agence » qui crée un contrat de démo, sinistres)
- Tests : `python manage.py test` (sur MariaDB)

### Positions approximatives des agences (facultatif, une fois)

110 agences n'ont pas de coordonnées publiées. Cette commande géocode **uniquement leur ville** avec OpenStreetMap Nominatim (1 requête/seconde, résultats en cache dans `data/assurance/geocode_cache.json`), puis on recharge :

```powershell
python manage.py geocode_localities
python manage.py seed_catalogue
```

Ces positions sont stockées à part (`approx_latitude/longitude`) et affichées « Position approximative (centre de la ville) ».

## Démarrer le frontend

Prérequis : Node.js 20.19+ ou 22+.

```powershell
cd frontend
copy .env.example .env     # VITE_API_BASE_URL=http://localhost:8000
npm install
npm run dev                # http://localhost:5173
```

## Pages

| URL | Contenu |
|---|---|
| `/` | Accueil, recherche, catégories, chiffres clés |
| `/produits` | Catalogue, filtres (catégorie, compagnie, cible, micro-assurance, takaful), recherche |
| `/produits/:id` | Détail : garanties, formules côte à côte, exclusions, éligibilité, pièces, sinistre, sources, « Je veux être contacté » |
| `/comparer?ids=a,b,c` | Comparaison de 2 à 3 produits |
| `/compagnies`, `/compagnies/:id` | Les 24 compagnies FTUSA ; non référencées : lien vers le site officiel |
| `/agences` | Carte (regroupement des marqueurs), liste, filtres, « Agences près de moi », `?focus=<id>` |
| `/recommandation` | Formulaire de profil et de besoin, propositions avec score détaillé et points à vérifier |
| `/espace-client` | Profil par téléphone, demandes, contrats et sinistres de démo, notifications |
| `/indicateurs` | KPI d'inclusion |
| `/sources` | Méthode de collecte, couverture par compagnie, journal des sources |

## Scénario de démo (2 minutes)

1. `/recommandation` : agricole, Kairouan, « agriculteur », revenus saisonniers → propositions CTAMA expliquées.
2. Ouvrir un produit → formules, procédure sinistre, sources → « Je veux être contacté » avec le téléphone `10000001`.
3. `/agences` → « Agences près de moi » ou gouvernorat Kairouan.
4. `/espace-client` avec `10000003` → contrat de démo, sinistre, notifications. Déclarer un nouveau sinistre.
5. `/admin` → passer le sinistre « en cours d'examen » → la notification apparaît dans l'espace client.
6. `/indicateurs` → gouvernorats les moins couverts.

Les profils `10000001` à `10000003` sont fictifs (aucun numéro tunisien d'abonné ne commence par 1).

## Recommandation : barème

| Critère | Points |
|---|---|
| Catégorie demandée | +3 |
| Cible du client (déclarée, ou déduite de l'activité — signalé) | +2 |
| Professionnel/agriculteur et produit ouvert aux particuliers | +1 |
| Agence de la compagnie dans le gouvernorat du client | +2 |
| Micro-assurance et revenus irréguliers ou saisonniers | +2 |
| Âge dans la tranche publiée | +1 |
| Garanties publiées / pièces publiées / procédure sinistre publiée | +1 chacun |

Exclusions (avec la raison) : autre catégorie que celle demandée ; offre réservée à une autre cible **déclarée** ; âge hors de la tranche publiée. Une information manquante n'exclut jamais : elle va dans « à vérifier ». À score égal : contrat individuel avant contrat de groupe, puis plus d'agences locales.

## Limites connues

- Aucun tarif publié : pas de simulateur de prime, pas de souscription réelle (parcours de démonstration étiqueté).
- 7 compagnies non référencées : Astrée, Al Baraka, GAT, GAT Vie, UIB, Zitouna Takaful (conditions d'utilisation qui interdisent la réutilisation) ; BNA (certificat du site invalide). Lloyd Vie et Tunis Re n'ont pas de produit public. Fiche compagnie FTUSA seulement.
- Aucun produit n'est identifié « micro-assurance » par les compagnies.
- Notifications dans l'application seulement (fonction `deliver_externally` prête pour un fournisseur SMS).
- Pas d'authentification client (démo) : un numéro suffit pour ouvrir un espace.


## Assistant Salima (service de Hadded)

Le chatbot d'inclusion financière de Hadded est intégré à la racine du dépôt (`assistant/`, `data/seed/`, lexiques,
`capture_seed.py`, `check_providers.py`). Détails : `README_ASSISTANT.md`, `INTEGRATION.md`, `STATE.md`.

| Service | Port | Lancé par |
| --- | --- | --- |
| Plateforme Django (API, données) | 8000 | `DEMARRER_FINALL.bat` |
| Assistant FastAPI (Salima) | 8765 | `DEMARRER_FINALL.bat`, si `.venv` existe à la racine |
| Site React | 5173 | `DEMARRER_FINALL.bat` |

Installation de l'assistant (une fois), depuis la racine du dépôt :

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    copy .env.example .env

Sans clé dans `.env`, l'assistant répond avec ses gabarits ; avec une clé Groq ou Claude, il reformule.
Le site joint l'assistant par son proxy (`frontend/vite.config.js`) : `/assistant/chat`, `/api/voice/stt`,
`/api/voice/tts`, et `/assistant-health` vers `/health`. Vérification : `python check_providers.py --preflight`.
