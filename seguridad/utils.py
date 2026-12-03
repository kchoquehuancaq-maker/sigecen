from functools import wraps

from django.core.exceptions import PermissionDenied

from .models import Bitacora, Rol


def rol_de(usuario):
    if not usuario.is_authenticated:
        return None
    if usuario.is_superuser:
        return Rol.ADMIN
    perfil = getattr(usuario, "perfil", None)
    return perfil.rol if perfil else None


def rol_requerido(*roles):
    """Decorador: permite el acceso solo a los roles indicados (el administrador siempre puede)."""
    def deco(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                from django.contrib.auth.views import redirect_to_login
                return redirect_to_login(request.get_full_path())
            rol = rol_de(request.user)
            if rol != Rol.ADMIN and rol not in roles:
                raise PermissionDenied("Su rol no tiene acceso a esta sección.")
            return vista(request, *args, **kwargs)
        return envoltura
    return deco


def ip_de(request):
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR")
    return reenviada.split(",")[0].strip() if reenviada else request.META.get("REMOTE_ADDR")


def registrar(request, accion, detalle=""):
    usuario = request.user if request.user.is_authenticated else None
    Bitacora.objects.create(usuario=usuario, accion=accion, detalle=detalle[:2000], ip=ip_de(request))
