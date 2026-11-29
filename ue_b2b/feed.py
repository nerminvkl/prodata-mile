"""Preuzimanje i parsiranje UE B2B XML feeda.

Koristi samo standardnu Python biblioteku (urllib + ElementTree), pa ne
treba dodavati nove pakete u pyproject.toml / uv.lock.

VAŽNO: UE link se veže za IP adresu prvog poziva. Feed preuzimaj samo sa
produkcijskog servera. Za lokalni rad koristi --file sa snimljenom kopijom.
"""

import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings


class FeedError(Exception):
    pass


# Mogući nazivi tagova/atributa u feedu za svako polje (mala slova, bez dijakritike).
# Ako UE koristi drugačije nazive, dopuni UE_B2B_FIELD_MAP u settings.py.
DEFAULT_FIELD_MAP = {
    "sku": ["sifra", "sku", "code", "kod", "artikal_id", "id", "product_id", "itemcode", "item_code", "sifra_artikla", "part_number", "partnumber"],
    "name": ["naziv", "name", "title", "naziv_artikla", "productname", "product_name", "opis_kratki"],
    "ean": ["ean", "barcode", "barkod", "bar_code", "ean13", "gtin"],
    "brand": ["proizvodjac", "proizvodac", "brand", "manufacturer", "marka", "vendor", "brend"],
    "category": ["kategorija", "category", "grupa", "group", "categoryname", "category_name", "podkategorija"],
    "price": ["cijena", "cena", "price", "vpc", "nabavna_cijena", "b2b_cijena", "price_b2b", "dealer_price", "partner_price", "cijena_bez_pdv"],
    "retail_price": ["pmpc", "mpc", "mpc_cijena", "retail_price", "rrp", "msrp", "preporucena_cijena", "price_retail", "cijena_mpc"],
    "stock": ["stanje", "kolicina", "stock", "qty", "quantity", "zaliha", "lager", "na_stanju", "dostupno"],
    "image_url": ["slika0", "slika", "image", "image_url", "img", "picture", "photo", "slika_url", "imageurl", "slika1"],
    "description": ["opis", "description", "desc", "specifikacija", "long_description", "opis_dugi"],
}

_TRANSLIT = str.maketrans("čćžšđČĆŽŠĐ", "cczsdCCZSD")


def _norm(tag):
    """'{ns}Šifra-Artikla' -> 'sifra_artikla'"""
    tag = tag.split("}", 1)[-1]
    tag = tag.translate(_TRANSLIT).lower()
    return re.sub(r"[^a-z0-9]+", "_", tag).strip("_")


def get_field_map():
    field_map = {k: list(v) for k, v in DEFAULT_FIELD_MAP.items()}
    for field, names in getattr(settings, "UE_B2B_FIELD_MAP", {}).items():
        if isinstance(names, str):
            names = [names]
        # Nazivi iz settings imaju prednost
        field_map[field] = [_norm(n) for n in names] + field_map.get(field, [])
    return field_map


# ---------------------------------------------------------------- preuzimanje

