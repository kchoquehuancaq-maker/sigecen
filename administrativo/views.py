from django.contrib import messages
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from seguridad.models import Rol
from seguridad.utils import registrar, rol_de, rol_requerido

from .forms import (ClienteForm, CotizacionForm, EntregableForm, HitoForm, LineasFormSet, ProyectoForm)
from .models import Cliente, Cotizacion, Entregable, HitoPago, Proyecto
from .pdf import cotizacion_pdf

INTERNOS = (Rol.GERENTE, Rol.TECNICO)


# ------------------------------------------------------------------ clientes (CU-03)
@rol_requerido(Rol.GERENTE)
def clientes(request):
    q = request.GET.get("q", "")
    lista = Cliente.objects.annotate(n_proyectos=Count("proyectos"))
    if q:
        lista = lista.filter(Q(razon_social__icontains=q) | Q(pais__icontains=q))
    return render(request, "administrativo/clientes.html", {"clientes": lista, "q": q})


@rol_requerido(Rol.GERENTE)
def cliente_form(request, pk=None):
    cliente = get_object_or_404(Cliente, pk=pk) if pk else None
    form = ClienteForm(request.POST or None, instance=cliente)
    if request.method == "POST" and form.is_valid():
        c = form.save()
        registrar(request, "Cliente guardado", c.razon_social)
        messages.success(request, f"Cliente «{c.razon_social}» guardado.")
        return redirect("clientes")
    return render(request, "administrativo/form.html", {"form": form, "titulo": "Editar cliente" if pk else "Nuevo cliente",
                                                         "volver": "clientes"})


# ------------------------------------------------------------------ proyectos (CU-04)
@rol_requerido(*INTERNOS)
def proyectos(request):
    estado = request.GET.get("estado", "")
    lista = Proyecto.objects.select_related("cliente", "responsable").prefetch_related("capas", "hitos", "entregables")
    if estado:
        lista = lista.filter(estado=estado)
    return render(request, "administrativo/proyectos.html",
                  {"proyectos": lista, "estado": estado, "estados": Proyecto.Estado.choices})


@rol_requerido(*INTERNOS)
def proyecto_detalle(request, pk):
    p = get_object_or_404(Proyecto.objects.select_related("cliente", "responsable"), pk=pk)
    return render(request, "administrativo/proyecto_detalle.html", {
        "p": p, "tab": request.GET.get("tab", "resumen"),
        "cotizaciones": p.cotizaciones.prefetch_related("lineas"),
        "hitos": p.hitos.all(), "capas": p.capas.all(), "entregables": p.entregables.all(),
    })


