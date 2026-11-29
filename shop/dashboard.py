"""Kontrolna tabla admina (Unfold DASHBOARD_CALLBACK → templates/admin/index.html)."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncDate
from django.urls import reverse
from django.utils import timezone

from .models import Order, Product

DANI = ["ponedjeljak", "utorak", "srijeda", "četvrtak", "petak", "subota", "nedjelja"]
MJESECI = ["januar", "februar", "mart", "april", "maj", "juni", "juli", "august",
           "septembar", "oktobar", "novembar", "decembar"]
MJESECI_GEN = ["januara", "februara", "marta", "aprila", "maja", "juna", "jula", "augusta",
               "septembra", "oktobra", "novembra", "decembra"]

STATUS_TONE = {"nova": "b", "u_pripremi": "o", "poslano": "o", "isporucena": "g", "otkazana": "r"}


def _promet(qs):
    total = qs.exclude(status="otkazana").aggregate(
        s=Sum(ExpressionWrapper(F("stavke__cijena") * F("stavke__kolicina"),
                                output_field=DecimalField(max_digits=14, decimal_places=2)))
    )["s"]
    return total or Decimal("0")


def _km(value):
    """1234.5 → '1.234,50' (bosanski zapis)."""
    s = f"{Decimal(value):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _broj(n):
    return f"{n:,}".replace(",", ".")


def dashboard_callback(request, context):
    now = timezone.localtime()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_month_end = month_start
    prev_month_start = (month_start - timedelta(days=1)).replace(day=1)

    orders = Order.objects.all()
    promet = _promet(orders.filter(created_at__gte=month_start))
    promet_prev = _promet(orders.filter(created_at__gte=prev_month_start, created_at__lt=prev_month_end))
    trend = None
    if promet_prev:
        trend = round((promet - promet_prev) / promet_prev * 100)

    products = Product.objects.all()
    active = products.filter(is_active=True)
    no_image = active.filter(Q(image="") | Q(image__isnull=True)).count()
    no_category = products.filter(category__isnull=True).count()

    # Grafikon: narudžbe po danu za zadnjih 30 dana
    start = (now - timedelta(days=29)).date()
    per_day = dict(
        orders.filter(created_at__date__gte=start)
        .annotate(d=TruncDate("created_at", tzinfo=now.tzinfo))
        .values_list("d").annotate(n=Count("id")).values_list("d", "n")
    )
    days = [start + timedelta(days=i) for i in range(30)]
    counts = [per_day.get(d, 0) for d in days]
    peak = max(counts) or 1
    chart = [
        {
            "h": round(6 + (c / peak) * 150) if c else 4,
            "n": c,
            "label": f"{d.day}. {MJESECI[d.month - 1][:3]}",
            "recent": i >= 23,
        }
        for i, (d, c) in enumerate(zip(days, counts))
    ]

    latest = []
    for o in orders.order_by("-created_at").prefetch_related("stavke")[:8]:
        stavke = list(o.stavke.all())
        opis = ", ".join(f"{s.kolicina}× {s.naziv}" for s in stavke[:2])
        if len(stavke) > 2:
            opis += f" (+{len(stavke) - 2})"
        latest.append({
            "id": o.pk,
            "kupac": f"{o.ime} {o.prezime}",
            "opis": opis,
            "status": o.get_status_display(),
            "tone": STATUS_TONE.get(o.status, "n"),
            "ukupno": _km(sum((s.cijena * s.kolicina for s in stavke), Decimal("0"))),
            "vrijeme": timezone.localtime(o.created_at),
            "url": reverse("admin:shop_order_change", args=[o.pk]),
        })

    # UE sinhronizacija (aplikacija može ne postojati u nekim okruženjima)
    ue = None
    try:
        from ue_b2b.models import UECategoryMap, UESyncLog

        log = UESyncLog.objects.order_by("-started_at").first()
        ue = {
            "log": log,
            "unmapped": UECategoryMap.objects.filter(category__isnull=True).count(),
            "run_url": reverse("admin:ue_b2b_uesynclog_run_sync_now"),
            "logs_url": reverse("admin:ue_b2b_uesynclog_changelist"),
            "map_url": reverse("admin:ue_b2b_uecategorymap_changelist") + "?category__isempty=1",
        }
    except Exception:  # noqa: BLE001
        ue = None

    hour = now.hour
    pozdrav = "Dobro jutro" if hour < 11 else ("Dobar dan" if hour < 18 else "Dobro veče")
    user = request.user
    ime = (user.first_name or user.get_username()).strip()

    product_url = reverse("admin:shop_product_changelist")
    order_url = reverse("admin:shop_order_changelist")
    stale = orders.filter(status="nova", created_at__lt=now - timedelta(days=2)).count()

    context.update({
        "pd_pozdrav": f"{pozdrav}, {ime}",
        "pd_datum": f"{DANI[now.weekday()]}, {now.day}. {MJESECI_GEN[now.month - 1]} {now.year}.",
        "pd_new_orders": orders.filter(status="nova").count(),
        "pd_promet": _km(promet),
        "pd_trend": trend,
        "pd_mjesec_prev": MJESECI[prev_month_start.month - 1],
        "pd_active": _broj(active.count()),
        "pd_total": _broj(products.count()),
        "pd_attention": no_image + no_category,
        "pd_no_image": no_image,
        "pd_no_category": no_category,
        "pd_stale": stale,
        "pd_chart": chart,
        "pd_chart_first": chart[0]["label"],
        "pd_chart_last": chart[-1]["label"],
        "pd_chart_total": sum(counts),
        "pd_latest": latest,
        "pd_ue": ue,
        "pd_urls": {
            "orders": order_url,
            "orders_new": order_url + "?status__exact=nova",
            "products": product_url,
            "no_image": product_url + "?nedostaje=slika",
            "no_category": product_url + "?nedostaje=kategorija",
            "active": product_url + "?is_active__exact=1",
        },
    })
    return context
