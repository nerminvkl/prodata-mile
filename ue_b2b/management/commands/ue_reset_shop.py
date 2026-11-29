from django.core.management.base import BaseCommand
from django.db import transaction

from shop.models import Product
from ue_b2b import services
from ue_b2b.models import UECategoryMap, UEProduct


class Command(BaseCommand):
    help = (
        "BRIŠE SVE proizvode u shopu i ponovo objavljuje UE artikle (sa zalihom) "
        "iz svih UE kategorija koje imaju mapiranu shop kategoriju."
    )

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Ne pitaj za potvrdu.")
        parser.add_argument("--no-images", action="store_true",
                            help="Ne preuzimaj slike sada (kasnije: python manage.py ue_sync --images).")

    def handle(self, *args, **opts):
        mapped = dict(
            UECategoryMap.objects.filter(category__isnull=False)
            .values_list("ue_category", "category__label")
        )
        to_publish = UEProduct.objects.filter(category__in=mapped.keys(), is_active=True, stock__gt=0)
        total_products = Product.objects.count()

        self.stdout.write(self.style.WARNING(f"Biće obrisano proizvoda u shopu: {total_products} (SVI, i ručno dodani)."))
        self.stdout.write(f"Mapiranih UE kategorija: {len(mapped)}")
        for ue_cat, shop_cat in sorted(mapped.items()):
            n = to_publish.filter(category=ue_cat).count()
            self.stdout.write(f"  {ue_cat}  ->  {shop_cat}  ({n} artikala)")
        self.stdout.write(f"Biće objavljeno: {to_publish.count()} artikala")

        if not mapped:
            self.stdout.write(self.style.ERROR("Nijedna UE kategorija nije mapirana – prekidam, ništa nije obrisano."))
            return

        if not opts["yes"]:
            answer = input("\nUpiši OBRISI za nastavak: ").strip()
            if answer != "OBRISI":
                self.stdout.write("Prekinuto, ništa nije obrisano.")
                return

        # 1) Brisanje svih proizvoda (+ fajlova slika)
        image_names = [n for n in Product.objects.exclude(image="").values_list("image", flat=True)]
        with transaction.atomic():
            deleted, _ = Product.objects.all().delete()
        storage = Product._meta.get_field("image").storage
        removed_files = 0
        for name in image_names:
            try:
                if storage.exists(name):
                    storage.delete(name)
                    removed_files += 1
            except Exception:
                pass
        self.stdout.write(self.style.SUCCESS(f"Obrisano proizvoda: {total_products}, fajlova slika: {removed_files}"))

        # 2) Ponovna objava
        download = not opts["no_images"]
        created = failed = 0
        items = list(to_publish)
        for i, item in enumerate(items, 1):
            product, was_created = services.publish_item(item, download_image=download)
            if product is None:
                failed += 1
            else:
                created += int(was_created)
            if i % 100 == 0:
                self.stdout.write(f"  ... {i}/{len(items)}")
        self.stdout.write(self.style.SUCCESS(f"Objavljeno: {created}, bez cijene (preskočeno): {failed}"))
        if not download:
            self.stdout.write("Slike: pokreni  python manage.py ue_sync --images")
