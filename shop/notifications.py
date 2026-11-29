"""Obavijesti o novim narudžbama: email + oznaka/obavijest u adminu."""

import logging

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.mail import send_mail
from django.http import JsonResponse
from django.urls import reverse

from .models import Order

logger = logging.getLogger(__name__)


def _recipients():
    emails = getattr(settings, "ORDER_NOTIFY_EMAILS", None) or [settings.DEFAULT_FROM_EMAIL]
    return [e.strip() for e in emails if e and e.strip()]


def notify_admin_new_order(order, request=None):
    """Pošalji mail o novoj narudžbi. Vraća True ako je poslano; greška se upisuje u log."""
    stavke = order.stavke.all()
    stavke_txt = "\n".join(f"- {oi.naziv} x{oi.kolicina} = {oi.cijena * oi.kolicina} KM" for oi in stavke)
    path = reverse("admin:shop_order_change", args=[order.pk])
    admin_url = request.build_absolute_uri(path) if request else f"https://www.prodata.ba{path}"

    body = f"""Nova narudžba primljena!

Kupac: {order.ime} {order.prezime}
Telefon: {order.telefon}
Email: {order.email or '-'}
Adresa: {order.adresa}
Napomena: {order.napomena or '-'}

Stavke:
{stavke_txt}

Ukupno: {order.ukupno()} KM

Otvori u adminu: {admin_url}
"""
    try:
        send_mail(
            subject=f"🛒 Nova narudžba #{order.pk} — {order.ime} {order.prezime} ({order.ukupno()} KM)",
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=_recipients(),
            fail_silently=False,
        )
        return True
    except Exception:
        logger.exception("Mail o novoj narudžbi #%s nije poslan", order.pk)
        return False


# ---------------------------------------------------------------- admin (Unfold)

def new_orders_count():
    return Order.objects.filter(status="nova").count()


def new_orders_badge(request):
    """Broj novih narudžbi pored 'Narudžbe' u meniju admina."""
    n = new_orders_count()
    return str(n) if n else ""


def _plural(n):
    if n % 10 == 1 and n % 100 != 11:
        return "nova narudžba"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "nove narudžbe"
    return "novih narudžbi"


def environment_callback(request):
    """Oznaka u zaglavlju admina, npr. '🛒 3 nove narudžbe'."""
    n = new_orders_count()
    if n:
        return [f"🛒 {n} {_plural(n)}", "danger"]
    return None


def environment_title_prefix(request):
    """Broj novih narudžbi u naslovu taba, npr. '(3)'."""
    n = new_orders_count()
    return f"({n})" if n else None


@staff_member_required
def new_orders_status(request):
    """JSON za admin-orders.js (provjera novih narudžbi svakih 30 s)."""
    qs = Order.objects.filter(status="nova").order_by("-pk")
    latest = qs.first()
    data = {"count": qs.count(), "latest_id": latest.pk if latest else 0}
    if latest:
        data["latest"] = {
            "id": latest.pk,
            "kupac": f"{latest.ime} {latest.prezime}",
            "ukupno": str(latest.ukupno()),
            "url": reverse("admin:shop_order_change", args=[latest.pk]),
        }
    data["list_url"] = reverse("admin:shop_order_changelist") + "?status__exact=nova"
    return JsonResponse(data)
