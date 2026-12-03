import json
import os
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Count
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from seguridad.models import Rol
from seguridad.utils import registrar, rol_requerido

from . import servicios
from .forms import CargaCapaForm, ConfigCapaForm, GeocodificacionForm, RevisionErrorForm, ValidacionForm
from .models import CapaGeografica, EjecucionValidacion, ErrorValidacion, ReglaValidacion

TECNICOS = (Rol.TECNICO, Rol.GERENTE)


@rol_requerido(*TECNICOS)
def capas(request):
    lista = CapaGeografica.objects.select_related("proyecto").annotate(
        n_areas=Count("areas", distinct=True), n_ejec=Count("ejecuciones", distinct=True))
    pid = request.GET.get("proyecto")
    if pid:
        lista = lista.filter(proyecto_id=pid)
    return render(request, "sig/capas.html", {"capas": lista})


@rol_requerido(*TECNICOS)
def capa_cargar(request):
    """CU-07 Cargar capa geográfica."""
    form = CargaCapaForm(request.POST or None, request.FILES or None,
                         initial={"proyecto": request.GET.get("proyecto")})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        archivo = d["archivo"]
        tmpdir = Path(tempfile.mkdtemp(prefix="sigecen_up_"))
        ruta = tmpdir / Path(archivo.name).name
        with open(ruta, "wb") as f:
            for trozo in archivo.chunks():
                f.write(trozo)
        capa = CapaGeografica.objects.create(
            proyecto=d["proyecto"], nombre=d["nombre"], tipo=d["tipo"], archivo_origen=archivo.name,
            regex_codigo=d["regex_codigo"] or "^.+$", viviendas_min=d["viviendas_min"],
            viviendas_max=d["viviendas_max"], cargada_por=request.user)
        try:
            n = servicios.importar_capa(capa, ruta, d["campo_codigo"], d["campo_viviendas"], d["campo_admin"])
        except servicios.ErrorCarga as exc:
            capa.delete()
            form.add_error("archivo", str(exc))
            registrar(request, "Carga de capa rechazada", f"{archivo.name}: {exc}")
        else:
            registrar(request, "Capa cargada", f"{capa}: {n} objetos desde {archivo.name}")
            messages.success(request, f"Capa «{capa.nombre}» cargada: {n:,} objetos. Sistema de origen "
                                      f"EPSG:{capa.srid_origen}; visualización en EPSG:4326.".replace(",", " "))
            return redirect("capa", pk=capa.pk)
        finally:
            for p in tmpdir.glob("*"):
                p.unlink(missing_ok=True)
            tmpdir.rmdir()
    return render(request, "sig/capa_cargar.html", {"form": form})


@rol_requerido(*TECNICOS)
def capa_detalle(request, pk):
    capa = get_object_or_404(CapaGeografica.objects.select_related("proyecto"), pk=pk)
    form = ConfigCapaForm(request.POST or None, instance=capa)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Parámetros de la capa actualizados.")
        return redirect("capa", pk=pk)
    ultima = capa.ejecuciones.filter(estado=EjecucionValidacion.Estado.FINALIZADA).first()
    return render(request, "sig/capa_detalle.html", {
        "capa": capa, "form": form, "ejecuciones": capa.ejecuciones.select_related("usuario")[:15],
        "ultima": ultima, "cantidad": capa.cantidad})


@rol_requerido(*TECNICOS)
@require_POST
def capa_estado(request, pk):
    capa = get_object_or_404(CapaGeografica, pk=pk)
    nuevo = request.POST.get("estado")
    ultima = capa.ejecuciones.filter(estado=EjecucionValidacion.Estado.FINALIZADA).first()
    if nuevo == CapaGeografica.Estado.VALIDADA:
        if not ultima:
            messages.error(request, "Primero ejecute una validación sobre la capa.")
        elif ultima.pendientes:
            messages.error(request, f"La última validación tiene {ultima.pendientes} errores pendientes. "
                                    "Corríjalos o regístrelos como excepción justificada.")
        else:
            capa.estado = nuevo
    elif nuevo == CapaGeografica.Estado.APROBADA and capa.estado == CapaGeografica.Estado.VALIDADA:
        capa.estado = nuevo
    if capa.estado == nuevo:
        capa.save()
        registrar(request, f"Capa marcada como {capa.get_estado_display().lower()}", str(capa))
        messages.success(request, f"La capa quedó en estado «{capa.get_estado_display()}».")
    return redirect("capa", pk=pk)


