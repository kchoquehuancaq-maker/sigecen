from django.urls import path

from . import views

urlpatterns = [
    path("", views.portal, name="portal"),
    path("proyectos/<int:pk>/", views.portal_proyecto, name="portal_proyecto"),
]
