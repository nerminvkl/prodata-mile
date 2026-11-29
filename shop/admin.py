from decimal import ROUND_HALF_UP, Decimal

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.mail import send_mail
from django.db.models import Count, F, Q
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from import_export import fields, resources
from import_export.admin import ImportExportModelAdmin
from import_export.widgets import ForeignKeyWidget
from unfold.admin import ModelAdmin, TabularInline
from unfold.contrib.import_export.forms import ImportForm, SelectableFieldsExportForm
from unfold.decorators import display
from unfold.widgets import UnfoldAdminTextareaWidget
from django.db import models as dj_models

from .models import BlogPost, Category, HeroSlide, Order, OrderItem, Partner, Product


def km(value):
    """1234.5 → '1.234,50'"""
    if value is None:
        return ""
    s = f"{Decimal(value):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# ============================================================ Uvoz / izvoz

class ProductResource(resources.ModelResource):
    category = fields.Field(
        column_name='Grupa artikala',
        attribute='category',
        widget=ForeignKeyWidget(Category, field='label')
    )
    name = fields.Field(column_name='Naziv artikla', attribute='name')
    price = fields.Field(column_name='MPC - KM', attribute='price')
    brand = fields.Field(column_name='Brand', attribute='brand')

    class Meta:
        model = Product
        fields = ('name', 'category', 'price', 'brand')
        import_id_fields = ['name']
        skip_unchanged = True

    def before_import_row(self, row, **kwargs):
        cat_name = row.get('Grupa artikala', '')
        if cat_name:
            Category.objects.get_or_create(
                slug=slugify(cat_name),
                defaults={'label': cat_name, 'order': 10}
            )

    def before_save_instance(self, instance, row, **kwargs):
        model_code = row.get('Model', '')
        naziv = row.get('Naziv artikla', '')
        if not instance.slug:
            base = slugify(f"{naziv}-{model_code}" if model_code else naziv)
            slug = base
            counter = 1
            while Product.objects.filter(slug=slug).exclude(pk=instance.pk).exists():
                slug = f"{base}-{counter}"
                counter += 1
            instance.slug = slug


# ============================================================ Kategorije

@admin.register(Category)
class CategoryAdmin(ModelAdmin):
    list_display = ["ikona", "label", "broj_artikala", "slug", "order"]
    list_display_links = ["label"]
    list_editable = ["order"]
    prepopulated_fields = {"slug": ("label",)}
    search_fields = ["label"]
    ordering = ["order"]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            n_total=Count("products", distinct=True),
            n_active=Count("products", filter=Q(products__is_active=True), distinct=True),
        )

    @display(description="")
    def ikona(self, obj):
        if not obj.icon_svg.strip():
            return ""
        return format_html('<span class="pd-cat-ic">{}</span>', mark_safe(obj.icon_svg))  # noqa: S308 (SVG unosi admin)

    @display(description="Artikli", ordering="n_active")
    def broj_artikala(self, obj):
        url = reverse("admin:shop_product_changelist") + f"?category__id__exact={obj.pk}"
        return format_html('<a href="{}"><b>{}</b> <span class="pd-muted">/ {}</span></a>', url, obj.n_active, obj.n_total)


# ============================================================ Proizvodi

class NedostajeFilter(admin.SimpleListFilter):
    title = "Nedostaje"
    parameter_name = "nedostaje"

    def lookups(self, request, model_admin):
        return [("slika", "Bez slike"), ("kategorija", "Bez kategorije")]

    def queryset(self, request, queryset):
        if self.value() == "slika":
            return queryset.filter(Q(image="") | Q(image__isnull=True))
        if self.value() == "kategorija":
            return queryset.filter(category__isnull=True)
        return queryset


class AkcijaFilter(admin.SimpleListFilter):
    title = "Akcija"
    parameter_name = "akcija"

    def lookups(self, request, model_admin):
        return [("da", "Na akciji"), ("ne", "Bez akcije")]

    def queryset(self, request, queryset):
        on_sale = Q(sale_price__isnull=False, sale_price__lt=F("price"))
        if self.value() == "da":
            return queryset.filter(on_sale)
        if self.value() == "ne":
            return queryset.exclude(on_sale)
        return queryset


class IzvorFilter(admin.SimpleListFilter):
    title = "Izvor"
    parameter_name = "izvor"

    def lookups(self, request, model_admin):
        return [("ue", "UE feed"), ("rucno", "Ručno dodano")]

    def queryset(self, request, queryset):
        if self.value() == "ue":
            return queryset.filter(ue_item__isnull=False)
        if self.value() == "rucno":
            return queryset.filter(ue_item__isnull=True)
        return queryset


