from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from .models import Bitacora, BloqueoAcceso, Perfil


class PerfilInline(admin.StackedInline):
    model = Perfil
    can_delete = False


class UsuarioAdmin(UserAdmin):
    inlines = [PerfilInline]
    list_display = ("username", "first_name", "last_name", "email", "rol", "is_active")

    @admin.display(description="Rol")
    def rol(self, obj):
        return obj.perfil.get_rol_display() if hasattr(obj, "perfil") else "—"


admin.site.unregister(User)
admin.site.register(User, UsuarioAdmin)


@admin.register(Bitacora)
class BitacoraAdmin(admin.ModelAdmin):
    list_display = ("fecha", "usuario", "accion", "detalle", "ip")
    list_filter = ("accion",)
    search_fields = ("detalle", "usuario__username")


admin.site.register(BloqueoAcceso)