@rol_requerido(*TECNICOS)
def capa_exportar(request, pk):
    """RF-12 Exportar la capa (y sus errores de la última validación) a GeoPackage."""
    capa = get_object_or_404(CapaGeografica, pk=pk)
    db = settings.DATABASES["default"]
    destino = Path(tempfile.mkdtemp()) / f"capa_{capa.id}.gpkg"
    pg = f"PG:host={db['HOST']} port={db['PORT']} dbname={db['NAME']} user={db['USER']}"
    entorno = dict(os.environ, PGPASSWORD=db["PASSWORD"])
    if capa.tipo == CapaGeografica.Tipo.AREAS:
        consulta = (f"SELECT id, codigo_ea, cod_admin, n_viviendas, geom FROM sig_area_empadronamiento WHERE capa_id = {int(capa.id)}")
    else:
        consulta = f"SELECT id, codigo_origen, area_id, geom FROM sig_vivienda WHERE capa_id = {int(capa.id)}"
    subprocess.run(["ogr2ogr", "-f", "GPKG", str(destino), pg, "-sql", consulta, "-nln", "capa"], env=entorno, check=True)
    ultima = capa.ejecuciones.filter(estado=EjecucionValidacion.Estado.FINALIZADA).first()
    if ultima:
        subprocess.run(["ogr2ogr", "-f", "GPKG", "-update", str(destino), pg, "-nln", "errores", "-nlt", "GEOMETRY",
                        "-sql", f"SELECT id, regla_id, area_id, descripcion, medida, estado, observacion, geom "
                                f"FROM sig_error_validacion WHERE ejecucion_id = {int(ultima.id)}"], env=entorno, check=True)
    registrar(request, "Capa exportada", str(capa))
    return FileResponse(open(destino, "rb"), as_attachment=True, filename=f"{capa.nombre}.gpkg".replace(" ", "_"))


# ------------------------------------------------------------------ validación (CU-08 y CU-09)
@rol_requerido(*TECNICOS)
def validar(request):
    form = ValidacionForm(request.POST or None, initial={
        "capa": request.GET.get("capa"), "reglas": ReglaValidacion.objects.filter(activa=True)})
    if request.method == "POST" and form.is_valid():
        capa = form.cleaned_data["capa"]
        codigos = [r.codigo for r in form.cleaned_data["reglas"]]
        ej = servicios.ejecutar_validacion(capa, codigos, request.user)
        registrar(request, "Validación ejecutada", f"{capa}: {ej.total_errores} errores en {ej.segundos} s")
        if ej.estado == EjecucionValidacion.Estado.FALLIDA:
            messages.error(request, f"La validación falló: {ej.detalle[:300]}")
        else:
            messages.success(request, f"Validación terminada en {ej.segundos} s: {ej.total_errores} errores detectados.")
        return redirect("ejecucion", pk=ej.pk)
    return render(request, "sig/validar.html", {"form": form, "reglas": ReglaValidacion.objects.all()})


@rol_requerido(*TECNICOS)
def ejecucion(request, pk):
    ej = get_object_or_404(EjecucionValidacion.objects.select_related("capa__proyecto", "usuario"), pk=pk)
    errores = ej.errores.select_related("regla", "area")
    regla, estado = request.GET.get("regla", ""), request.GET.get("estado", "")
    if regla:
        errores = errores.filter(regla_id=regla)
    if estado:
        errores = errores.filter(estado=estado)
    resumen = ej.errores.values("regla_id", "regla__nombre", "estado").annotate(n=Count("id")).order_by("regla_id")
    por_regla = {}
    for r in resumen:
        d = por_regla.setdefault(r["regla_id"], {"nombre": r["regla__nombre"], "total": 0, "PENDIENTE": 0,
                                                  "CORREGIDO": 0, "EXCEPCION": 0})
        d["total"] += r["n"]
        d[r["estado"]] += r["n"]
    tiempos = {t.regla_id: t for t in ej.tiempos.all()}
    filas = []
    for t in ej.tiempos.select_related("regla"):
        d = por_regla.get(t.regla_id, {"total": 0, "PENDIENTE": 0, "CORREGIDO": 0, "EXCEPCION": 0})
        filas.append({"codigo": t.regla_id, "nombre": t.regla.nombre, "segundos": t.segundos, **d})
    pagina = Paginator(errores, 25).get_page(request.GET.get("page"))
    return render(request, "sig/ejecucion.html", {
        "ej": ej, "filas": filas, "pagina": pagina, "regla": regla, "estado": estado,
        "estados": ErrorValidacion.Estado.choices, "tiempos": tiempos})