class PopustForm(forms.Form):
    procenat = forms.DecimalField(
        label="Popust (%)", min_value=0, max_value=90, decimal_places=1,
        help_text="Npr. 10 za 10% popusta. Upišite 0 da uklonite akciju.",
    )


class KategorijaForm(forms.Form):
    kategorija = forms.ModelChoiceField(label="Nova kategorija", queryset=Category.objects.all())


PRODUCT_TABS = [
    ("svi", "Svi", ""),
    ("aktivni", "Aktivni", "is_active__exact=1"),
    ("akcija", "Na akciji", "akcija=da"),
    ("slika", "Bez slike", "nedostaje=slika"),
    ("kategorija", "Bez kategorije", "nedostaje=kategorija"),
    ("neaktivni", "Neaktivni", "is_active__exact=0"),
]


@admin.register(Product)
class ProductAdmin(ImportExportModelAdmin, ModelAdmin):
    resource_classes = [ProductResource]
    import_form_class = ImportForm
    export_form_class = SelectableFieldsExportForm
    list_display = ["artikal", "category", "brand", "cijena", "show_discount", "izvor", "is_featured", "is_active"]
    list_display_links = ["artikal"]
    list_filter = [NedostajeFilter, AkcijaFilter, IzvorFilter, "category", "brand", "is_featured", "is_active"]
    list_filter_submit = True
    list_per_page = 50
    list_select_related = ["category", "ue_item"]
    list_before_template = "admin/shop/product/tabs.html"
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ["name", "brand", "slug", "ue_item__sku", "ue_item__ean"]
    list_editable = ["is_featured", "is_active"]
    readonly_fields = ["slika_pregled", "created_at", "updated_at"]
    actions = ["aktiviraj", "deaktiviraj", "postavi_popust", "premjesti_kategoriju", "izdvoji", "ukloni_izdvajanje"]
    fieldsets = [
        ("Osnovno", {"fields": ["name", "slug", ("category", "brand"), "description"]}),
        ("Cijena", {"fields": [("price", "sale_price")]}),
        ("Slika", {"fields": ["slika_pregled", "image"]}),
        ("Prikaz", {"fields": [("is_active", "is_featured"), ("created_at", "updated_at")]}),
    ]

    # ---- lista

    def changelist_view(self, request, extra_context=None):
        base = Product.objects.all()
        on_sale = Q(sale_price__isnull=False, sale_price__lt=F("price"))
        counts = {
            "svi": base.count(),
            "aktivni": base.filter(is_active=True).count(),
            "akcija": base.filter(on_sale).count(),
            "slika": base.filter(Q(image="") | Q(image__isnull=True)).count(),
            "kategorija": base.filter(category__isnull=True).count(),
            "neaktivni": base.filter(is_active=False).count(),
        }
        current = request.GET.urlencode()
        url = reverse("admin:shop_product_changelist")
        tabs = []
        for key, label, query in PRODUCT_TABS:
            tabs.append({
                "label": label,
                "count": counts[key],
                "url": f"{url}?{query}" if query else url,
                "active": (current == query) if query else (current in ("", "o=", "p=1")),
            })
        extra_context = {**(extra_context or {}), "pd_tabs": tabs}
        return super().changelist_view(request, extra_context=extra_context)

    @display(description="Artikal", header=True, ordering="name")
    def artikal(self, obj):
        sub = obj.ue_item.sku if getattr(obj, "ue_item", None) else obj.slug
        path_ = obj.image.url if obj.image else static("images/nema-slike.svg")
        return [obj.name, sub, None, {"path": path_, "as_background": True, "width": 44, "height": 44}]

    @display(description="Cijena", ordering="price")
    def cijena(self, obj):
        if obj.is_on_sale:
            return format_html(
                '<b class="pd-nowrap">{} KM</b><br><s class="pd-muted pd-small">{} KM</s>',
                km(obj.sale_price), km(obj.price),
            )
        return format_html('<b class="pd-nowrap">{} KM</b>', km(obj.price))

    @display(description="Popust")
    def show_discount(self, obj):
        if obj.discount_percent:
            return format_html('<span class="pda-tg pda-tg-r">−{}%</span>', obj.discount_percent)
        return ""

    @display(description="Izvor", label={"UE": "info", "ručno": "default"})
    def izvor(self, obj):
        return "UE" if getattr(obj, "ue_item", None) else "ručno"

    @display(description="Trenutna slika")
    def slika_pregled(self, obj):
        if obj and obj.image:
            return format_html('<img src="{}" class="pd-preview" alt="">', obj.image.url)
        return "Nema slike"

    # ---- grupne akcije

    @admin.action(description="Aktiviraj (prikaži na sajtu)")
    def aktiviraj(self, request, queryset):
        n = queryset.update(is_active=True)
        messages.success(request, f"Aktivirano artikala: {n}.")

    @admin.action(description="Deaktiviraj (sakrij sa sajta)")
    def deaktiviraj(self, request, queryset):
        n = queryset.update(is_active=False)
        messages.success(request, f"Deaktivirano artikala: {n}.")

    @admin.action(description="Izdvoji na naslovnoj")
    def izdvoji(self, request, queryset):
        n = queryset.update(is_featured=True)
        messages.success(request, f"Izdvojeno artikala: {n}.")

    @admin.action(description="Ukloni izdvajanje")
    def ukloni_izdvajanje(self, request, queryset):
        n = queryset.update(is_featured=False)
        messages.success(request, f"Uklonjeno izdvajanje: {n}.")

    def _action_page(self, request, queryset, form, title, action, intro):
        context = {
            **self.admin_site.each_context(request),
            "title": title,
            "subtitle": None,
            "opts": self.model._meta,
            "form": form,
            "queryset": queryset[:30],
            "count": queryset.count(),
            "action": action,
            "intro": intro,
            "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME),
            "select_across": request.POST.get("select_across", "0"),
        }
        return TemplateResponse(request, "admin/shop/product/action_form.html", context)

    @admin.action(description="Postavi popust (%%)")
    def postavi_popust(self, request, queryset):
        if "apply" in request.POST:
            form = PopustForm(request.POST)
            if form.is_valid():
                p = form.cleaned_data["procenat"]
                n = 0
                for product in queryset:
                    if p <= 0:
                        product.sale_price = None
                    else:
                        new = product.price * (Decimal(100) - p) / Decimal(100)
                        product.sale_price = (new / Decimal("0.10")).quantize(Decimal(1), rounding=ROUND_HALF_UP) * Decimal("0.10")
                    product.save(update_fields=["sale_price", "updated_at"])
                    n += 1
                if p <= 0:
                    messages.success(request, f"Akcija uklonjena na {n} artikala.")
                else:
                    messages.success(request, f"Popust {p}% postavljen na {n} artikala (cijena zaokružena na 0,10 KM).")
                return None
        else:
            form = PopustForm(initial={"procenat": 10})
        return self._action_page(request, queryset, form, "Postavi popust", "postavi_popust",
                                 "Akcijska cijena se računa od redovne cijene i zaokružuje na 0,10 KM.")

    @admin.action(description="Premjesti u kategoriju")
    def premjesti_kategoriju(self, request, queryset):
        if "apply" in request.POST:
            form = KategorijaForm(request.POST)
            if form.is_valid():
                cat = form.cleaned_data["kategorija"]
                n = queryset.update(category=cat)
                messages.success(request, f"Premješteno {n} artikala u kategoriju „{cat}”.")
                return None
        else:
            form = KategorijaForm()
        return self._action_page(request, queryset, form, "Premjesti u kategoriju", "premjesti_kategoriju",
                                 "Napomena: artikli iz UE feeda mogu se pri sljedećoj sinhronizaciji vratiti u mapiranu kategoriju.")


