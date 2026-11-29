from pathlib import Path
import os

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/dev/howto/deployment/checklist/

# https://docs.djangoproject.com/en/dev/ref/settings/#secret-key
# SECURITY WARNING: keep the secret key used in production secret!

SECRET_KEY = os.environ.get("SECRET_KEY", "django-insecure-fallback")
DEBUG = os.environ.get("DEBUG", "False") == "True"

ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,prodata.ba,www.prodata.ba").split(",")

CSRF_TRUSTED_ORIGINS = os.environ.get(
    "CSRF_TRUSTED_ORIGINS",
    "http://localhost:8000,http://127.0.0.1:8000"
).split(",")


# Application definition
# https://docs.djangoproject.com/en/dev/ref/settings/#installed-apps
INSTALLED_APPS = [
    "unfold",
    "unfold.contrib.filters",
    "unfold.contrib.forms",
    "unfold.contrib.import_export",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "crispy_forms",
    "crispy_bootstrap5",
    "accounts",
    "pages",
    "shop",
    "ue_b2b",
    "import_export",
]

if DEBUG:
    INSTALLED_APPS += ["debug_toolbar"]

# https://docs.djangoproject.com/en/dev/ref/settings/#middleware
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "shop.middleware.AdminLanguageMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

if DEBUG:
    MIDDLEWARE += ["debug_toolbar.middleware.DebugToolbarMiddleware"]

# https://docs.djangoproject.com/en/dev/ref/settings/#root-urlconf
ROOT_URLCONF = "django_project.urls"

# https://docs.djangoproject.com/en/dev/ref/settings/#wsgi-application
WSGI_APPLICATION = "django_project.wsgi.application"

# https://docs.djangoproject.com/en/dev/ref/settings/#templates
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "shop.context_processors.partners",
                "shop.context_processors.navigation",
            ],
        },
    },
]

# https://docs.djangoproject.com/en/dev/ref/settings/#databases
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Override sa DATABASE_URL ako postoji
if os.environ.get("DATABASE_URL"):
    database_url = os.environ.get("DATABASE_URL", "")
    if database_url.startswith("postgres"):
        import urllib.parse
        r = urllib.parse.urlparse(database_url)
        DATABASES = {"default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": r.path[1:],
            "USER": r.username,
            "PASSWORD": r.password,
            "HOST": r.hostname,
            "PORT": r.port,
    }}
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }}

# For Docker/PostgreSQL usage uncomment this and comment the DATABASES config above
# DATABASES = {
#     "default": {
#         "ENGINE": "django.db.backends.postgresql",
#         "NAME": "postgres",
#         "USER": "postgres",
#         "PASSWORD": "postgres",
#         "HOST": "db",  # set in docker-compose.yml
#         "PORT": 5432,  # default postgres port
#     }
# }

# Password validation
# https://docs.djangoproject.com/en/dev/ref/settings/#auth-password-validators
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/dev/topics/i18n/
# https://docs.djangoproject.com/en/dev/ref/settings/#language-code
LANGUAGE_CODE = "en-us"

# https://docs.djangoproject.com/en/dev/ref/settings/#time-zone
TIME_ZONE = "Europe/Sarajevo"

# https://docs.djangoproject.com/en/dev/ref/settings/#std:setting-USE_I18N
USE_I18N = True

# https://docs.djangoproject.com/en/dev/ref/settings/#use-tz
USE_TZ = True

# https://docs.djangoproject.com/en/dev/ref/settings/#locale-paths
LOCALE_PATHS = [BASE_DIR / "locale"]

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.0/howto/static-files/

# https://docs.djangoproject.com/en/dev/ref/settings/#static-root
STATIC_ROOT = BASE_DIR / "staticfiles"

# https://docs.djangoproject.com/en/dev/ref/settings/#static-url
STATIC_URL = "/static/"

# https://docs.djangoproject.com/en/dev/ref/contrib/staticfiles/#std:setting-STATICFILES_DIRS
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# https://whitenoise.readthedocs.io/en/latest/django.html
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        # Hash u imenu fajla + .gz verzije → keš u pregledniku "zauvijek" (immutable)
        "BACKEND": "django_project.storage.StaticStorage",
    },
}