@rol_requerido(*TECNICOS)
def error_revisar(request, pk):
    err = get_object_or_404(ErrorValidacion.objects.select_related("ejecucion__capa", "regla"), pk=pk)
    form = RevisionErrorForm(request.POST or None, instance=err)
    if request.method == "POST" and form.is_valid():
        e = form.save(commit=False)
        if e.estado == ErrorValidacion.Estado.EXCEPCION and not e.observacion.strip():
            form.add_error("observacion", "Justifique la excepción (criterio territorial).")
        else:
            e.revisado_por = request.user
            e.save()
            registrar(request, "Error revisado", f"Error {e.id} ({e.regla_id}) → {e.get_estado_display()}")
            messages.success(request, f"Error {e.id} marcado como «{e.get_estado_display()}».")
            return redirect(request.POST.get("volver") or f"/sig/ejecuciones/{e.ejecucion_id}/")
    return render(request, "sig/error_revisar.html", {"err": err, "form": form,
                                                       "volver": request.GET.get("volver", "")})


# ------------------------------------------------------------------ visor de mapas (RF-11)
@rol_requerido(*TECNICOS)
def visor(request, pk):
    capa = get_object_or_404(CapaGeografica.objects.select_related("proyecto"), pk=pk)
    ej_id = request.GET.get("ejecucion")
    ej = capa.ejecuciones.filter(pk=ej_id).first() if ej_id else capa.ejecuciones.filter(
        estado=EjecucionValidacion.Estado.FINALIZADA).first()
    otras = CapaGeografica.objects.filter(proyecto=capa.proyecto).exclude(pk=capa.pk)
    return render(request, "sig/visor.html", {"capa": capa, "ej": ej, "otras": otras,
                                              "foco": request.GET.get("error", "")})


def _geojson(consulta, args):
    with connection.cursor() as c:
        c.execute(consulta, args)
        fila = c.fetchone()[0]
    if isinstance(fila, (dict, list)):
        fila = json.dumps(fila, ensure_ascii=False)
    return HttpResponse(fila or '{"type":"FeatureCollection","features":[]}', content_type="application/geo+json")


@rol_requerido(*TECNICOS)
def api_areas(request, pk):
    capa = get_object_or_404(CapaGeografica, pk=pk)
    if capa.tipo == CapaGeografica.Tipo.VIVIENDAS:
        bbox = [float(x) for x in request.GET.get("bbox", "0,0,0,0").split(",")]
        return _geojson("""
            SELECT json_build_object('type','FeatureCollection','features', coalesce(json_agg(json_build_object(
              'type','Feature','geometry', ST_AsGeoJSON(geom, 6)::json,
              'properties', json_build_object('id', id, 'codigo', codigo_origen, 'area', area_id))), '[]'::json))
            FROM (SELECT * FROM sig_vivienda WHERE capa_id = %s
                  AND geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326) LIMIT 5000) v""", [capa.id, *bbox])
    n = capa.areas.count()
    tol = 0 if n < 500 else (0.00003 if n < 3000 else 0.00008)
    return _geojson("""
        SELECT json_build_object('type','FeatureCollection','features', coalesce(json_agg(json_build_object(
          'type','Feature','geometry', ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, %s), 6)::json,
          'properties', json_build_object('id', id, 'codigo', codigo_ea, 'viviendas', n_viviendas,
                                          'admin', cod_admin))), '[]'::json))
        FROM sig_area_empadronamiento WHERE capa_id = %s""", [tol, capa.id])


@rol_requerido(*TECNICOS)
def api_errores(request, pk):
    return _geojson("""
        SELECT json_build_object('type','FeatureCollection','features', coalesce(json_agg(json_build_object(
          'type','Feature','geometry', ST_AsGeoJSON(geom, 7)::json,
          'properties', json_build_object('id', e.id, 'regla', e.regla_id, 'descripcion', e.descripcion,
                                          'estado', e.estado, 'area', e.area_id)) ORDER BY e.id), '[]'::json))
        FROM sig_error_validacion e WHERE ejecucion_id = %s AND geom IS NOT NULL""", [pk])


# ------------------------------------------------------------------ geocodificación (CU-10)
@rol_requerido(*TECNICOS)
def geocodificacion(request):
    form = GeocodificacionForm(request.POST or None)
    resultado = None
    if request.method == "POST" and form.is_valid():
        v, a = form.cleaned_data["capa_viviendas"], form.cleaned_data["capa_areas"]
        resultado = servicios.geocodificar(v, a)
        resultado.update(capa_viviendas=v, capa_areas=a)
        registrar(request, "Geocodificación", f"{v} → {a}: {resultado['asignadas']} de {resultado['total']} en {resultado['segundos']} s")
        messages.success(request, f"{resultado['asignadas']:,} viviendas asignadas en {resultado['segundos']} s.".replace(",", " "))
    return render(request, "sig/geocodificacion.html", {"form": form, "r": resultado})
