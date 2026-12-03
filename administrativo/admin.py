from django.contrib import admin

from .models import Cliente, Cotizacion, Entregable, HitoPago, LineaCotizacion, Proyecto


class LineaInline(admin.TabularInline):
    model = LineaCotizacion
    extra = 0


@admin.register(Cotizacion)
class CotizacionAdmin(admin.ModelAdmin):
    inlines = [LineaInline]
    list_display = ("__str__", "fecha", "estado")


admin.site.register([Cliente, Proyecto, HitoPago, Entregable])
