"""SVG pomoćni filteri.

svg_scope: daje jedinstvene ID-jeve unutar SVG-a (gradijenti, maske, clipPath…),
da se ista ikona može prikazati više puta na stranici. Bez ovoga browser
koristi definiciju iz prve kopije – a ako je ona u skrivenom meniju,
ikona se ne iscrta.
"""
import re
import zlib

from django import template
from django.utils.safestring import mark_safe

register = template.Library()

_ID_RE = re.compile(r'\bid="([^"]+)"')


@register.filter
def svg_scope(svg, prefix):
    if not svg:
        return ""
    svg = str(svg)
    ids = set(_ID_RE.findall(svg))
    if not ids:
        return mark_safe(svg)
    # prefiks = mjesto prikaza + otisak ikone, pa su ID-jevi jedinstveni i između kategorija
    p = (re.sub(r"[^A-Za-z0-9_-]", "", str(prefix)) or "s") + format(zlib.crc32(svg.encode()), "x")
    for old in sorted(ids, key=len, reverse=True):
        new = f"{p}-{old}"
        esc = re.escape(old)
        svg = re.sub(rf'\bid="{esc}"', f'id="{new}"', svg)
        svg = re.sub(rf"url\(\s*['\"]?#{esc}['\"]?\s*\)", f"url(#{new})", svg)
        svg = re.sub(rf'((?:xlink:)?href)="#{esc}"', rf'\1="#{new}"', svg)
    return mark_safe(svg)
