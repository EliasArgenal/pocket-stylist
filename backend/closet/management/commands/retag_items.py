"""
Backfills occasions/weather_bands (and anything else the tagging pipeline
covers) on ClothingItems that predate those fields, or that were never
auto-tagged in the first place.

Usage:
    python manage.py retag_items            # only items missing occasions/weather_bands
    python manage.py retag_items --all      # retag every item; re-guesses pattern, occasions and
                                            # weather (category and color are kept)

Requires the same deps as closet/tagging.py (rembg, torch, transformers) --
see that file's docstring for install instructions.
"""

from django.core.management.base import BaseCommand

from closet.models import ClothingItem
from closet.tagging import tag_clothing_item


class Command(BaseCommand):
    help = "Re-runs the tagging pipeline on closet items missing occasions/weather tags."

    def add_arguments(self, parser):
        parser.add_argument(
            "--all",
            action="store_true",
            help="Retag every item, not just ones missing occasions/weather_bands.",
        )

    def handle(self, *args, **options):
        queryset = ClothingItem.objects.all()
        if not options["all"]:
            queryset = queryset.filter(occasions=[], weather_bands=[])

        total = queryset.count()
        if total == 0:
            self.stdout.write(self.style.SUCCESS("Nothing to retag."))
            return

        self.stdout.write(f"Retagging {total} item(s)...")
        failures = 0
        for i, item in enumerate(queryset, start=1):
            if options["all"]:
                # tag_clothing_item only fills blanks, so clear the
                # auto-guessed fields first. Category and color are kept.
                item.pattern = ""
                item.occasions = []
                item.weather_bands = []
            try:
                tag_clothing_item(item)
                self.stdout.write(
                    f"  [{i}/{total}] #{item.pk}: pattern={item.pattern!r} occasions={item.occasions} "
                    f"weather_bands={item.weather_bands}"
                )
            except Exception as exc:
                failures += 1
                self.stderr.write(f"  [{i}/{total}] #{item.pk} FAILED: {exc}")

        if failures:
            self.stdout.write(self.style.WARNING(f"Done, with {failures} failure(s)."))
        else:
            self.stdout.write(self.style.SUCCESS("Done."))
