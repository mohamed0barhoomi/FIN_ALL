"""Comparer la base aux fichiers data/assurance/*.json, valeur par valeur."""
from django.core.management.base import BaseCommand, CommandError

from offers.importing import DEFAULT_DATA_DIR, verify_all


class Command(BaseCommand):
    help = "Vérifie que la base correspond exactement aux fichiers JSON."

    def add_arguments(self, parser):
        parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))

    def handle(self, *args, **options):
        diffs = verify_all(options["data_dir"])
        if diffs:
            for d in diffs:
                self.stderr.write(d)
            raise CommandError(f"{len(diffs)} différence(s).")
        self.stdout.write(self.style.SUCCESS("Base identique aux fichiers JSON."))
