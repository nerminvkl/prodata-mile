from django.shortcuts import render, get_object_or_404
from django.templatetags.static import static
from .models import Category, Product, BlogPost, Partner
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.db.models.functions import Lower
import logging
from django.core.mail import EmailMessage
from .turnstile import verify_turnstile
from .notifications import notify_admin_new_order
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from . import seo

logger = logging.getLogger(__name__)



def home(request):
    context = {
        "categories": Category.objects.all(),
        "recently_added": Product.objects.filter(is_active=True)[:8],
        "featured": Product.objects.filter(is_active=True, is_featured=True)[:8],
        "on_sale": Product.objects.filter(is_active=True, sale_price__isnull=False)[:8],
        "blog_posts": BlogPost.objects.filter(is_published=True)[:3],
        "partners": Partner.objects.all(),
    }
    return render(request, "shop/home.html", context)

CATALOG_SORTS = {
    "novo": ("Najnovije", ["-created_at", "-id"]),
    "cijena_asc": ("Cijena: od najniže", ["eff_price", "name"]),
    "cijena_desc": ("Cijena: od najviše", ["-eff_price", "name"]),
    "naziv": ("Naziv A–Z", [Lower("name")]),
}


def catalog(request):
    from django.db.models.functions import Coalesce

    products = Product.objects.filter(is_active=True).select_related("category")
    category_slug = request.GET.get("category", "").strip()
    brand = request.GET.get("brand", "").strip()
    q = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "novo")
    if sort not in CATALOG_SORTS:
        sort = "novo"

    if q:
        for word in q.split():
            products = products.filter(Q(name__icontains=word) | Q(brand__icontains=word))
    if category_slug:
        products = products.filter(category__slug__in=category_slug.split(","))

    # Brendovi samo iz odabrane kategorije/pretrage, sa brojem proizvoda
    brands = (
        products.exclude(brand="")
        .values("brand")
        .annotate(n=Count("id"))
        .order_by(Lower("brand"))
    )

    if brand:
        products = products.filter(brand=brand)

    products = products.annotate(eff_price=Coalesce("sale_price", "price")).order_by(*CATALOG_SORTS[sort][1])

    paginator = Paginator(products, 48)
    page_obj = paginator.get_page(request.GET.get("page"))

    categories = list(
        Category.objects.annotate(n=Count("products", filter=Q(products__is_active=True)))
        .filter(n__gt=0)
        .order_by("order", "label")
    )
    active_slugs = category_slug.split(",") if category_slug else []
    active_cats = [c for c in categories if c.slug in active_slugs]
    if q:
        title = f"Rezultati za „{q}”"
    elif len(active_cats) == 1:
        title = active_cats[0].label
    elif active_cats:
        title = " · ".join(c.label for c in active_cats[:3])
    else:
        title = "Katalog proizvoda"

    # SEO: kanonska adresa bez sortiranja/brenda; pretraga i brend-filteri se ne indeksiraju
    single_cat = active_cats[0] if len(active_cats) == 1 and not q else None
    canonical = seo.absolute(seo.catalog_path(
        category=category_slug if active_cats and not q else "",
        page=page_obj.number,
    ))
    noindex = bool(q or brand)
    if single_cat:
        meta_description = single_cat.description.strip() or (
            f"{single_cat.label} u ponudi ProData d.o.o. Velika Kladuša — {single_cat.n} proizvoda. "
            "Dostava, garancija i plaćanje pouzećem."
        )
    elif q:
        meta_description = f"Rezultati pretrage za „{q}” — ProData d.o.o. Velika Kladuša."
    else:
        meta_description = (
            "Katalog ProData d.o.o.: laptopi, računari, printeri i toneri, mobiteli, POS oprema i video nadzor. "
            "Dostava u Velikoj Kladuši i okolini, plaćanje pouzećem."
        )

    context = {
        "products": page_obj,
        "page_obj": page_obj,
        "canonical_url": canonical,
        "meta_noindex": noindex,
        "meta_description": meta_description,
        "single_cat": single_cat,
        "categories": categories,
        "active_category": category_slug,
        "active_cats": active_cats,
        "brands": brands,
        "active_brand": brand,
        "q": q,
        "sort": sort,
        "sort_label": CATALOG_SORTS[sort][0],
        "sorts": [(k, v[0]) for k, v in CATALOG_SORTS.items()],
        "catalog_title": title,
        "total_active": sum(c.n for c in categories),
    }
    return render(request, "shop/catalog.html", context)

