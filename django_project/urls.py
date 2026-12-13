from django.conf import settings
from django.contrib import admin
from django.urls import path, include, re_path
from django.http import FileResponse, Http404
import os

def serve_media(request, path):
    full_path = os.path.join(settings.MEDIA_ROOT, path)
    if os.path.exists(full_path) and os.path.isfile(full_path):
        response = FileResponse(open(full_path, 'rb'))
        # Slike proizvoda se rijetko mijenjaju → keš u pregledniku 30 dana
        response["Cache-Control"] = "public, max-age=2592000"
        return response
    raise Http404

from shop.notifications import new_orders_status
from shop.seo import robots_txt, sitemap_xml

urlpatterns = [
    path("robots.txt", robots_txt, name="robots_txt"),
    path("sitemap.xml", sitemap_xml, name="sitemap_xml"),
    path("admin/narudzbe/status/", new_orders_status, name="admin_new_orders_status"),
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("", include("pages.urls")),
    path("", include("shop.urls")),
    re_path(r'^media/(?P<path>.*)$', serve_media),
]

if settings.DEBUG:
    import debug_toolbar
    urlpatterns = [
        path("__debug__/", include(debug_toolbar.urls)),
    ] + urlpatterns