@rol_requerido(Rol.GERENTE)
def proyecto_form(request, pk=None):
    proyecto = get_object_or_404(Proyecto, pk=pk) if pk else None
    form = ProyectoForm(request.POST or None, instance=proyecto,
                        initial=None if pk else {"responsable": request.user, "fecha_inicio": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        p = form.save()
        registrar(request, "Proyecto guardado", p.nombre)
        messages.success(request, f"Proyecto «{p.nombre}» guardado.")
        return redirect("proyecto", pk=p.pk)
    return render(request, "administrativo/form.html", {"form": form, "titulo": "Editar proyecto" if pk else "Nuevo proyecto",
                                                         "volver": "proyectos"})


# ------------------------------------------------------------------ cotizaciones (CU-05)
@rol_requerido(Rol.GERENTE)
def cotizacion_form(request, proyecto_pk, pk=None):
    proyecto = get_object_or_404(Proyecto, pk=proyecto_pk)
    cot = get_object_or_404(Cotizacion, pk=pk, proyecto=proyecto) if pk else Cotizacion(proyecto=proyecto)
    form = CotizacionForm(request.POST or None, instance=cot)
    lineas = LineasFormSet(request.POST or None, instance=cot)
    if request.method == "POST" and form.is_valid() and lineas.is_valid():
        cot = form.save()
        lineas.instance = cot
        lineas.save()
        registrar(request, "Cotización guardada", f"{cot} total {cot.total}")
        messages.success(request, f"Cotización guardada. Total: {cot.moneda} {cot.total:,.2f}")
        return redirect(f"/administracion/proyectos/{proyecto.pk}/?tab=cotizaciones")
    return render(request, "administrativo/cotizacion_form.html", {"form": form, "lineas": lineas, "p": proyecto, "cot": cot})


@rol_requerido(Rol.GERENTE)
def cotizacion_descargar(request, pk):
    cot = get_object_or_404(Cotizacion.objects.select_related("proyecto__cliente"), pk=pk)
    registrar(request, "Cotización PDF", str(cot))
    r = HttpResponse(cotizacion_pdf(cot), content_type="application/pdf")
    r["Content-Disposition"] = f'inline; filename="COT-{cot.id:04d}.pdf"'
    return r


# ------------------------------------------------------------------ hitos de pago (RF-06)
@rol_requerido(Rol.GERENTE)
def hito_form(request, proyecto_pk, pk=None):
    proyecto = get_object_or_404(Proyecto, pk=proyecto_pk)
    hito = get_object_or_404(HitoPago, pk=pk, proyecto=proyecto) if pk else HitoPago(proyecto=proyecto)
    form = HitoForm(request.POST or None, instance=hito)
    if request.method == "POST" and form.is_valid():
        form.save()
        registrar(request, "Hito de pago guardado", f"{proyecto}: {hito.descripcion}")
        return redirect(f"/administracion/proyectos/{proyecto.pk}/?tab=hitos")
    return render(request, "administrativo/form.html", {"form": form, "titulo": f"Hito de pago · {proyecto}",
                                                         "volver_url": f"/administracion/proyectos/{proyecto.pk}/?tab=hitos"})


@rol_requerido(Rol.GERENTE)
@require_POST
def hito_pagar(request, pk):
    hito = get_object_or_404(HitoPago, pk=pk)
    hito.pagado, hito.fecha_pago = True, timezone.localdate()
    hito.save()
    registrar(request, "Hito marcado como pagado", f"{hito.proyecto}: {hito.descripcion}")
    messages.success(request, f"Hito «{hito.descripcion}» marcado como pagado.")
    return redirect(f"/administracion/proyectos/{hito.proyecto_id}/?tab=hitos")


# ------------------------------------------------------------------ entregables (CU-11)
@rol_requerido(*INTERNOS)
def entregable_form(request, proyecto_pk):
    proyecto = get_object_or_404(Proyecto, pk=proyecto_pk)
    ultimo = proyecto.entregables.order_by("-version").first()
    form = EntregableForm(request.POST or None, request.FILES or None,
                          instance=Entregable(proyecto=proyecto),
                          initial={"version": (ultimo.version + 1) if ultimo else 1})
    if request.method == "POST" and form.is_valid():
        e = form.save(commit=False)
        if e.publicado:
            e.fecha_publicacion = timezone.now()
        e.save()
        registrar(request, "Entregable cargado", f"{proyecto}: {e}")
        messages.success(request, f"Entregable «{e}» guardado.")
        return redirect(f"/administracion/proyectos/{proyecto.pk}/?tab=entregables")
    return render(request, "administrativo/form.html", {"form": form, "titulo": f"Nuevo entregable · {proyecto}",
                                                         "multipart": True,
                                                         "volver_url": f"/administracion/proyectos/{proyecto.pk}/?tab=entregables"})


@rol_requerido(*INTERNOS)
@require_POST
def entregable_publicar(request, pk):
    e = get_object_or_404(Entregable, pk=pk)
    e.publicado, e.fecha_publicacion = True, timezone.now()
    e.save()
    registrar(request, "Entregable publicado", f"{e.proyecto}: {e}")
    messages.success(request, f"«{e}» publicado al cliente.")
    return redirect(f"/administracion/proyectos/{e.proyecto_id}/?tab=entregables")


def entregable_descargar(request, pk):
    """Descarga controlada: el personal interno descarga todo; el cliente solo lo publicado de su institución."""
    if not request.user.is_authenticated:
        return redirect("login")
    e = get_object_or_404(Entregable.objects.select_related("proyecto"), pk=pk)
    rol = rol_de(request.user)
    if rol == Rol.CLIENTE:
        cliente_id = getattr(getattr(request.user, "perfil", None), "cliente_id", None)
        if not e.publicado or e.proyecto.cliente_id != cliente_id:
            raise Http404
    elif rol is None:
        raise Http404
    Entregable.objects.filter(pk=e.pk).update(descargas=e.descargas + 1)
    registrar(request, "Descarga de entregable", f"{e.proyecto}: {e}")
    return FileResponse(e.archivo.open("rb"), as_attachment=True, filename=e.archivo.name.split("/")[-1])