def fetch_feed(url=None, timeout=180):
    url = url or getattr(settings, "UE_B2B_URL", "")
    if not url:
        raise FeedError("UE_B2B_URL nije postavljen (environment varijabla).")

    req = urllib.request.Request(url, headers={
        "User-Agent": "ProData-B2B-Sync/1.0",
        "Accept": "application/xml, text/xml, */*",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
    except urllib.error.HTTPError as e:
        raise FeedError(f"UE server je vratio HTTP {e.code}. Ako je IP promijenjen, generiši novi link na partnerskom portalu.") from e
    except urllib.error.URLError as e:
        raise FeedError(f"Ne mogu se spojiti na UE: {e.reason}") from e

    head = data[:500].lstrip().lower()
    if not head.startswith(b"<?xml") and not head.startswith(b"<"):
        raise FeedError(f"Odgovor nije XML: {data[:300]!r}")
    if head.startswith(b"<!doctype html") or head.startswith(b"<html"):
        raise FeedError(
            "UE je vratio HTML umjesto XML-a – vjerovatno link nije validan za IP adresu ovog servera. "
            f"Početak odgovora: {data[:300]!r}"
        )
    return data


def save_snapshot(data):
    """Snimi zadnji feed u MEDIA_ROOT/ue_b2b/feed_latest.xml (za --file i debug)."""
    folder = Path(settings.MEDIA_ROOT) / "ue_b2b"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "feed_latest.xml"
    path.write_bytes(data)
    return path


# ---------------------------------------------------------------- parsiranje

def parse_root(data):
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        raise FeedError(f"XML nije validan: {e}") from e


def detect_item_tag(root):
    """Pronađi tag koji predstavlja jedan artikal: najčešći element koji ima djecu."""
    forced = getattr(settings, "UE_B2B_ITEM_TAG", "")
    if forced:
        return forced
    counts = Counter()
    for el in root.iter():
        if el is root:
            continue
        if len(el) >= 2:  # ima bar dva podelementa -> kandidat za "artikal"
            counts[el.tag] += 1
    if not counts:
        # Možda su artikli zapisani kao atributi: <item sifra=".." naziv=".."/>
        for el in root.iter():
            if el is not root and len(el.attrib) >= 2:
                counts[el.tag] += 1
    if not counts:
        raise FeedError("Ne mogu prepoznati element artikla u XML-u. Postavi UE_B2B_ITEM_TAG u settings.")
    return counts.most_common(1)[0][0]


def element_to_dict(el):
    """Pretvori element artikla u ravni dict {normalizovan_tag: tekst}.

    Atributi ulaze kao ključevi; ugniježđeni elementi kao 'roditelj_dijete'.
    Ponovljeni tagovi (npr. više <slika>) skupljaju se u listu.
    """
    out = {}

    def put(key, value):
        if value is None:
            return
        value = value.strip()
        if not value:
            return
        if key in out:
            if not isinstance(out[key], list):
                out[key] = [out[key]]
            out[key].append(value)
        else:
            out[key] = value

    for k, v in el.attrib.items():
        put(_norm(k), v)

    def walk(node, prefix=""):
        for child in node:
            key = _norm(child.tag)
            full = f"{prefix}_{key}" if prefix else key
            for k, v in child.attrib.items():
                put(f"{full}_{_norm(k)}", v)
            if len(child):
                walk(child, full)
            else:
                put(full, child.text)
                if prefix and key != full:
                    # omogući i kratki naziv (npr. 'slika' umjesto 'slike_slika')
                    put(key, child.text)

    walk(el)
    return out


def _first(raw, names):
    for n in names:
        if n in raw:
            val = raw[n]
            return val[0] if isinstance(val, list) else val
    return ""


def parse_decimal(value):
    if value in (None, ""):
        return None
    s = re.sub(r"[^\d,.\-]", "", str(value))
    if not s:
        return None
    if "," in s and "." in s:
        # zadnji separator je decimalni: 1.234,56 ili 1,234.56
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def parse_int(value):
    if value in (None, ""):
        return 0
    s = str(value).strip().lower()
    if s in ("da", "yes", "true", "ima", "na stanju", "dostupno"):
        return 1
    if s in ("ne", "no", "false", "nema"):
        return 0
    s = s.lstrip(">+<")
    d = parse_decimal(s)
    return int(d) if d is not None else 0


def normalize(raw, field_map):
    return {
        "sku": str(_first(raw, field_map["sku"]))[:100],
        "name": str(_first(raw, field_map["name"]))[:500],
        "ean": str(_first(raw, field_map["ean"]))[:50],
        "brand": str(_first(raw, field_map["brand"]))[:200],
        "category": str(_first(raw, field_map["category"]))[:300],
        "price": parse_decimal(_first(raw, field_map["price"])),
        "retail_price": parse_decimal(_first(raw, field_map["retail_price"])),
        "stock": parse_int(_first(raw, field_map["stock"])),
        "image_url": str(_first(raw, field_map["image_url"]))[:1000],
        "description": str(_first(raw, field_map["description"])),
    }


def iter_items(root):
    item_tag = detect_item_tag(root)
    field_map = get_field_map()
    for el in root.iter(item_tag):
        raw = element_to_dict(el)
        yield raw, normalize(raw, field_map)
