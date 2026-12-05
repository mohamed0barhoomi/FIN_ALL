"""Charger le catalogue assurance (data/assurance/*.json) dans la base.

Usage : python manage.py seed_catalogue [--data-dir CHEMIN]
Idempotent : relancer la commande met la base a jour sans doublons.
"""
from django.core.management.base import BaseCommand, CommandError

from offers.importing import DEFAULT_DATA_DIR, import_all, verify_all


class Command(BaseCommand):
    help = "Importe les compagnies, produits, agences, intermédiaires et vérifications de sources depuis data/assurance/."

    def add_arguments(self, parser):
        parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
        parser.add_argument("--no-verify", action="store_true", help="Ne pas comparer la base aux fichiers après l'import.")

    def handle(self, *args, **options):
        try:
            summary = import_all(options["data_dir"])
        except FileNotFoundError as exc:
            raise CommandError(f"Fichier introuvable : {exc.filename}")
        for key, value in summary.items():
            self.stdout.write(f"{key}: {value}")
        if not options["no_verify"]:
            diffs = verify_all(options["data_dir"])
            if diffs:
                for d in diffs[:50]:
                    self.stderr.write(d)
                raise CommandError(f"{len(diffs)} différence(s) entre la base et les fichiers.")
            self.stdout.write(self.style.SUCCESS("Base identique aux fichiers JSON, valeur par valeur."))
