from django.urls import path

from . import views

urlpatterns = [
    path("capas/", views.capas, name="capas"),
    path("capas/cargar/", views.capa_cargar, name="capa_cargar"),
    path("capas/<int:pk>/", views.capa_detalle, name="capa"),
    path("capas/<int:pk>/estado/", views.capa_estado, name="capa_estado"),
    path("capas/<int:pk>/exportar/", views.capa_exportar, name="capa_exportar"),
    path("capas/<int:pk>/visor/", views.visor, name="visor"),
    path("validacion/", views.validar, name="validar"),
    path("ejecuciones/<int:pk>/", views.ejecucion, name="ejecucion"),
    path("errores/<int:pk>/", views.error_revisar, name="error_revisar"),
    path("geocodificacion/", views.geocodificacion, name="geocodificacion"),
    path("api/capas/<int:pk>/geojson/", views.api_areas, name="api_areas"),
    path("api/ejecuciones/<int:pk>/errores/", views.api_errores, name="api_errores"),
]
