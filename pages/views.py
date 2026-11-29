from django.db.models import Q
from django.views.generic import TemplateView
from shop.models import Category, Product, BlogPost, Partner, HeroSlide


# Sekcije na početnoj: (naslov, ključne riječi koje se traže u slugu kategorije)
HOME_SECTIONS = [
    ("Laptopi", ["laptop"]),
    ("Računari", ["racunar"]),
    ("Printeri", ["printer"]),
    ("Mobilni telefoni", ["mobiln"]),
]


def build_home_sections(limit=5):
    sections = []
    for title, keywords in HOME_SECTIONS:
        q = Q()
        for kw in keywords:
            q |= Q(slug__icontains=kw)
        cats = list(Category.objects.filter(q))
        if not cats:
            continue
        products = (
            Product.objects.filter(is_active=True, category__in=cats)
            .select_related("category")
            .order_by("-created_at")[:limit]
        )
        if products:
            sections.append({
                "title": title,
                "products": products,
                "category_param": ",".join(c.slug for c in cats),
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
