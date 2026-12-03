from django.urls import path

from . import views

urlpatterns = [
    path("clientes/", views.clientes, name="clientes"),
    path("clientes/nuevo/", views.cliente_form, name="cliente_nuevo"),
    path("clientes/<int:pk>/editar/", views.cliente_form, name="cliente_editar"),
    path("proyectos/", views.proyectos, name="proyectos"),
    path("proyectos/nuevo/", views.proyecto_form, name="proyecto_nuevo"),
    path("proyectos/<int:pk>/", views.proyecto_detalle, name="proyecto"),
    path("proyectos/<int:pk>/editar/", views.proyecto_form, name="proyecto_editar"),
    path("proyectos/<int:proyecto_pk>/cotizaciones/nueva/", views.cotizacion_form, name="cotizacion_nueva"),
    path("proyectos/<int:proyecto_pk>/cotizaciones/<int:pk>/", views.cotizacion_form, name="cotizacion_editar"),
    path("cotizaciones/<int:pk>/pdf/", views.cotizacion_descargar, name="cotizacion_pdf"),
    path("proyectos/<int:proyecto_pk>/hitos/nuevo/", views.hito_form, name="hito_nuevo"),
    path("proyectos/<int:proyecto_pk>/hitos/<int:pk>/", views.hito_form, name="hito_editar"),
    path("hitos/<int:pk>/pagar/", views.hito_pagar, name="hito_pagar"),
    path("proyectos/<int:proyecto_pk>/entregables/nuevo/", views.entregable_form, name="entregable_nuevo"),
    path("entregables/<int:pk>/publicar/", views.entregable_publicar, name="entregable_publicar"),
    path("entregables/<int:pk>/descargar/", views.entregable_descargar, name="entregable_descargar"),
]
