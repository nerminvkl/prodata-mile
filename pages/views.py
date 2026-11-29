from django.views.generic import TemplateView
from shop.models import Category, Product, BlogPost, Partner, HeroSlide


# Sekcije na početnoj: (naslov, ključne riječi u slugu kategorije, uključi i dodatke/opremu)
HOME_SECTIONS = [
    ("Laptopi", ["laptop"], False),
    ("Računari", ["racunar"], False),
    ("Printeri i toneri", ["printer", "toner", "tint", "kertridz", "kartridz", "ketridz"], False),
    ("Mobilni telefoni i oprema", ["mobiln", "mobitel", "smartphone"], True),
]

# Kategorije čiji slug sadrži neku od ovih riječi su dodaci / potrošni materijal
# i ne prikazuju se u sekcijama (npr. "maske-za-mobitele", "laptop-torbe").
HOME_EXCLUDE_WORDS = [
    "dodac", "oprem", "torb", "ruksak", "mask", "futrol", "zastit", "folij",
    "punjac", "kabl", "adapter", "baterij", "olovk", "stilus", "pen",
    "papir", "drzac", "nosac",
    "postolj", "hladnjak", "dijelov", "rezervn",
    "periferij", "pribor", "memorij", "tastatur", "torbic", "komponent",
]


def _section_categories():
    """Vrati {naslov sekcije: [kategorije]}.

    Kategorija koja odgovara u više sekcija (npr. "dodaci-za-laptope-i-racunare")
    ili sadrži riječ iz HOME_EXCLUDE_WORDS ne ide ni u jednu sekciju.
    """
    result = {title: [] for title, _, _ in HOME_SECTIONS}
    for cat in Category.objects.all():
        slug = cat.slug.lower()
        is_accessory = any(w in slug for w in HOME_EXCLUDE_WORDS)
        matches = [
            title for title, kws, with_accessories in HOME_SECTIONS
            if any(kw in slug for kw in kws) and (with_accessories or not is_accessory)
        ]
        if len(matches) == 1:
            result[matches[0]].append(cat)
    return result


def build_home_sections(limit=5):
    sections = []
    cats_by_section = _section_categories()
    for title, keywords, _ in HOME_SECTIONS:
        cats = cats_by_section[title]
        if not cats:
            continue
        products = (
            Product.objects.filter(is_active=True, category__in=cats)
            .select_related("category")
            .order_by("-created_at")[:limit]
        )
        if products:
            # Ikona od glavne kategorije sekcije: prednost ima kategorija koja odgovara
            # prvoj ključnoj riječi (npr. "printer" prije "toner"), pa ona čiji slug
            # počinje tom riječju, pa najkraći slug.
            def icon_rank(c):
                idx = next((i for i, kw in enumerate(keywords) if kw in c.slug), len(keywords))
                starts = c.slug.startswith(keywords[idx]) if idx < len(keywords) else False
                return (idx, not starts, len(c.slug), c.order)

            cats_with_icon = sorted((c for c in cats if c.icon_svg.strip()), key=icon_rank)
            sections.append({
                "title": title,
                "products": products,
                "category_param": ",".join(c.slug for c in cats),
                "icon": cats_with_icon[0].icon_svg if cats_with_icon else "",
            })
    return sections


class HomePageView(TemplateView):
    template_name = "pages/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["categories"] = Category.objects.all()
        ctx["recently_added"] = Product.objects.filter(is_active=True)[:5]
        ctx["home_sections"] = build_home_sections()
        ctx["pos_category"] = Category.objects.filter(slug__icontains="pos").order_by("order").first()
        ctx["blog_posts"] = BlogPost.objects.filter(is_published=True)[:3]
        ctx["partners"] = Partner.objects.all()
        ctx["hero_slides"] = HeroSlide.objects.filter(is_active=True)
        ctx["partner_logos_default"] = Partner.objects.all()
        return ctx


class AboutPageView(TemplateView):
    template_name = "pages/about.html"
