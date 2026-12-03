from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Bitacora, BloqueoAcceso, Rol
from .utils import registrar, rol_requerido


@require_http_methods(["GET", "POST"])
def iniciar_sesion(request):
    """CU-01 Iniciar sesión, con bloqueo temporal tras intentos fallidos."""
    if request.user.is_authenticated:
        return redirect("inicio")
    contexto = {"usuario": ""}
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        clave = request.POST.get("password", "")
        contexto["usuario"] = username
        bloqueo, _ = BloqueoAcceso.objects.get_or_create(username=username.lower())
        if bloqueo.esta_bloqueado():
            minutos = int((bloqueo.bloqueado_hasta - timezone.now()).total_seconds() // 60) + 1
            messages.error(request, f"Cuenta bloqueada temporalmente por intentos fallidos. Intente en {minutos} min.")
            registrar(request, "Acceso bloqueado", username)
            return render(request, "seguridad/login.html", contexto, status=403)
        usuario = authenticate(request, username=username, password=clave)
        if usuario is not None and usuario.is_active:
            bloqueo.intentos, bloqueo.bloqueado_hasta = 0, None
            bloqueo.save()
            login(request, usuario)
            registrar(request, "Inicio de sesión")
            return redirect(request.GET.get("next") or "inicio")
        bloqueo.intentos += 1
        if bloqueo.intentos >= settings.MAX_INTENTOS_LOGIN:
            bloqueo.bloqueado_hasta = timezone.now() + timedelta(minutes=settings.MINUTOS_BLOQUEO)
            bloqueo.intentos = 0
            messages.error(request, f"Demasiados intentos fallidos. La cuenta queda bloqueada {settings.MINUTOS_BLOQUEO} minutos.")
        else:
            restantes = settings.MAX_INTENTOS_LOGIN - bloqueo.intentos
            messages.error(request, f"Usuario o contraseña incorrectos. Le quedan {restantes} intento(s).")
        bloqueo.save()
        registrar(request, "Intento fallido de inicio de sesión", username)
    return render(request, "seguridad/login.html", contexto)


def cerrar_sesion(request):
    if request.user.is_authenticated:
        registrar(request, "Cierre de sesión")
    logout(request)
    return redirect("login")


@rol_requerido(Rol.ADMIN)
def bitacora(request):
    registros = Bitacora.objects.select_related("usuario")
    accion = request.GET.get("accion", "")
    if accion:
        registros = registros.filter(accion__icontains=accion)
    pagina = Paginator(registros, 30).get_page(request.GET.get("page"))
    return render(request, "seguridad/bitacora.html", {"pagina": pagina, "accion": accion})


@rol_requerido(Rol.ADMIN)
def usuarios(request):
    lista = User.objects.select_related("perfil", "perfil__cliente").order_by("username")
    return render(request, "seguridad/usuarios.html", {"usuarios": lista})
