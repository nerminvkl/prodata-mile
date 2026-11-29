"""Cloudflare Turnstile – provjera na serveru.

Ključeve dobiješ na dash.cloudflare.com -> Turnstile -> Add site (domena prodata.ba).
Postavi ih kao environment varijable TURNSTILE_SITE_KEY i TURNSTILE_SECRET_KEY.
Ako ključevi nisu postavljeni (npr. lokalno), provjera se preskače.
"""

import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def _client_ip(request):
    for header in ("HTTP_CF_CONNECTING_IP", "HTTP_X_FORWARDED_FOR", "HTTP_X_REAL_IP"):
        value = request.META.get(header)
        if value:
            return value.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def verify_turnstile(request):
    secret = getattr(settings, "TURNSTILE_SECRET_KEY", "")
    if not secret:
        return True  # Turnstile nije podešen -> ne blokiraj formu

    token = request.POST.get("cf-turnstile-response", "")
    if not token:
        return False

    data = urllib.parse.urlencode({
        "secret": secret,
        "response": token,
        "remoteip": _client_ip(request),
    }).encode()
    try:
        with urllib.request.urlopen(VERIFY_URL, data=data, timeout=10) as resp:
            result = json.loads(resp.read().decode())
    except Exception:
        logger.exception("Turnstile provjera nije dostupna")
        return False

    if not result.get("success"):
        logger.warning("Turnstile odbio zahtjev: %s", result.get("error-codes"))
        return False
    return True
