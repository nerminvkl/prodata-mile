"""SEO: robots.txt, sitemap.xml, canonical adrese i strukturirani podaci (JSON-LD)."""

from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Count, Q
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_GET

from .models import Category, Product


def base_url():
    return getattr(settings, "SITE_BASE_URL", "https://www.prodata.ba").rstrip("/")


def absolute(path):
    return base_url() + path


# ------------------------------------------------------------------ robots.txt

ROBOTS_DISALLOW = ["/korpa/", "/naruci/", "/accounts/", "/search/"]


@require_GET
def robots_txt(request):
    lines = ["User-agent: *"]
    lines += [f"Disallow: {p}" for p in ROBOTS_DISALLOW]
    lines += ["", f"Sitemap: {absolute(reverse('sitemap_xml'))}", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


# ------------------------------------------------------------------ sitemap.xml

@require_GET
@cache_page(60 * 60)
def sitemap_xml(request):
    urls = [
        {"loc": absolute(reverse("home")), "lastmod": None},
        {"loc": absolute(reverse("catalog")), "lastmod": None},
        {"loc": absolute(reverse("servis")), "lastmod": None},
        {"loc": absolute(reverse("kontakt")), "lastmod": None},
    ]
    categories = (
        Category.objects.annotate(n=Count("products", filter=Q(products__is_active=True)))
        .filter(n__gt=0)
        .order_by("order", "label")
    )
    for c in categories:
        urls.append({"loc": absolute(catalog_path(category=c.slug)), "lastmod": None})
    products = Product.objects.filter(is_active=True).only("slug", "updated_at").order_by("-updated_at")
    for p in products.iterator(chunk_size=500):
        urls.append({
            "loc": absolute(reverse("product_detail", args=[p.slug])),
            "lastmod": p.updated_at.date().isoformat() if p.updated_at else None,
        })
    xml = render_to_string("seo/sitemap.xml", {"urls": urls})
    return HttpResponse(xml, content_type="application/xml; charset=utf-8")


# ------------------------------------------------------------------ canonical

def catalog_path(category="", page=1):
    """Kanonska adresa kataloga: samo kategorija i stranica (bez sortiranja, brenda, pretrage)."""
    params = {}
    if category:
        params["category"] = category
    if page and int(page) > 1:
        params["page"] = int(page)
    path = reverse("catalog")
    return f"{path}?{urlencode(params)}" if params else path


# ------------------------------------------------------------------ JSON-LD

STORE = {
    "name": "ProData d.o.o.",
    "street": "Mahmuta Zulića 11",
    "city": "Velika Kladuša",
    "postal": "77230",
    "country": "BA",
    "phone": "+38737770079",
    "mobile": "+38761231363",
    "email": "prodatadoo@gmail.com",
}


def ld_store():
    return {
        "@context": "https://schema.org",
        "@type": "ElectronicsStore",
        "@id": absolute("/#store"),
        "name": STORE["name"],
        "url": absolute("/"),
        "logo": absolute(static("images/prodatalogonovi.png")),
        "image": absolute(static("images/heroslika.jpg")),
        "description": "Prodaja i servis IT opreme, POS kasa, fiskalnih sistema i video nadzora u Velikoj Kladuši.",
        "telephone": STORE["phone"],
        "email": STORE["email"],
        "address": {
            "@type": "PostalAddress",
            "streetAddress": STORE["street"],
            "addressLocality": STORE["city"],
            "postalCode": STORE["postal"],
            "addressCountry": STORE["country"],
        },
        "openingHoursSpecification": [
            {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                "opens": "08:00",
                "closes": "16:00",
            },
            {"@type": "OpeningHoursSpecification", "dayOfWeek": "Saturday", "opens": "08:00", "closes": "13:00"},
        ],
        "contactPoint": [
            {"@type": "ContactPoint", "telephone": STORE["phone"], "contactType": "customer service", "areaServed": "BA"},
            {"@type": "ContactPoint", "telephone": STORE["mobile"], "contactType": "sales", "areaServed": "BA"},
        ],
        "areaServed": "Velika Kladuša",
        "currenciesAccepted": "BAM",
        "paymentAccepted": "Cash",
    }


def ld_product(product, og):
    price = product.sale_price if product.is_on_sale else product.price
    url = absolute(reverse("product_detail", args=[product.slug]))
    availability = "https://schema.org/InStock"
    ue = getattr(product, "ue_item", None) if hasattr(product, "ue_item") else None
    if ue is not None and ue.stock <= 0:
        availability = "https://schema.org/BackOrder"
    data = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": product.name,
        "url": url,
        "image": [og["image"]],
        "description": og["plain_description"] or product.name,
        "offers": {
            "@type": "Offer",
            "url": url,
            "priceCurrency": "BAM",
            "price": f"{price:.2f}",
            "availability": availability,
            "itemCondition": "https://schema.org/NewCondition",
            "seller": {"@id": absolute("/#store")},
        },
    }
    if product.brand:
        data["brand"] = {"@type": "Brand", "name": product.brand}
    if ue is not None:
        data["sku"] = ue.sku
        if ue.ean:
            data["gtin"] = ue.ean
    else:
        data["sku"] = str(product.pk)
    return data


def ld_breadcrumbs(items):
    """items: [(naziv, apsolutni_url), ...]"""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": url}
            for i, (name, url) in enumerate(items, start=1)
        ],
    }