# Fajlovi bez hasha u imenu (npr. /static/images/nema-slike.svg iz JS-a) — keš 1 dan
WHITENOISE_MAX_AGE = 0 if DEBUG else 60 * 60 * 24

# Default primary key field type
# https://docs.djangoproject.com/en/stable/ref/settings/#default-auto-field
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# django-crispy-forms
# https://django-crispy-forms.readthedocs.io/en/latest/install.html#template-packs
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# https://docs.djangoproject.com/en/dev/ref/settings/#email-backend
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# https://docs.djangoproject.com/en/dev/ref/settings/#default-from-email
DEFAULT_FROM_EMAIL = "root@localhost"

# django-debug-toolbar
# https://django-debug-toolbar.readthedocs.io/en/latest/installation.html
# https://docs.djangoproject.com/en/dev/ref/settings/#internal-ips
INTERNAL_IPS = ["127.0.0.1"]

# https://docs.djangoproject.com/en/dev/topics/auth/customizing/#substituting-a-custom-user-model
AUTH_USER_MODEL = "accounts.CustomUser"

# django-allauth config
# https://docs.djangoproject.com/en/dev/ref/settings/#site-id
SITE_ID = 1

# https://docs.djangoproject.com/en/dev/ref/settings/#login-redirect-url
LOGIN_REDIRECT_URL = "home"

# https://django-allauth.readthedocs.io/en/latest/views.html#logout-account-logout
ACCOUNT_LOGOUT_REDIRECT_URL = "home"

# https://django-allauth.readthedocs.io/en/latest/installation.html?highlight=backends
AUTHENTICATION_BACKENDS = (
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
)
# https://django-allauth.readthedocs.io/en/latest/configuration.html
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_UNIQUE_EMAIL = True

EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = 'prodata.d.o.o@gmail.com'
EMAIL_HOST_PASSWORD = 'app-password-ovdje'

EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = 'prodata.d.o.o@gmail.com'
EMAIL_TIMEOUT = 15  # sekundi – narudžba ne čeka beskonačno ako SMTP ne odgovara

from django.utils.translation import gettext_lazy as _

from django.templatetags.static import static  # noqa: E402
from django.urls import reverse_lazy  # noqa: E402

UNFOLD = {
    "SITE_TITLE": "ProData Admin",
    "SITE_HEADER": "ProData d.o.o.",
    "SITE_SUBHEADER": "Administracija",
    "SITE_URL": "/",
    "SITE_ICON": lambda request: static("images/logopd.png"),
    "SITE_LOGO": lambda request: static("images/prodatalogonovi.png"),
    "SITE_SYMBOL": "storefront",
    "ENVIRONMENT": "shop.notifications.environment_callback",
    "ENVIRONMENT_TITLE_PREFIX": "shop.notifications.environment_title_prefix",
    "DASHBOARD_CALLBACK": "shop.dashboard.dashboard_callback",
    "STYLES": [lambda request: static("css/admin-pd.css")],
    "SCRIPTS": [lambda request: static("js/admin-orders.js")],
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": True,
    "LOGIN": {
        "image": lambda request: static("images/milepocetna.jpg"),
        "redirect_after": "/admin/",
    },
    # Plava boja ProDate (umjesto ljubičaste)
    "COLORS": {
        "primary": {
            "50": "#eef6ff",
            "100": "#d9eaff",
            "200": "#bcdbff",
            "300": "#8ec4ff",
            "400": "#59a3ff",
            "500": "#1a7ff5",
            "600": "#0f6ee0",
            "700": "#0f5ec2",
            "800": "#134d99",
            "900": "#16427a",
            "950": "#0b2547",
        },
    },
    "SIDEBAR": {
        "show_search": False,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "Pregled",
                "items": [
                    {"title": "Kontrolna tabla", "icon": "dashboard", "link": reverse_lazy("admin:index")},
                ],
            },
            {
                "title": "Prodaja",
                "items": [
                    {
                        "title": "Narudžbe",
                        "icon": "shopping_cart",
                        "link": reverse_lazy("admin:shop_order_changelist"),
                        "badge": "shop.notifications.new_orders_badge",
                    },
                    {"title": "Proizvodi", "icon": "inventory_2", "link": reverse_lazy("admin:shop_product_changelist")},
                    {"title": "Kategorije", "icon": "category", "link": reverse_lazy("admin:shop_category_changelist")},
                ],
            },
            {
                "title": "Sadržaj sajta",
                "items": [
                    {"title": "Uvodni dio (hero)", "icon": "wallpaper", "link": reverse_lazy("admin:shop_heroslide_changelist")},
                    {"title": "Vijesti / blog", "icon": "article", "link": reverse_lazy("admin:shop_blogpost_changelist")},
                    {"title": "Partneri", "icon": "handshake", "link": reverse_lazy("admin:shop_partner_changelist")},
                ],
            },
            {
                "title": "UE integracija",
                "items": [
                    {"title": "UE artikli", "icon": "list_alt", "link": reverse_lazy("admin:ue_b2b_ueproduct_changelist")},
                    {"title": "Mapiranje kategorija", "icon": "link", "link": reverse_lazy("admin:ue_b2b_uecategorymap_changelist")},
                    {"title": "Sinhronizacije", "icon": "sync", "link": reverse_lazy("admin:ue_b2b_uesynclog_changelist")},
                ],
            },
            {
                "title": "Podešavanja",
                "items": [
                    {
                        "title": "Korisnici",
                        "icon": "group",
                        "link": reverse_lazy("admin:accounts_customuser_changelist"),
                        "permission": lambda request: request.user.is_superuser,
                    },
                    {"title": "Otvori sajt", "icon": "open_in_new", "link": "/", "active": lambda request: False},
                ],
            },
        ],
    },
}

