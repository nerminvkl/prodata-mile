from .models import Partner

def partners(request):
    return {
        "partner_logos_default": Partner.objects.all()
    }


# ---------------------------------------------------------------- header / navigacija

def _open_status():
    """Tekst za topbar prema radnom vremenu (Pon–Pet 08–16, Sub 08–13)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    now = datetime.now(ZoneInfo("Europe/Sarajevo"))
    hours = {0: (8, 16), 1: (8, 16), 2: (8, 16), 3: (8, 16), 4: (8, 16), 5: (8, 13)}
    today = hours.get(now.weekday())
    if today and today[0] <= now.hour < today[1]:
        return {"open": True, "text": f"Danas otvoreno do {today[1]}h"}
    if today and now.hour < today[0]:
        return {"open": False, "text": f"Otvaramo danas u {today[0]}h"}
    # sljedeći radni dan
    names = ["ponedjeljak", "utorak", "srijedu", "četvrtak", "petak", "subotu", "nedjelju"]
    for i in range(1, 8):
        d = (now.weekday() + i) % 7
        if d in hours:
            when = "sutra" if i == 1 else f"u {names[d]}"
            return {"open": False, "text": f"Zatvoreno · otvaramo {when} u {hours[d][0]}h"}
    return {"open": False, "text": "Zatvoreno"}


def navigation(request):
    from decimal import Decimal

    from django.db.models import Count, Q

    from .models import Category, Product

    cats = list(
        Category.objects.annotate(n=Count("products", filter=Q(products__is_active=True)))
        .filter(n__gt=0)
        .order_by("order", "label")
    )

    cart = request.session.get("cart", {}) or {}
    cart_count = 0
    cart_total = Decimal("0")
    if cart:
        products = Product.objects.in_bulk([int(pid) for pid in cart.keys() if str(pid).isdigit()])
        for pid, qty in cart.items():
            p = products.get(int(pid)) if str(pid).isdigit() else None
            if p:
                cart_count += int(qty)
                cart_total += (p.sale_price if p.is_on_sale else p.price) * int(qty)

    match = getattr(request, "resolver_match", None)
    url_name = match.url_name if match else ""
    category = request.GET.get("category", "")
    if url_name == "catalog" and category == "pos-oprema":
        active = "pos"
    elif url_name in ("catalog", "product_detail"):
        active = "catalog"
    else:
        active = url_name or ""

    return {
        "nav_categories": cats,
        "nav_products_total": sum(c.n for c in cats),
        "nav_cart_count": cart_count,
        "nav_cart_total": cart_total,
        "nav_active": active,
        "nav_open": _open_status(),
    }
