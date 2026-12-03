from django.urls import path

from . import views

urlpatterns = [
    path("panel/", views.panel, name="panel"),
    path("", views.reportes, name="reportes"),
    path("calidad/<int:pk>/", views.reporte_calidad, name="reporte_calidad"),
    path("financiero/", views.reporte_financiero, name="reporte_financiero"),
]
