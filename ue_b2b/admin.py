from django.contrib import admin, messages
from django.shortcuts import redirect
from django.urls import reverse
from unfold.admin import ModelAdmin
from unfold.decorators import action, display

from . import services
from .models import UECategoryMap, UEProduct, UESyncLog


@admin.register(UEProduct)
class UEProductAdmin(ModelAdmin):
    list_display = ["sku", "name", "brand", "category", "price", "retail_price", "shop_price", "stock", "is_active", "in_shop"]
    list_filter = ["is_active", "category", "brand"]
    search_fields = ["sku", "name", "ean", "brand"]
    readonly_fields = ["raw", "first_seen", "last_seen"]
    autocomplete_fields = ["product"]
    list_per_page = 50
    actions = ["publish_to_shop", "refetch_images", "unlink_from_shop"]

    @display(description="MPC u shopu")
    def shop_price(self, obj):
        return services.calculate_shop_price(obj)

    @display(description="U shopu", boolean=True)
    def in_shop(self, obj):
        return obj.product_id is not None

    @admin.action(description="Objavi / ažuriraj u shopu")
    def publish_to_shop(self, request, queryset):
        created = updated = failed = 0
        for item in queryset:
            product, was_created = services.publish_item(item)
            if product is None:
                failed += 1
            elif was_created:
                created += 1
            else:
                updated += 1
        messages.success(request, f"Kreirano {created}, ažurirano {updated} proizvoda. Bez cijene: {failed}.")

    @admin.action(description="Ponovo preuzmi slike (za objavljene artikle)")
    def refetch_images(self, request, queryset):
        ok = failed = no_url = 0
        for item in queryset.select_related("product").exclude(product=None)[:100]:
            if not item.image_url:
                no_url += 1
            elif services._download_image(item.product, item.image_url, force=True):
                ok += 1
            else:
                failed += 1
        messages.info(request, f"Preuzeto {ok}, neuspjelo {failed}, UE nema sliku: {no_url}. (max 100 odjednom)")

    @admin.action(description="Odveži od proizvoda u shopu (proizvod ostaje)")
    def unlink_from_shop(self, request, queryset):
        n = queryset.exclude(product=None).update(product=None)
        messages.info(request, f"Odvezano {n} artikala.")


@admin.register(UECategoryMap)
class UECategoryMapAdmin(ModelAdmin):
    list_display = ["ue_category", "items_count", "category", "auto_publish"]
    list_editable = ["category", "auto_publish"]
    list_filter = ["auto_publish", ("category", admin.EmptyFieldListFilter)]
    search_fields = ["ue_category"]
    actions = ["apply_category_to_products", "publish_category"]

    @admin.action(description="Prebaci već objavljene proizvode u mapiranu kategoriju")
    def apply_category_to_products(self, request, queryset):
        from shop.models import Product

        moved = 0
        skipped = []
        for mapping in queryset:
            if not mapping.category_id:
                skipped.append(mapping.ue_category)
                continue
            product_ids = UEProduct.objects.filter(
                category=mapping.ue_category, product__isnull=False
            ).values_list("product_id", flat=True)
            moved += Product.objects.filter(pk__in=list(product_ids)).exclude(
                category_id=mapping.category_id
            ).update(category_id=mapping.category_id)
        msg = f"Prebačeno {moved} proizvoda."
        if skipped:
            msg += f" Bez mapirane kategorije (preskočeno): {', '.join(skipped)}."
        messages.success(request, msg)

    @admin.action(description="Objavi sve artikle sa zalihom iz ovih kategorija")
    def publish_category(self, request, queryset):
        created = updated = 0
        cats = list(queryset.values_list("ue_category", flat=True))
        items = UEProduct.objects.filter(category__in=cats, is_active=True, stock__gt=0)
        for item in items.select_related("product")[:300]:
            product, was_created = services.publish_item(item, download_image=False)
            if product is None:
                continue
            created += int(was_created)
            updated += int(not was_created)
        messages.success(
            request,
            f"Kreirano {created}, ažurirano {updated} proizvoda (max 300 odjednom). "
            "Slike se preuzimaju pri sljedećoj sinhronizaciji ili sa 'ue_sync --images'.",
        )


@admin.register(UESyncLog)
class UESyncLogAdmin(ModelAdmin):
    list_display = ["started_at", "status_badge", "total", "created", "updated", "deactivated", "published", "finished_at"]
    list_filter = ["status"]
    readonly_fields = [f.name for f in UESyncLog._meta.fields]
    actions_list = ["run_sync_now"]

    @display(description="Status", label={"Uspješno": "success", "Greška": "danger", "U toku": "warning"})
    def status_badge(self, obj):
        return obj.get_status_display()

    @action(description="Pokreni sinhronizaciju sada", icon="sync")
    def run_sync_now(self, request):
        if services.start_sync_in_background():
            messages.success(
                request,
                "Sinhronizacija je pokrenuta u pozadini. Za minut-dva osvježi ovu stranicu "
                "da vidiš rezultat (status 'Uspješno').",
            )
        else:
            messages.warning(request, "Sinhronizacija je već u toku. Sačekaj da završi pa osvježi stranicu.")
        return redirect(reverse("admin:ue_b2b_uesynclog_changelist"))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
