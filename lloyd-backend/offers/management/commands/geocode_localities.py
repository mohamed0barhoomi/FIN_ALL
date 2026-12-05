"""Geocoder la LOCALITE des agences sans coordonnees publiees (OpenStreetMap Nominatim).

Jamais l'adresse complete : seulement la ville (ou delegation) et le gouvernorat.
Politique d'usage Nominatim respectee : 1 requete par seconde au plus, User-Agent
identifiant le projet, resultats mis en cache dans data/assurance/geocode_cache.json
pour qu'une localite ne soit demandee qu'une seule fois.

Usage : python manage.py geocode_localities [--limit N]
Puis relancer : python manage.py seed_catalogue
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from django.core.management.base import BaseCommand

from offers.importing import DEFAULT_DATA_DIR, GEOCODE_CACHE_NAME, geocode_key, load_geocode_cache, load_records

USER_AGENT = "FinAll-Hackathon-Insurance-Catalogue/1.0 (projet etudiant, contact via ESPRIT)"
ENDPOINT = "https://nominatim.openstreetmap.org/search"


def clean_locality(locality):
    # "Montplaisir - Tunis" -> "Montplaisir" ; on garde le premier morceau significatif.
    for sep in (" - ", ","):
        if sep in locality:
            locality = locality.split(sep)[0]
    return locality.strip()


class Command(BaseCommand):
    help = "Géocode la localité des agences sans coordonnées (Nominatim, avec cache)."

    def add_arguments(self, parser):
        parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
        parser.add_argument("--limit", type=int, default=0, help="Nombre maximum de nouvelles requêtes (0 = toutes).")
        parser.add_argument("--delay", type=float, default=1.1, help="Secondes entre deux requêtes (au moins 1).")

    def handle(self, *args, **options):
        data_dir = Path(options["data_dir"])
        cache_path = data_dir / GEOCODE_CACHE_NAME
        cache = load_geocode_cache(data_dir)
        delay = max(1.0, options["delay"])
        todo = []
        for rec in load_records(data_dir, "agencies"):
            if rec.get("latitude") is not None and rec.get("longitude") is not None:
                continue
            key = geocode_key(rec)
            if key and key not in cache and key not in todo:
                todo.append(key)
        if options["limit"]:
            todo = todo[: options["limit"]]
        self.stdout.write(f"{len(todo)} localité(s) à géocoder, {len(cache)} déjà en cache.")
        for i, key in enumerate(todo, 1):
            locality, governorate = key.split("|")
            query = ", ".join(p for p in (clean_locality(locality), governorate, "Tunisie") if p)
            url = ENDPOINT + "?" + urllib.parse.urlencode({"q": query, "format": "json", "limit": 1, "countrycodes": "tn"})
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "fr"})
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    results = json.loads(resp.read().decode("utf-8"))
                hit = results[0] if results else None
                cache[key] = {"query": query, "lat": hit and hit["lat"], "lon": hit and hit["lon"],
                              "display_name": hit and hit.get("display_name")}
            except Exception as exc:  # reseau : on n'ecrit rien pour cette cle, elle sera retentee
                self.stderr.write(f"{query}: {exc}")
            if i % 10 == 0 or i == len(todo):
                cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
                self.stdout.write(f"{i}/{len(todo)}")
            time.sleep(delay)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        found = sum(1 for v in cache.values() if v.get("lat"))
        self.stdout.write(self.style.SUCCESS(f"Cache : {len(cache)} localités, {found} trouvées. Relancez seed_catalogue."))