def product_detail(request, slug):
    product = get_object_or_404(Product.objects.select_related("category", "ue_item"), slug=slug, is_active=True)
    related = []
    if product.category_id:
        related = (
            Product.objects.filter(is_active=True, category_id=product.category_id)
            .exclude(pk=product.pk)
            .select_related("category")
            .order_by("-created_at")[:6]
        )
    og = _product_og(product)
    crumbs = [("Početna", seo.absolute("/")), ("Katalog", seo.absolute(seo.catalog_path()))]
    if product.category:
        crumbs.append((product.category.label, seo.absolute(seo.catalog_path(category=product.category.slug))))
    crumbs.append((product.name, og["url"]))
    return render(request, "shop/product_detail.html", {
        "product": product,
        "og": og,
        "related": related,
        "canonical_url": og["url"],
        "jsonld": [seo.ld_product(product, og), seo.ld_breadcrumbs(crumbs)],
    })


def _product_og(product):
    """Open Graph podaci za dijeljenje proizvoda na Facebooku/Viberu/WhatsAppu."""
    from django.utils.html import strip_tags
    from django.utils.text import Truncator

    base = getattr(settings, "SITE_BASE_URL", "https://www.prodata.ba").rstrip("/")
    image = ""
    if product.image:
        try:
            if product.image.storage.exists(product.image.name):
                image = base + product.image.url
        except Exception:
            pass
    if not image:
        image = base + static("images/heroslika.jpg")

    price = product.sale_price if product.is_on_sale else product.price
    text = " ".join(strip_tags(product.description or "").split())
    # UE opis je često samo ponovljen naziv — tada ga ne koristimo kao opis
    plain = text if text and text.lower() != product.name.lower() else ""
    if plain:
        description = Truncator(plain).chars(150)
    else:
        description = (
            f"{product.name}"
            f"{' — ' + product.brand if product.brand and product.brand.lower() not in product.name.lower() else ''}. "
            "Dostava u Velikoj Kladuši i okolini, garancija, plaćanje pouzećem"
        )
    description = f"{price} KM · {description}"

    return {
        "title": product.name,
        "description": description,
        "image": image,
        "url": base + product.get_absolute_url() if hasattr(product, "get_absolute_url") else f"{base}/katalog/{product.slug}/",
        "price": price,
        "plain_description": Truncator(plain).chars(500) if plain else "",
    }

def pos(request):
    """Stara /pos/ stranica → trajno preusmjerenje na POS kategoriju u katalogu."""
    from django.http import HttpResponsePermanentRedirect

    cat = Category.objects.filter(slug__icontains="pos").order_by("order").first()
    return HttpResponsePermanentRedirect(seo.catalog_path(category=cat.slug) if cat else seo.catalog_path())

def blog_detail(request, slug):
    post = get_object_or_404(BlogPost, slug=slug, is_published=True)
    return render(request, "shop/blog_detail.html", {"post": post})

def servis(request):
    return render(request, "shop/servis.html", {})

def kontakt(request):
    if request.method == 'POST':
        # Honeypot anti-spam
        if request.POST.get('website'):
            logger.warning('Honeypot okinut: %r', request.POST.get('website'))
            return redirect('kontakt')

        if not verify_turnstile(request):
            messages.error(request, 'Potvrda da niste robot nije uspjela. Pokušajte ponovo.')
            return redirect('kontakt')

        name = request.POST.get('name', '').strip()
        contact = request.POST.get('contact', '').strip()
        message = request.POST.get('message', '').strip()

        if not name or not contact or not message:
            messages.error(request, 'Molimo popunite sva polja.')
            return redirect('kontakt')

        email = EmailMessage(
            subject=f'Upit sa web stranice — {name}',
            body=f'Ime: {name}\nKontakt: {contact}\n\nPoruka:\n{message}',
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=['nermin.vkl@gmail.com'],
            reply_to=[contact] if '@' in contact else None,
        )
        try:
            email.send(fail_silently=False)
        except Exception:
            logger.exception('Slanje kontakt maila nije uspjelo')
            messages.error(request, 'Poruka nije poslana. Pokušajte ponovo ili nas pozovite.')
            return redirect('kontakt')

        messages.success(request, 'Vaš upit je uspješno poslan!')
        return redirect('kontakt')

    return render(request, 'shop/kontakt.html', {'turnstile_site_key': settings.TURNSTILE_SITE_KEY, 'jsonld': seo.ld_store()})

def cart(request):
    return render(request, "shop/cart.html", {})

from .models import Category, Product, BlogPost, Partner, HeroSlide, Order, OrderItem
from django.core.mail import send_mail
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect

