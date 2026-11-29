"""Sinhronizacija UE feeda u bazu i objava artikala u shop."""

import logging
import threading
import urllib.parse
import urllib.request
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.utils import timezone
from django.utils.text import slugify

from shop.models import Product

from . import feed
from .models import UECategoryMap, UEProduct, UESyncLog

log = logging.getLogger(__name__)

TRACKED_FIELDS = ["name", "ean", "brand", "category", "price", "retail_price", "stock", "image_url", "description"]


# ---------------------------------------------------------------- cijene

def _setting(name, default):
    return getattr(settings, name, default)


def calculate_shop_price(item):
    """MPC za shop.

    - Ako UE šalje MPC i UE_B2B_USE_UE_RETAIL=True -> koristi UE MPC.
    - Inače nabavna * (1 + marža%) * (1 + PDV%) zaokruženo.
    """
    if _setting("UE_B2B_USE_UE_RETAIL", True) and item.retail_price:
        return item.retail_price
    if item.price is None:
        return None
    markup = Decimal(str(_setting("UE_B2B_MARKUP_PERCENT", 15)))
    vat = Decimal(str(_setting("UE_B2B_VAT_PERCENT", 17))) if _setting("UE_B2B_PRICE_WITHOUT_VAT", True) else Decimal(0)
    price = item.price * (1 + markup / 100) * (1 + vat / 100)
    step = Decimal(str(_setting("UE_B2B_ROUND_TO", "0.10")))
    return (price / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step


def _is_available(item):
    return item.is_active and item.stock > 0


# ---------------------------------------------------------------- objava u shop

def _unique_slug(name, sku):
    base = slugify(f"{name}-{sku}")[:190] or slugify(sku) or "artikal"
    slug, n = base, 1
    while Product.objects.filter(slug=slug).exists():
        n += 1
        slug = f"{base}-{n}"
    return slug


def _image_ext(content, ctype):
    """Prepoznaj format slike po sadržaju (server ponekad šalje pogrešan Content-Type)."""
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith(b"\x89PNG"):
        return "png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if ctype.startswith("image/"):
        return {"image/png": "png", "image/webp": "webp", "image/gif": "gif"}.get(ctype.split(";")[0], "jpg")
    return None


def image_missing(product):
    """True ako proizvod nema sliku ili fajl slike ne postoji na disku (npr. nakon redeploya)."""
    if not product.image:
        return True
    try:
        return not product.image.storage.exists(product.image.name)
    except Exception:
        return True


def _download_image(product, url, force=False):
    """Preuzmi sliku sa UE i postavi je proizvodu. Vraća True ako je slika postavljena."""
    if not url:
        return False
    if not force and not image_missing(product):
        return False
    safe_url = urllib.parse.quote(url.strip(), safe=":/?&=%#+,;@!$'()*~")
    try:
        req = urllib.request.Request(safe_url, headers={
            "User-Agent": "Mozilla/5.0 (ProData-B2B-Sync/1.0)",
            "Accept": "image/*,*/*;q=0.8",
            "Referer": "https://www.ue.ba/",
        })
        with urllib.request.urlopen(req, timeout=30) as resp:
            content = resp.read()
            ctype = resp.headers.get("Content-Type", "")
        ext = _image_ext(content, ctype) if content else None
        if not ext:
            log.warning("UE slika nije slika (%s, Content-Type=%s)", url, ctype)
            return False
        product.image.save(f"ue-{slugify(product.name)[:60]}.{ext}", ContentFile(content), save=True)
        return True
    except Exception as e:  # slika nije kritična
        log.warning("UE slika nije preuzeta (%s): %s", url, e)
        return False


def fill_missing_images(limit=300, stdout=None):
    """Ponovo preuzmi slike za objavljene proizvode koji je nemaju (ili im je fajl nestao)."""
    fixed = tried = 0
    items = (
        UEProduct.objects.filter(product__isnull=False, is_active=True)
        .exclude(image_url="")
        .select_related("product")
    )
    for item in items.iterator():
        if tried >= limit:
            break
        if not image_missing(item.product):
            continue
        tried += 1
        if _download_image(item.product, item.image_url, force=True):
            fixed += 1
    if stdout and tried:
        stdout.write(f"Slike: pokušano {tried}, preuzeto {fixed}")
    return fixed, tried


def publish_item(item, download_image=True):
    """Kreiraj ili ažuriraj shop.Product za dati UE artikal. Vraća (product, created)."""
    price = calculate_shop_price(item)
    if price is None:
        return None, False

    mapping = UECategoryMap.objects.filter(ue_category=item.category).select_related("category").first()
    category = mapping.category if mapping else None

    if item.product_id:
        product = item.product
        product.price = price
        product.is_active = _is_available(item)
        if category and not product.category_id:
            product.category = category
        product.save(update_fields=["price", "is_active", "category", "updated_at"])
        created = False
    else:
        product = Product.objects.create(
            name=item.name[:200] or item.sku,
            slug=_unique_slug(item.name, item.sku),
            brand=item.brand[:100],
            description=item.description,
            price=price,
            category=category,
            is_active=_is_available(item),
        )
        item.product = product
        item.save(update_fields=["product"])
        created = True

    if download_image:
        _download_image(product, item.image_url)
    return product, created


def refresh_linked_product(item):
    """Ažuriraj cijenu i dostupnost već povezanog proizvoda (bez diranja naziva/opisa)."""
    product = item.product
    if not product:
        return False
    changed = []
    if _setting("UE_B2B_AUTO_UPDATE_PRICES", True):
        price = calculate_shop_price(item)
        if price is not None and product.price != price:
            product.price = price
            changed.append("price")
    if _setting("UE_B2B_HIDE_OUT_OF_STOCK", True):
        active = _is_available(item)
        if product.is_active != active:
            product.is_active = active
            changed.append("is_active")
    if changed:
        product.save(update_fields=changed + ["updated_at"])
    return bool(changed)


# ---------------------------------------------------------------- pozadinsko pokretanje

_bg_lock = threading.Lock()


def start_sync_in_background():
    """Pokreni run_sync u posebnoj niti (za dugme u adminu).

    Vraća False ako sinhronizacija već radi (u ovom procesu ili je u bazi
    zapis 'U toku' mlađi od 30 minuta, npr. iz cron-a).
    """
    recent = timezone.now() - timedelta(minutes=30)
    if UESyncLog.objects.filter(status=UESyncLog.STATUS_RUNNING, started_at__gte=recent).exists():
        return False
    if not _bg_lock.acquire(blocking=False):
        return False

    def worker():
        try:
            run_sync()
        except Exception:
            log.exception("UE sinhronizacija u pozadini nije uspjela")
        finally:
            connection.close()
            _bg_lock.release()

    threading.Thread(target=worker, name="ue-sync", daemon=True).start()
    return True


# ---------------------------------------------------------------- sinhronizacija

def run_sync(data=None, dry_run=False, stdout=None):
    """Preuzmi (ili koristi proslijeđeni) feed i upiši ga u bazu.

    data: bytes XML-a; ako je None, feed se preuzima sa UE_B2B_URL.
    """
    def say(msg):
        if stdout:
            stdout.write(msg)
        log.info(msg)

    sync_log = None if dry_run else UESyncLog.objects.create()
    try:
        if data is None:
            data = feed.fetch_feed()
            path = feed.save_snapshot(data)
            say(f"Feed preuzet ({len(data) / 1024:.0f} KB), kopija: {path}")

        root = feed.parse_root(data)
        say(f"Element artikla: <{feed.detect_item_tag(root)}>")

        stats = dict(total=0, created=0, updated=0, skipped=0, deactivated=0, published=0)
        seen = set()
        categories = {}
        existing = {p.sku: p for p in UEProduct.objects.select_related("product")}

        with transaction.atomic():
            for raw, row in feed.iter_items(root):
                stats["total"] += 1
                sku = row["sku"]
                if not sku or sku in seen:
                    stats["skipped"] += 1
                    continue
                seen.add(sku)
                if row["category"]:
                    categories[row["category"]] = categories.get(row["category"], 0) + 1
                if dry_run:
                    continue

                item = existing.get(sku)
                if item is None:
                    item = UEProduct.objects.create(raw=raw, is_active=True, **row)
                    stats["created"] += 1
                else:
                    changed = [f for f in TRACKED_FIELDS if getattr(item, f) != row[f]]
                    if changed or not item.is_active or item.raw != raw:
                        for f in TRACKED_FIELDS:
                            setattr(item, f, row[f])
                        item.raw = raw
                        item.is_active = True
                        item.save()
                        stats["updated"] += 1
                    else:
                        item.save(update_fields=["last_seen"])

                if item.product_id:
                    refresh_linked_product(item)

            if not dry_run:
                # Artikli koji su nestali iz feeda
                gone = UEProduct.objects.filter(is_active=True).exclude(sku__in=seen)
                active_before = UEProduct.objects.filter(is_active=True).count()
                if active_before and len(seen) < active_before * 0.5:
                    # Zaštita: ako je feed upola manji nego inače, vjerovatno je nepotpun
                    say(f"UPOZORENJE: feed ima {len(seen)} artikala, a aktivnih je {active_before} – deaktivacija preskočena.")
                    gone = gone.none()
                for item in gone.select_related("product"):
                    item.is_active = False
                    item.save(update_fields=["is_active", "last_seen"])
                    if item.product_id and _setting("UE_B2B_HIDE_OUT_OF_STOCK", True):
                        Product.objects.filter(pk=item.product_id).update(is_active=False)
                    stats["deactivated"] += 1

                # Kategorije za mapiranje
                for name, count in categories.items():
                    UECategoryMap.objects.update_or_create(ue_category=name, defaults={"items_count": count})

        # Automatska objava novih artikala iz kategorija sa auto_publish (van transakcije – skida slike)
        if not dry_run:
            auto_cats = list(UECategoryMap.objects.filter(auto_publish=True).values_list("ue_category", flat=True))
            if auto_cats:
                for item in UEProduct.objects.filter(category__in=auto_cats, product__isnull=True, is_active=True, stock__gt=0):
                    _, created = publish_item(item)
                    stats["published"] += int(created)

            # Slike koje fale (neuspjelo preuzimanje ili obrisane pri redeployu)
            fill_missing_images(stdout=stdout)

        if stats["total"] == 0:
            raise feed.FeedError("Feed ne sadrži nijedan artikal.")

        summary = (
            f"Ukupno {stats['total']}, novih {stats['created']}, ažuriranih {stats['updated']}, "
            f"nestalo {stats['deactivated']}, objavljeno {stats['published']}, preskočeno {stats['skipped']}"
        )
        say(summary)
        if sync_log:
            for k, v in stats.items():
                setattr(sync_log, k, v)
            sync_log.status = UESyncLog.STATUS_OK
            sync_log.message = summary
            sync_log.finished_at = timezone.now()
            sync_log.save()
        return stats

    except Exception as e:
        if sync_log:
            sync_log.status = UESyncLog.STATUS_ERROR
            sync_log.message = str(e)
            sync_log.finished_at = timezone.now()
            sync_log.save()
        raise
