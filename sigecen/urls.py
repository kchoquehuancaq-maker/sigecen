from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from reportes.views import inicio

admin.site.site_header = "SIGECEN · Administración"
admin.site.site_title = "SIGECEN"

urlpatterns = [
    path("", inicio, name="inicio"),
    path("admin/", admin.site.urls),
    path("", include("seguridad.urls")),
    path("administracion/", include("administrativo.urls")),
    path("sig/", include("sig.urls")),
    path("reportes/", include("reportes.urls")),
    path("portal/", include("portal.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