# ============================================================ Sadržaj sajta

@admin.register(BlogPost)
class BlogPostAdmin(ModelAdmin):
    list_display = ["title", "date", "is_published"]
    list_editable = ["is_published"]
    prepopulated_fields = {"slug": ("title",)}
    search_fields = ["title"]
    readonly_fields = ["date"]


@admin.register(Partner)
class PartnerAdmin(ModelAdmin):
    list_display = ["logo_col", "name", "url", "order"]
    list_display_links = ["name"]
    list_editable = ["order"]
    search_fields = ["name"]

    @display(description="")
    def logo_col(self, obj):
        if obj.logo:
            return format_html('<img src="{}" class="pd-logo-thumb" alt="">', obj.logo.url)
        return ""


@admin.register(HeroSlide)
class HeroSlideAdmin(ModelAdmin):
    list_display = ["title", "subtitle", "order", "is_active"]
    list_editable = ["order", "is_active"]
    search_fields = ["title"]


# ============================================================ Narudžbe

STATUS_FLOW = ["nova", "u_pripremi", "poslano", "isporucena"]
STATUS_NEXT_LABEL = {
    "nova": "Označi „U pripremi”",
    "u_pripremi": "Označi „Poslano”",
    "poslano": "Označi „Isporučena”",
}
STATUS_MAILS = {
    "u_pripremi": "Vaša narudžba je primljena i trenutno se priprema za isporuku.",
    "poslano": "Vaša narudžba je poslana i uskoro će biti dostavljena na vašu adresu.",
    "isporucena": "Vaša narudžba je uspješno isporučena. Hvala na kupovini!",
    "otkazana": "Nažalost, vaša narudžba je otkazana. Kontaktirajte nas za više informacija.",
}


