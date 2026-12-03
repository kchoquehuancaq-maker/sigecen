import json
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from administrativo.models import HitoPago, Proyecto
from seguridad.models import Rol
from seguridad.utils import registrar, rol_de, rol_requerido
from sig.models import CapaGeografica, EjecucionValidacion, ErrorValidacion

from .pdf import calidad_pdf


def inicio(request):
    if not request.user.is_authenticated:
        return redirect("login")
    return redirect("portal" if rol_de(request.user) == Rol.CLIENTE else "panel")


@rol_requerido(Rol.GERENTE, Rol.TECNICO)
def panel(request):
    """Panel de control (RF-15)."""
    hoy = timezone.localdate()
    proyectos = Proyecto.objects.exclude(estado=Proyecto.Estado.CERRADO).select_related("cliente").prefetch_related(
        "capas", "hitos", "entregables")
    inicio_mes = hoy.replace(day=1)
    ejec_mes = EjecucionValidacion.objects.filter(inicio__date__gte=inicio_mes)
    por_cobrar = HitoPago.objects.filter(pagado=False).aggregate(s=Sum("monto"))["s"] or Decimal("0")
    vencidos = HitoPago.objects.filter(pagado=False, fecha_prevista__lt=hoy).count()
    pendientes = ErrorValidacion.objects.filter(estado=ErrorValidacion.Estado.PENDIENTE).count()
    errores_regla = list(ErrorValidacion.objects.values("regla_id").annotate(
        total=Count("id"), pendientes=Count("id", filter=Q(estado="PENDIENTE"))).order_by("regla_id"))
    ultimas = EjecucionValidacion.objects.select_related("capa__proyecto", "usuario")[:6]
    return render(request, "reportes/panel.html", {
        "proyectos": proyectos, "n_activos": proyectos.count(),
        "n_validaciones_mes": ejec_mes.count(), "n_capas": CapaGeografica.objects.count(),
        "pendientes": pendientes, "por_cobrar": por_cobrar, "vencidos": vencidos, "ultimas": ultimas,
        "grafico": json.dumps({"reglas": [e["regla_id"] for e in errores_regla],
                               "total": [e["total"] for e in errores_regla],
                               "pendientes": [e["pendientes"] for e in errores_regla]}),
    })


def _resumen_calidad(ej):
    filas = []
    for t in ej.tiempos.select_related("regla"):
        q = ej.errores.filter(regla_id=t.regla_id)
        filas.append({"codigo": t.regla_id, "nombre": t.regla.nombre, "errores": t.errores,
                      "pendientes": q.filter(estado="PENDIENTE").count(), "corregidos": q.filter(estado="CORREGIDO").count(),
                      "excepciones": q.filter(estado="EXCEPCION").count(), "segundos": t.segundos})
    return filas


def puede_ver_ejecucion(user, ej):
    rol = rol_de(user)
    if rol == Rol.CLIENTE:
        cliente_id = getattr(getattr(user, "perfil", None), "cliente_id", None)
        return ej.capa.proyecto.cliente_id == cliente_id and ej.capa.estado != CapaGeografica.Estado.CARGADA
    return rol is not None


def reporte_calidad(request, pk):
    if not request.user.is_authenticated:
        return redirect("login")
    ej = get_object_or_404(EjecucionValidacion.objects.select_related("capa__proyecto__cliente", "usuario"), pk=pk)
    if not puede_ver_ejecucion(request.user, ej):
        return HttpResponse(status=404)
    filas = _resumen_calidad(ej)
    formato = request.GET.get("formato")
    if formato == "pdf":
        registrar(request, "Reporte de calidad PDF", str(ej))
        r = HttpResponse(calidad_pdf(ej, filas), content_type="application/pdf")
        r["Content-Disposition"] = f'inline; filename="reporte_calidad_{ej.id}.pdf"'
        return r
    if formato == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Resumen"
        ws.append(["Reporte de calidad cartográfica – SIGECEN"])
        ws.append(["Proyecto", str(ej.capa.proyecto)]); ws.append(["Capa", ej.capa.nombre])
        ws.append(["Fecha", ej.inicio.strftime("%d/%m/%Y %H:%M")]); ws.append([])
        ws.append(["Regla", "Nombre", "Errores", "Pendientes", "Corregidos", "Excepciones", "Segundos"])
        for f in filas:
            ws.append([f["codigo"], f["nombre"], f["errores"], f["pendientes"], f["corregidos"], f["excepciones"], float(f["segundos"])])
        ws2 = wb.create_sheet("Errores")
        ws2.append(["ID", "Regla", "Área", "Descripción", "Medida", "Estado", "Observación"])
        for e in ej.errores.select_related("area"):
            ws2.append([e.id, e.regla_id, str(e.area) if e.area_id else "", e.descripcion,
                        float(e.medida) if e.medida is not None else None, e.get_estado_display(), e.observacion])
        for hoja, fila in ((ws, 6), (ws2, 1)):
            for celda in hoja[fila]:
                celda.font = Font(bold=True, color="FFFFFF")
                celda.fill = PatternFill("solid", fgColor="1F4E79")
        ws.column_dimensions["B"].width = 40; ws2.column_dimensions["D"].width = 70
        buf = BytesIO(); wb.save(buf)
        registrar(request, "Reporte de calidad Excel", str(ej))
        r = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        r["Content-Disposition"] = f'attachment; filename="reporte_calidad_{ej.id}.xlsx"'
        return r
    return render(request, "reportes/calidad.html", {"ej": ej, "filas": filas})


@rol_requerido(Rol.GERENTE)
def reporte_financiero(request):
    hitos = HitoPago.objects.select_related("proyecto__cliente").order_by("pagado", "fecha_prevista")
    if request.GET.get("formato") == "xlsx":
        wb = Workbook(); ws = wb.active; ws.title = "Hitos de pago"
        ws.append(["Proyecto", "Cliente", "Hito", "%", "Monto (USD)", "Fecha prevista", "Pagado", "Fecha de pago"])
        for h in hitos:
            ws.append([h.proyecto.nombre, h.proyecto.cliente.razon_social, h.descripcion, float(h.porcentaje),
                       float(h.monto), h.fecha_prevista, "Sí" if h.pagado else "No", h.fecha_pago])
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E79")
        buf = BytesIO(); wb.save(buf)
        r = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        r["Content-Disposition"] = 'attachment; filename="reporte_financiero.xlsx"'
        return r
    tot = hitos.aggregate(cobrado=Sum("monto", filter=Q(pagado=True)), pendiente=Sum("monto", filter=Q(pagado=False)))
    return render(request, "reportes/financiero.html", {"hitos": hitos, "tot": tot, "hoy": timezone.localdate()})


@rol_requerido(Rol.GERENTE, Rol.TECNICO)
def reportes(request):
    ejecuciones = EjecucionValidacion.objects.select_related("capa__proyecto")[:30]
    return render(request, "reportes/indice.html", {"ejecuciones": ejecuciones})