IMPORT_EXPORT_FORMATS = [
    'import_export.formats.base_formats.XLSX',
    'import_export.formats.base_formats.CSV',
]

from import_export.formats.base_formats import XLSX, CSV

IMPORT_EXPORT_FORMATS = [XLSX, CSV]

# ---------------------------------------------------------------------------
# UE B2B XML integracija (partner.ue.ba) – vidi ue_b2b/
# Link se veže za IP prvog poziva: postavi ga SAMO na produkcijskom serveru.
UE_B2B_URL = os.environ.get("UE_B2B_URL", "")
UE_B2B_USE_UE_RETAIL = True          # ako UE šalje MPC, koristi njega
UE_B2B_MARKUP_PERCENT = float(os.environ.get("UE_B2B_MARKUP_PERCENT", "15"))  # marža na nabavnu
UE_B2B_PRICE_WITHOUT_VAT = True      # nabavna cijena iz feeda je bez PDV-a
UE_B2B_VAT_PERCENT = 17
UE_B2B_ROUND_TO = "0.10"             # zaokruživanje MPC (KM)
UE_B2B_AUTO_UPDATE_PRICES = True     # ažuriraj cijene povezanih proizvoda pri svakoj sinhronizaciji
UE_B2B_HIDE_OUT_OF_STOCK = True      # sakrij proizvod kad UE nema na stanju
# Ako --inspect pokaže da neko polje nije prepoznato, dodaj naziv taga ovdje:
UE_B2B_FIELD_MAP = {
    # "sku": "SifraArtikla",
    # "price": "VPC",
}
UE_B2B_ITEM_TAG = ""                 # npr. "artikal"; prazno = automatsko prepoznavanje

# Cloudflare Turnstile (anti-spam za kontakt formu)
TURNSTILE_SITE_KEY = os.environ.get("TURNSTILE_SITE_KEY", "")
TURNSTILE_SECRET_KEY = os.environ.get("TURNSTILE_SECRET_KEY", "")

# Kome ide mail o novoj narudžbi (zarezom odvojeno u env varijabli ORDER_NOTIFY_EMAILS)
ORDER_NOTIFY_EMAILS = os.environ.get("ORDER_NOTIFY_EMAILS", "prodata.d.o.o@gmail.com").split(",")

# Apsolutna adresa sajta (za Facebook/Open Graph linkove i slike)
SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "https://www.prodata.ba")