def send_status_email(order):
    """Email kupcu o promjeni statusa (ako je ostavio email). Vraća True ako je poslan."""
    poruka = STATUS_MAILS.get(order.status)
    if not order.email or not poruka:
        return False
    stavke_txt = "\n".join(
        f"- {oi.naziv} x{oi.kolicina} = {oi.cijena * oi.kolicina} KM" for oi in order.stavke.all()
    )
    sent = send_mail(
        subject=f"Narudžba #{order.pk} — {order.get_status_display()}",
        message=f"""Poštovani {order.ime} {order.prezime},

{poruka}

Vaša narudžba #{order.pk}:
{stavke_txt}

Ukupno: {order.ukupno()} KM
Adresa dostave: {order.adresa}

Za pitanja nas kontaktirajte:
Tel: +387 37 770-079
Email: prodata.d.o.o@gmail.com

Hvala što kupujete kod ProData d.o.o.
""",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.email],
        fail_silently=True,
    )
    return bool(sent)


class OrderItemInline(TabularInline):
    model = OrderItem
    extra = 0
    fields = ["slika", "naziv", "artikal", "kolicina", "cijena_km", "ukupno_stavke"]
    readonly_fields = fields
    can_delete = False
    show_title = False
    verbose_name = "Artikal"
    verbose_name_plural = "Naručeni artikli"

    def has_add_permission(self, request, obj=None):
        return False

    @display(description="")
    def slika(self, obj):
        if obj.product_id and obj.product and obj.product.image:
            return format_html('<img src="{}" class="pd-item-thumb" alt="">', obj.product.image.url)
        return ""

    @display(description="Proizvod u shopu")
    def artikal(self, obj):
        if not obj.product_id:
            return "— (obrisan)"
        return format_html('<a href="{}" target="_blank">otvori ↗</a>',
                           reverse("admin:shop_product_change", args=[obj.product_id]))

    @display(description="Cijena")
    def cijena_km(self, obj):
        return f"{km(obj.cijena)} KM"

    @display(description="Ukupno")
    def ukupno_stavke(self, obj):
        return f"{km(obj.ukupno())} KM"


