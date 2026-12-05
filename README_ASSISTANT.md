> **Dans le dépôt intégré (branche `integration`)** : l'assistant tourne sur le port **8765** (le Django de la plateforme
> occupe 8000), lancé par `DEMARRER_FINALL.bat`. Le site (`frontend/`) le joint par son proxy : `/assistant/chat`,
> `/api/voice/*` et `/assistant-health`. Son interface de test d'origine est dans `assistant-ui/`.

# FinAll — assistant conversationnel

Un chatbot d'inclusion financière pour la Tunisie. Il répond en derja (écriture arabe ou arabizi), en arabe, en
français et en anglais, par texte ou par la voix. Il explique les notions financières, comme le crédit, l'épargne
ou l'assurance, et il oriente vers les produits de la plateforme FinAll.

Le principe : **le code décide, le modèle reformule.** Les produits proposés sont ceux que renvoie l'API de la
plateforme (`recommend_products`), dans l'ordre de la plateforme. Le modèle de langage ne fait que les reformuler.
Un validateur contrôle chacune de ses réponses. Si la réponse est rejetée, ou si aucun modèle n'est configuré,
un gabarit répond à sa place, et le bot continue de fonctionner.

Ce qu'il refuse de faire :
- **citer un prix ou un chiffre qu'on ne lui a pas donné** : un nombre absent des données est rejeté ;
- **proposer un produit qui ne vient pas de l'API de la plateforme** : il n'a aucun catalogue à lui. Si la
  plateforme est injoignable et qu'il n'a pas de copie locale, il le dit et n'invente rien.

## Lancer le projet

Prérequis : Python 3 (testé avec 3.14), et Node.js pour l'interface.

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    copy .env.example .env

Complète les valeurs vides de `.env`. Sans aucune clé, le bot marche quand même : il répond
alors uniquement avec le gabarit.

Le backend :

    .venv\Scripts\python.exe -m assistant

Il écoute sur `API_PORT` (8765 par défaut, réglable dans `.env`) et `API_HOST` (127.0.0.1). Le port 8000 reste au
Django de la plateforme. `/chat` est un alias de `/assistant/chat` (même contrat).

Avant le pitch : `python check_providers.py --preflight`. La section « demo day » échoue tant que `LLM_MODE=test`
ou `FORCE_PROVIDER` est réglé, vérifie le modèle Ollama, la graine hors ligne, les lexiques et edge-tts, sans
appeler aucun modèle.

L'interface (React/Vite) :

    cd frontend
    npm install
    npx vite --port 5173 --host 127.0.0.1

Ouvre ensuite http://127.0.0.1:5173. Les tests :

    .venv\Scripts\python.exe -m pytest -q

## Ton installation est-elle saine ?

Une seule commande :

    python check_providers.py --preflight

Elle n'appelle aucun modèle et n'affiche aucun secret. Elle vérifie, et marque chaque point PASS ou FAIL :
- `.env` ;
- les couches de modèle configurées (leur nom seulement) ;
- les deux lexiques ;
- les fiches notions ;
- l'accès à la plateforme ;
- les copies hors ligne (produits et agences) ;
- le port.

Chaque FAIL s'affiche avec ce qu'il faut faire pour le corriger.

## La capture hors ligne (à faire une fois)

Sur la machine où tourne la plateforme, avec Django démarré, depuis la racine du dépôt :

    python capture_seed.py
    git add data/seed/ && git commit -m "Offline seed captured from the platform"

Le script n'a besoin que de la bibliothèque standard de Python. **Sans cette capture, il n'y a aucun produit hors
ligne** : si la plateforme est injoignable, le bot dit qu'il n'a pas de copie locale, et il ne propose que
d'expliquer des notions.

## Où trouver le reste

- **INTEGRATION.md** : ce qui doit être présent (lexiques, `data/cache/`, `data/seed/`), ce qui se passe quand ça manque, et la procédure de capture.
- **STATE.md** : où en est le travail, ce qui est fait et ce qui reste à faire.
- **DECISIONS.md** : pourquoi les choses sont faites ainsi.
- **SPEC.md** : l'architecture.
