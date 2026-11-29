from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ue_b2b import feed, services


class Command(BaseCommand):
    help = "Sinhronizuje artikle iz UE B2B XML feeda (partner.ue.ba)."

    def add_arguments(self, parser):
        parser.add_argument("--file", help="Koristi lokalni XML umjesto poziva UE linka (za testiranje).")
        parser.add_argument("--inspect", action="store_true", help="Samo prikaži strukturu feeda i prepoznata polja, bez upisa.")
        parser.add_argument("--dry-run", action="store_true", help="Parsiraj feed, ali ništa ne upisuj u bazu.")
        parser.add_argument("--images", action="store_true", help="Samo ponovo preuzmi slike koje fale objavljenim proizvodima (bez poziva feeda).")

    def handle(self, *args, **opts):
        if opts["images"]:
            fixed, tried = services.fill_missing_images(limit=100000, stdout=self.stdout)
            if not tried:
                self.stdout.write("Svi objavljeni proizvodi (koji u feedu imaju sliku) već imaju sliku.")
            return
        data = None
        if opts["file"]:
            path = Path(opts["file"])
            if not path.exists():
                raise CommandError(f"Fajl ne postoji: {path}")
            data = path.read_bytes()

        try:
            if opts["inspect"]:
                if data is None:
                    data = feed.fetch_feed()
                    self.stdout.write(f"Kopija snimljena: {feed.save_snapshot(data)}")
                return self.inspect(data)
            services.run_sync(data=data, dry_run=opts["dry_run"], stdout=self.stdout)
        except feed.FeedError as e:
            raise CommandError(str(e)) from e

    def inspect(self, data):
        root = feed.parse_root(data)
        tag = feed.detect_item_tag(root)
        items = list(feed.iter_items(root))
        self.stdout.write(self.style.SUCCESS(f"Root: <{root.tag}>  |  artikal: <{tag}>  |  broj artikala: {len(items)}"))

        keys = Counter(k for raw, _ in items for k in raw)
        self.stdout.write("\nPolja u feedu (naziv: koliko artikala ga ima):")
        for k, n in keys.most_common():
            self.stdout.write(f"  {k}: {n}")

        self.stdout.write("\nPrepoznato mapiranje (prva 3 artikla):")
        for raw, row in items[:3]:
            self.stdout.write("  " + "-" * 60)
            for field, value in row.items():
                shown = (str(value)[:80] + "…") if value and len(str(value)) > 80 else value
                mark = "" if value not in ("", None) else self.style.WARNING("  <- nije prepoznato")
                self.stdout.write(f"  {field:13} = {shown}{mark}")

        missing = [f for f in ("sku", "name", "price") if not any(row[f] for _, row in items[:50])]
        if missing:
            self.stdout.write(self.style.WARNING(
                f"\nNisu prepoznata ključna polja: {', '.join(missing)}. "
                "Dodaj UE_B2B_FIELD_MAP u settings.py, npr. {'sku': 'NazivTaga'}."
            ))