@admin.register(Order)
class OrderAdmin(ModelAdmin):
    list_display = ["broj", "kupac", "stavke_kratko", "show_status", "ukupno_display", "created_at"]
    list_display_links = ["broj", "kupac"]
    list_filter = ["status", "created_at"]
    list_filter_submit = True
    search_fields = ["id", "ime", "prezime", "telefon", "email"]
    readonly_fields = ["created_at", "ukupno_display"]
    inlines = [OrderItemInline]
    change_form_before_template = "admin/shop/order/before.html"
    formfield_overrides = {dj_models.TextField: {"widget": UnfoldAdminTextareaWidget(attrs={"rows": 3})}}
    actions = ["mark_u_pripremi", "mark_poslano", "mark_isporucena", "mark_otkazana"]
    fieldsets = [
        ("Kupac i dostava", {"fields": [("ime", "prezime"), ("telefon", "email"), "adresa", "napomena"]}),
        ("Narudžba", {"fields": [("status", "created_at"), "ukupno_display"]}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("stavke")

    # ---- dodatni URL-ovi: promjena statusa jednim klikom i otpremnica

    def get_urls(self):
        custom = [
            path("<int:pk>/status/<str:status>/", self.admin_site.admin_view(self.set_status_view),
                 name="shop_order_set_status"),
            path("<int:pk>/otpremnica/", self.admin_site.admin_view(self.otpremnica_view),
                 name="shop_order_otpremnica"),
        ]
        return custom + super().get_urls()

    def set_status_view(self, request, pk, status):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        order = get_object_or_404(Order, pk=pk)
        if not self.has_change_permission(request, order):
            messages.error(request, "Nemate dozvolu za izmjenu narudžbe.")
        elif status not in dict(Order.STATUS_CHOICES):
            messages.error(request, "Nepoznat status.")
        elif status != order.status:
            order.status = status
            order.save(update_fields=["status"])
            mailed = send_status_email(order)
            msg = f"Narudžba #{order.pk}: status je sada „{order.get_status_display()}”."
            if mailed:
                msg += " Kupac je obaviješten emailom."
            messages.success(request, msg)
        return redirect("admin:shop_order_change", order.pk)

    def otpremnica_view(self, request, pk):
        order = get_object_or_404(Order.objects.prefetch_related("stavke"), pk=pk)
        stavke = [
            {"naziv": s.naziv, "kolicina": s.kolicina, "cijena": km(s.cijena), "ukupno": km(s.ukupno())}
            for s in order.stavke.all()
        ]
        return TemplateResponse(request, "admin/shop/order/otpremnica.html", {
            "order": order, "stavke": stavke, "ukupno": km(order.ukupno()),
        })

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        if obj is not None:
            steps = []
            idx = STATUS_FLOW.index(obj.status) if obj.status in STATUS_FLOW else -1
            for i, key in enumerate(STATUS_FLOW):
                steps.append({
                    "label": dict(Order.STATUS_CHOICES)[key],
                    "n": i + 1,
                    "state": "done" if i < idx else ("current" if i == idx else "todo"),
                })
            nxt = STATUS_FLOW[idx + 1] if 0 <= idx < len(STATUS_FLOW) - 1 else None
            tel = "".join(ch for ch in obj.telefon if ch.isdigit() or ch == "+")
            viber = tel
            if viber.startswith("0"):
                viber = "+387" + viber[1:]
            context.update({
                "pd_steps": steps,
                "pd_cancelled": obj.status == "otkazana",
                "pd_next_url": reverse("admin:shop_order_set_status", args=[obj.pk, nxt]) if nxt else "",
                "pd_next_label": STATUS_NEXT_LABEL.get(obj.status, ""),
                "pd_cancel_url": reverse("admin:shop_order_set_status", args=[obj.pk, "otkazana"]),
                "pd_restore_url": reverse("admin:shop_order_set_status", args=[obj.pk, "nova"]),
                "pd_print_url": reverse("admin:shop_order_otpremnica", args=[obj.pk]),
                "pd_tel": tel,
                "pd_viber": viber.replace("+", "%2B"),
                "pd_total": km(obj.ukupno()),
            })
        return super().render_change_form(request, context, add, change, form_url, obj)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and "status" in form.changed_data and send_status_email(obj):
            messages.info(request, "Kupac je obaviješten emailom o promjeni statusa.")

    # ---- kolone

    @display(description="Br.", ordering="id")
    def broj(self, obj):
        return f"#{obj.pk}"

    @display(description="Kupac", header=True, ordering="ime")
    def kupac(self, obj):
        initials = f"{obj.ime[:1]}{obj.prezime[:1]}".upper()
        return [f"{obj.ime} {obj.prezime}", obj.telefon, initials, None]

    @display(description="Artikli")
    def stavke_kratko(self, obj):
        stavke = list(obj.stavke.all())
        txt = ", ".join(f"{s.kolicina}× {s.naziv}" for s in stavke[:2])
        if len(stavke) > 2:
            txt += f" … (+{len(stavke) - 2})"
        return txt

    @display(description="Status", ordering="status", label={
        "Nova": "info",
        "U pripremi": "warning",
        "Poslano": "warning",
        "Isporučena": "success",
        "Otkazana": "danger",
    })
    def show_status(self, obj):
        return obj.get_status_display()

    @display(description="Ukupno")
    def ukupno_display(self, obj):
        return f"{km(obj.ukupno())} KM"

    # ---- grupne akcije (kupac dobija email)

    def _bulk_status(self, request, queryset, status):
        mailed = 0
        for order in queryset:
            if order.status != status:
                order.status = status
                order.save(update_fields=["status"])
                mailed += int(send_status_email(order))
        label = dict(Order.STATUS_CHOICES)[status]
        messages.success(request, f"Status „{label}” postavljen. Poslano emailova kupcima: {mailed}.")

    @admin.action(description="→ U pripremi")
    def mark_u_pripremi(self, request, queryset):
        self._bulk_status(request, queryset, "u_pripremi")

    @admin.action(description="→ Poslano")
    def mark_poslano(self, request, queryset):
        self._bulk_status(request, queryset, "poslano")

    @admin.action(description="→ Isporučena")
    def mark_isporucena(self, request, queryset):
        self._bulk_status(request, queryset, "isporucena")

    @admin.action(description="→ Otkazana")
    def mark_otkazana(self, request, queryset):
        self._bulk_status(request, queryset, "otkazana")
