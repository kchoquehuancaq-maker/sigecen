from django.urls import path

from . import views

urlpatterns = [
    path("ingresar/", views.iniciar_sesion, name="login"),
    path("salir/", views.cerrar_sesion, name="logout"),
    path("seguridad/bitacora/", views.bitacora, name="bitacora"),
    path("seguridad/usuarios/", views.usuarios, name="usuarios"),
]
