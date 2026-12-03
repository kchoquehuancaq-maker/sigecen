from django.http import Http404
from django.shortcuts import get_object_or_404, render

from administrativo.models import Proyecto
from seguridad.models import Rol
from seguridad.utils import rol_requerido
from sig.models import CapaGeografica, EjecucionValidacion


def _cliente_de(user):
    perfil = getattr(user, "perfil", None)
    return perfil.cliente if perfil else None


@rol_requerido(Rol.CLIENTE)
def portal(request):
    """CU-12 Consultar avance: el cliente solo ve los proyectos de su institución."""
    cliente = _cliente_de(request.user)
    proyectos = Proyecto.objects.filter(cliente=cliente).prefetch_related("capas", "hitos", "entregables") if cliente else []
    return render(request, "portal/inicio.html", {"cliente": cliente, "proyectos": proyectos})


@rol_requerido(Rol.CLIENTE)
def portal_proyecto(request, pk):
    cliente = _cliente_de(request.user)
    if cliente is None:
        raise Http404
    p = get_object_or_404(Proyecto, pk=pk, cliente=cliente)
    capas = p.capas.exclude(estado=CapaGeografica.Estado.CARGADA)
    reportes = [(c, c.ejecuciones.filter(estado=EjecucionValidacion.Estado.FINALIZADA).first()) for c in capas]
    return render(request, "portal/proyecto.html", {
        "p": p, "hitos": p.hitos.all(), "entregables": p.entregables.filter(publicado=True),
        "reportes": [(c, e) for c, e in reportes if e]})
