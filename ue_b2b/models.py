from django.db import models


class UECategoryMap(models.Model):
    """Mapiranje UE kategorije na kategoriju u shopu.

    Popunjava se automatski pri svakoj sinhronizaciji; u adminu samo
    odabereš koja shop kategorija odgovara i da li se artikli iz nje
    automatski objavljuju.
    """

    ue_category = models.CharField("UE kategorija", max_length=300, unique=True)
    category = models.ForeignKey(
        "shop.Category", on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="Kategorija u shopu", related_name="ue_mappings",
    )
    auto_publish = models.BooleanField(
        "Automatski objavi nove artikle", default=False,
        help_text="Ako je uključeno, novi UE artikli iz ove kategorije se odmah kreiraju kao Proizvodi.",
    )
    items_count = models.PositiveIntegerField("Broj artikala", default=0)

    class Meta:
        verbose_name = "UE mapiranje kategorije"
        verbose_name_plural = "UE mapiranje kategorija"
        ordering = ["ue_category"]

    def __str__(self):
        return self.ue_category


class UEProduct(models.Model):
    """Artikal iz UE B2B XML feeda (staging tabela).

    Feed se uvijek upisuje ovdje. Proizvod u shopu (shop.Product) se
    kreira akcijom "Objavi u shop" ili automatski preko mapiranja kategorije,
    a nakon toga mu se cijena i dostupnost ažuriraju pri svakoj sinhronizaciji.
    """

    sku = models.CharField("Šifra (UE)", max_length=100, unique=True)
    name = models.CharField("Naziv", max_length=500, blank=True)
    ean = models.CharField("EAN", max_length=50, blank=True, db_index=True)
    brand = models.CharField("Proizvođač", max_length=200, blank=True)
    category = models.CharField("UE kategorija", max_length=300, blank=True, db_index=True)
    price = models.DecimalField("Nabavna cijena", max_digits=12, decimal_places=2, null=True, blank=True)
    retail_price = models.DecimalField("MPC (UE)", max_digits=12, decimal_places=2, null=True, blank=True)
    stock = models.IntegerField("Stanje", default=0)
    image_url = models.URLField("Slika (URL)", max_length=1000, blank=True)
    description = models.TextField("Opis", blank=True)
    raw = models.JSONField("Sirovi podaci", default=dict, blank=True)

    product = models.OneToOneField(
        "shop.Product", on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="Proizvod u shopu", related_name="ue_item",
    )
    is_active = models.BooleanField("Aktivan u feedu", default=True)
    first_seen = models.DateTimeField("Prvi put viđen", auto_now_add=True)
    last_seen = models.DateTimeField("Zadnja sinhronizacija", auto_now=True)

    class Meta:
        verbose_name = "UE artikal"
        verbose_name_plural = "UE artikli"
        ordering = ["name"]

    def __str__(self):
        return f"{self.sku} – {self.name}"


class UESyncLog(models.Model):
    STATUS_RUNNING = "running"
    STATUS_OK = "ok"
    STATUS_ERROR = "error"
    STATUS_CHOICES = [
        (STATUS_RUNNING, "U toku"),
        (STATUS_OK, "Uspješno"),
        (STATUS_ERROR, "Greška"),
    ]

    started_at = models.DateTimeField("Početak", auto_now_add=True)
    finished_at = models.DateTimeField("Kraj", null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_RUNNING)
    total = models.PositiveIntegerField("Ukupno u feedu", default=0)
    created = models.PositiveIntegerField("Novih", default=0)
    updated = models.PositiveIntegerField("Ažuriranih", default=0)
    deactivated = models.PositiveIntegerField("Nestalo iz feeda", default=0)
    published = models.PositiveIntegerField("Objavljeno u shop", default=0)
    skipped = models.PositiveIntegerField("Preskočeno", default=0)
    message = models.TextField("Poruka", blank=True)

    class Meta:
        verbose_name = "UE sinhronizacija"
        verbose_name_plural = "UE sinhronizacije"
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.started_at:%d.%m.%Y %H:%M} – {self.get_status_display()}"
