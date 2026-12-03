from django.contrib import admin

from .models import CapaGeografica, EjecucionValidacion, ReglaValidacion


@admin.register(ReglaValidacion)
class ReglaAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "aplica_a", "parametros", "activa")
    list_editable = ("activa",)


@admin.register(CapaGeografica)
class CapaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "proyecto", "tipo", "estado", "fecha_carga")


@admin.register(EjecucionValidacion)
class EjecucionAdmin(admin.ModelAdmin):
    list_display = ("id", "capa", "inicio", "estado", "total_errores")
