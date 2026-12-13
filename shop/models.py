from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    label = models.CharField("Naziv", max_length=100)
    slug = models.SlugField("URL (slug)", unique=True)
    icon_svg = models.TextField("Ikona (SVG kod)", blank=True)
    description = models.TextField(
        "Opis kategorije", blank=True,
        help_text="1–2 rečenice. Prikazuje se ispod naslova kategorije i u Google rezultatima.",
    )
    order = models.PositiveIntegerField("Redoslijed", default=0)

    class Meta:
        ordering = ["order"]
        verbose_name = "Kategorija"
        verbose_name_plural = "Kategorije"

    def __str__(self):
        return self.label

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.label)
        super().save(*args, **kwargs)


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name="products", verbose_name="Kategorija")
    name = models.CharField("Naziv", max_length=200)
    slug = models.SlugField("URL (slug)", unique=True, max_length=200)
    brand = models.CharField("Brend", max_length=100, blank=True)
    description = models.TextField("Opis", blank=True)
    price = models.DecimalField("Cijena (KM)", max_digits=10, decimal_places=2)
    sale_price = models.DecimalField("Akcijska cijena (KM)", max_digits=10, decimal_places=2, null=True, blank=True)
    image = models.ImageField("Slika", upload_to="products/", blank=True)
    is_featured = models.BooleanField("Izdvojeno", default=False)
    is_active = models.BooleanField("Aktivan", default=True)
    created_at = models.DateTimeField("Dodano", auto_now_add=True)
    updated_at = models.DateTimeField("Izmijenjeno", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Proizvod"
        verbose_name_plural = "Proizvodi"

    def __str__(self):
        return self.name

    @property
    def is_on_sale(self):
        return self.sale_price is not None and self.sale_price < self.price

    @property
    def discount_percent(self):
        if self.is_on_sale:
            return round((1 - self.sale_price / self.price) * 100)
        return None

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class BlogPost(models.Model):
    title = models.CharField("Naslov", max_length=200)
    slug = models.SlugField("URL (slug)", unique=True)
    excerpt = models.TextField("Kratki opis", max_length=300)
    content = models.TextField("Tekst")
    image = models.ImageField("Slika", upload_to="blog/", blank=True)
    date = models.DateField("Datum", auto_now_add=True)
    is_published = models.BooleanField("Objavljeno", default=True)

    class Meta:
        ordering = ["-date"]
        verbose_name = "Vijest"
        verbose_name_plural = "Vijesti"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)


class Partner(models.Model):
    name = models.CharField("Naziv", max_length=100)
    logo = models.ImageField("Logo", upload_to="partners/")
    url = models.URLField("Web stranica", blank=True)
    order = models.PositiveIntegerField("Redoslijed", default=0)

    class Meta:
        ordering = ["order"]
        verbose_name = "Partner"
        verbose_name_plural = "Partneri"

    def __str__(self):
        return self.name


class HeroSlide(models.Model):
    title = models.CharField("Naslov", max_length=200)
    subtitle = models.CharField("Oznaka iznad naslova", max_length=100, blank=True)
    description = models.TextField("Opis", blank=True)
    image = models.ImageField("Slika", upload_to="hero/", blank=True)
    btn_primary_text = models.CharField("Glavno dugme — tekst", max_length=50, blank=True)
    btn_primary_url = models.CharField("Glavno dugme — link", max_length=200, blank=True)
    btn_secondary_text = models.CharField("Drugo dugme — tekst", max_length=50, blank=True)
    btn_secondary_url = models.CharField("Drugo dugme — link", max_length=200, blank=True)
    is_active = models.BooleanField("Aktivan", default=True)
    order = models.PositiveIntegerField("Redoslijed", default=0)

    class Meta:
        ordering = ["order"]
        verbose_name = "Uvodni dio"
        verbose_name_plural = "Uvodni dio"

    def __str__(self):
        return self.title


class Order(models.Model):
    STATUS_CHOICES = [
        ('nova', 'Nova'),
        ('u_pripremi', 'U pripremi'),
        ('poslano', 'Poslano'),
        ('isporucena', 'Isporučena'),
        ('otkazana', 'Otkazana'),
    ]
    ime = models.CharField("Ime", max_length=100)
    prezime = models.CharField("Prezime", max_length=100)
    telefon = models.CharField("Telefon", max_length=30)
    email = models.EmailField("Email", blank=True)
    adresa = models.TextField("Adresa dostave")
    napomena = models.TextField("Napomena", blank=True)
    status = models.CharField("Status", max_length=20, choices=STATUS_CHOICES, default='nova')
    created_at = models.DateTimeField("Kreirano", auto_now_add=True)

    class Meta:
        verbose_name = "Narudžba"
        verbose_name_plural = "Narudžbe"

    def __str__(self):
        return f"Narudžba #{self.pk} — {self.ime} {self.prezime}"

    def ukupno(self):
        return sum(item.ukupno() for item in self.stavke.all())


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='stavke')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, verbose_name="Proizvod")
    naziv = models.CharField("Naziv", max_length=200)
    cijena = models.DecimalField("Cijena", max_digits=10, decimal_places=2)
    kolicina = models.PositiveIntegerField("Količina", default=1)

    class Meta:
        verbose_name = "Stavka narudžbe"
        verbose_name_plural = "Stavke narudžbe"

    def ukupno(self):
        return self.cijena * self.kolicina