def cart(request):
    cart = request.session.get('cart', {})
    items = []
    ukupno = 0
    for pid, qty in cart.items():
        try:
            p = Product.objects.select_related('category').get(pk=pid)
            cijena = p.sale_price if p.is_on_sale else p.price
            items.append({'product': p, 'kolicina': qty, 'cijena': cijena, 'subtotal': cijena * qty})
            ukupno += cijena * qty
        except Product.DoesNotExist:
            pass
    broj_artikala = sum(int(i['kolicina']) for i in items)
    n10, n100 = broj_artikala % 10, broj_artikala % 100
    if n10 == 1 and n100 != 11:
        artikal_rijec = 'artikal'
    elif 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        artikal_rijec = 'artikla'
    else:
        artikal_rijec = 'artikala'
    return render(request, 'shop/cart.html', {'items': items, 'ukupno': ukupno, 'broj_artikala': broj_artikala, 'artikal_rijec': artikal_rijec})

def _safe_back(request, fallback):
    """Povratak na stranicu sa koje je kupac došao — samo unutar našeg sajta."""
    nxt = request.POST.get("next") or request.META.get("HTTP_REFERER", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(nxt)
    return redirect(fallback)


# Korpa: samo POST (CSRF zaštita; pretraživači ne prate POST forme)

@require_POST
def add_to_cart(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    cart = request.session.get('cart', {})
    try:
        qty = max(1, min(int(request.POST.get('qty', 1)), 99))
    except (TypeError, ValueError):
        qty = 1
    cart[str(product.pk)] = cart.get(str(product.pk), 0) + qty
    request.session['cart'] = cart
    if request.POST.get('from') == 'cart':
        return redirect('cart')
    messages.success(request, 'Proizvod dodan u korpu.')
    return _safe_back(request, 'home')

@require_POST
def remove_from_cart(request, pk):
    cart = request.session.get('cart', {})
    cart.pop(str(pk), None)
    request.session['cart'] = cart
    return redirect('cart')

@require_POST
def decrease_cart(request, pk):
    cart = request.session.get('cart', {})
    key = str(pk)
    if key in cart:
        cart[key] = int(cart[key]) - 1
        if cart[key] <= 0:
            cart.pop(key)
    request.session['cart'] = cart
    return redirect('cart')

def checkout(request):
    cart = request.session.get('cart', {})
    if not cart:
        return redirect('cart')

    items = []
    ukupno = 0
    for pid, qty in cart.items():
        try:
            p = Product.objects.get(pk=pid)
            cijena = p.sale_price if p.is_on_sale else p.price
            items.append({'product': p, 'kolicina': qty, 'cijena': cijena, 'subtotal': cijena * qty})
            ukupno += cijena * qty
        except Product.DoesNotExist:
            pass

    if request.method == 'POST':
        order = Order.objects.create(
            ime=request.POST.get('ime'),
            prezime=request.POST.get('prezime'),
            telefon=request.POST.get('telefon'),
            email=request.POST.get('email', ''),
            adresa=request.POST.get('adresa'),
            napomena=request.POST.get('napomena', ''),
        )
        for item in items:
            OrderItem.objects.create(
                order=order,
                product=item['product'],
                naziv=item['product'].name,
                cijena=item['cijena'],
                kolicina=item['kolicina'],
            )

        stavke_txt = '\n'.join([
            f"- {oi.naziv} x{oi.kolicina} = {oi.cijena * oi.kolicina} KM"
            for oi in order.stavke.all()
        ])

        # Email adminu (greške se upisuju u log)
        notify_admin_new_order(order, request)

        # Email kupcu (ako je unio email)
        if order.email:
            send_mail(
                subject=f'Potvrda narudžbe #{order.pk} — ProData d.o.o.',
                message=f'''Poštovani {order.ime} {order.prezime},

Hvala na narudžbi! Primili smo vašu narudžbu i kontaktiraćemo vas u najkraćem roku.

Vaša narudžba #{order.pk}:
{stavke_txt}

Ukupno: {order.ukupno()} KM
Adresa dostave: {order.adresa}
{f"Napomena: {order.napomena}" if order.napomena else ""}

Za pitanja nas kontaktirajte:
Tel: +387 37 770-079
Mobitel: +387 61 231-363
Email: prodata.d.o.o@gmail.com

ProData d.o.o.
Ulica Mahmuta Zulića 11, 77 230 Velika Kladuša
''',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[order.email],
                fail_silently=True,
            )

        request.session['cart'] = {}
        return redirect('order_success')

    return render(request, 'shop/checkout.html', {'items': items, 'ukupno': ukupno})


def order_success(request):
    return render(request, 'shop/order_success.html', {})

from django.http import JsonResponse

def search_ajax(request):
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'results': []})
    products = Product.objects.filter(is_active=True).filter(
    Q(name__icontains=q) | Q(brand__icontains=q)
    )[:8]
    results = []
    for p in products:
        results.append({
            'name': p.name,
            'price': str(p.sale_price if p.is_on_sale else p.price),
            'url': f'/katalog/{p.slug}/',
            'image': p.image.url if p.image else static('images/nema-slike.svg'),
            'category': str(p.category) if p.category else '',
            'brand': p.brand,
        })
    return JsonResponse({'results': results})