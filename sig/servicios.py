"""Servicios del módulo SIG: carga de capas, motor de validación y geocodificación."""
import logging
import os
import shutil
import subprocess
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from django.conf import settings
from django.contrib.gis.gdal import DataSource
from django.db import connection, transaction
from django.utils import timezone
from psycopg2 import sql

from .models import (CapaGeografica, EjecucionValidacion, ReglaValidacion, TiempoRegla)

log = logging.getLogger("sigecen")
FORMATOS = (".gpkg", ".geojson", ".json", ".shp")


class ErrorCarga(Exception):
    """Error comprensible para el usuario al cargar una capa."""


# ------------------------------------------------------------------ inspección de archivos
def preparar_archivo(ruta):
    """Si es un .zip (Shapefile comprimido) lo descomprime y devuelve la ruta del archivo geográfico."""
    ruta = Path(ruta)
    if ruta.suffix.lower() == ".zip":
        destino = Path(tempfile.mkdtemp(prefix="sigecen_zip_"))
        with zipfile.ZipFile(ruta) as z:
            for miembro in z.namelist():
                if miembro.startswith("/") or ".." in Path(miembro).parts:
                    raise ErrorCarga("El archivo comprimido contiene rutas no permitidas.")
            z.extractall(destino)
        candidatos = [p for p in destino.rglob("*") if p.suffix.lower() in FORMATOS]
        if not candidatos:
            raise ErrorCarga("El .zip no contiene ningún archivo .shp, .gpkg o .geojson.")
        return candidatos[0]
    if ruta.suffix.lower() not in FORMATOS:
        raise ErrorCarga("Formato no admitido. Use GeoPackage (.gpkg), GeoJSON o Shapefile comprimido (.zip).")
    return ruta


def inspeccionar(ruta):
    """Devuelve sistema de referencia, campos, tipo de geometría y cantidad de objetos de la primera capa."""
    try:
        ds = DataSource(str(ruta))
    except Exception as exc:  # GDALException
        raise ErrorCarga(f"No se pudo leer el archivo: {exc}")
    capa = ds[0]
    srs = capa.srs
    if srs is None:
        raise ErrorCarga("La capa no tiene sistema de referencia definido (falta el archivo .prj). "
                         "Asígnelo en QGIS y vuelva a cargarla.")
    epsg = None
    try:
        srs.identify_epsg()
        epsg = srs.srid
    except Exception:
        epsg = srs.srid
    return {
        "nombre_capa": capa.name,
        "epsg": epsg,
        "srs": srs.name,
        "campos": list(capa.fields),
        "geometria": capa.geom_type.name,
        "cantidad": len(capa),
    }


def _pg_conexion():
    db = settings.DATABASES["default"]
    ssl = db.get("OPTIONS", {}).get("sslmode")
    return (f"PG:host={db['HOST']} port={db['PORT']} dbname={db['NAME']} user={db['USER']}" + (f" sslmode={ssl}" if ssl else ""),
            db["PASSWORD"])


def _ogr2ogr(ruta, tabla, puntos=False, reproyectar=True):
    destino, clave = _pg_conexion()
    cmd = ["ogr2ogr", "-f", "PostgreSQL", destino, str(ruta), "-nln", tabla,
           *(["-t_srs", "EPSG:4326"] if reproyectar else []), "-dim", "XY", "-lco", "GEOMETRY_NAME=geom", "-lco", "LAUNDER=NO",
           "-lco", "SPATIAL_INDEX=NONE", "-lco", "FID=ogc_fid", "--config", "PG_USE_COPY", "YES"]
    cmd += ["-nlt", "POINT", "-explodecollections"] if puntos else ["-nlt", "PROMOTE_TO_MULTI"]
    entorno = dict(os.environ, PGPASSWORD=clave)
    r = subprocess.run(cmd, capture_output=True, text=True, env=entorno)
    if r.returncode != 0:
        raise ErrorCarga("Error al importar la capa: " + (r.stderr.strip().splitlines() or ["desconocido"])[-1])


def _columnas(tabla):
    with connection.cursor() as c:
        c.execute("SELECT column_name FROM information_schema.columns WHERE table_name = %s", [tabla])
        return {r[0] for r in c.fetchall()}


def importar_capa(capa, ruta, campo_codigo, campo_viviendas="", campo_admin=""):
    """Importa el archivo a la base espacial (RF-07). Devuelve la cantidad de objetos cargados."""
    ruta = preparar_archivo(ruta)
    info = inspeccionar(ruta)
    puntos = capa.tipo == CapaGeografica.Tipo.VIVIENDAS
    faltan = [c for c in (campo_codigo, campo_viviendas, campo_admin) if c and c not in info["campos"]]
    if faltan:
        raise ErrorCarga(f"El campo {', '.join(faltan)} no existe. Campos disponibles: {', '.join(info['campos'])}")
    tabla = f"tmp_carga_{uuid.uuid4().hex[:10]}"
    _ogr2ogr(ruta, tabla, puntos, reproyectar=False)
    try:
        cols = _columnas(tabla)
        ident = lambda campo: sql.Identifier(campo) if campo and campo in cols else sql.SQL("NULL")
        with transaction.atomic(), connection.cursor() as c:
            if puntos:
                consulta = sql.SQL(
                    "INSERT INTO sig_vivienda (capa_id, codigo_origen, geom) "
                    "SELECT %s, coalesce({cod}::text, ''), ST_Transform(geom, 4326) FROM {t} WHERE geom IS NOT NULL"
                ).format(cod=ident(campo_codigo), t=sql.Identifier(tabla))
            else:
                consulta = sql.SQL(
                    "INSERT INTO sig_area_empadronamiento (capa_id, codigo_ea, cod_admin, n_viviendas, n_unidades_admin, geom, geom_nativa) "
                    "SELECT %s, {cod}::text, coalesce({adm}::text, ''), round({viv}::numeric)::int, "
                    "greatest(1, coalesce(array_length(string_to_array({adm}::text, ','), 1), 1)), "
                    "ST_Transform(ST_Multi(geom), 4326), ST_Multi(geom) "
                    "FROM {t} WHERE geom IS NOT NULL"
                ).format(cod=ident(campo_codigo), adm=ident(campo_admin), viv=ident(campo_viviendas),
                         t=sql.Identifier(tabla))
            c.execute(consulta, [capa.id])
            n = c.rowcount
    finally:
        with connection.cursor() as c:
            c.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(tabla)))
        if "sigecen_zip_" in str(ruta):
            shutil.rmtree(Path(ruta).parent, ignore_errors=True)
    capa.srid_origen = info["epsg"]
    capa.save(update_fields=["srid_origen"])
    return n


# ------------------------------------------------------------------ motor de validación
def _parametros(regla, capa):
    p = dict(regla.parametros or {})
    if regla.codigo == "RV-04":
        p["regex"] = capa.regex_codigo or "^.+$"
    if regla.codigo == "RV-06":
        if capa.viviendas_min is not None:
            p["min"] = capa.viviendas_min
        if capa.viviendas_max is not None:
            p["max"] = capa.viviendas_max
    return p


def _llamada(regla, ej, capa, p, srid):
    c = regla.codigo
    if c == "RV-01":
        return "SELECT sig_rv01(%s, %s, %s)", [ej, capa, srid]
    if c == "RV-02":
        return "SELECT sig_rv02(%s, %s, %s, %s)", [ej, capa, float(p.get("tolerancia_m2", 1)), srid]
    if c == "RV-03":
        return "SELECT sig_rv03(%s, %s, %s, %s, %s)", [ej, capa, float(p.get("area_min_m2", 1)),
                                                       float(p.get("umbral_grande_m2", 10000)), srid]
    if c == "RV-04":
        return "SELECT sig_rv04(%s, %s, %s)", [ej, capa, p["regex"]]
    if c == "RV-05":
        return "SELECT sig_rv05(%s, %s)", [ej, capa]
    if c == "RV-06":
        return "SELECT sig_rv06(%s, %s, %s, %s)", [ej, capa, int(p.get("min", 0)), int(p.get("max", 10**9))]
    if c == "RV-07":
        return "SELECT sig_rv07(%s, %s)", [ej, capa]
    if c == "RV-08":
        return "SELECT sig_rv08(%s, %s, %s, %s)", [ej, capa, float(p.get("area_min_m2", 500)), srid]
    raise ValueError(f"Regla desconocida {c}")


def ejecutar_validacion(capa, codigos, usuario=None):
    """Ejecuta las reglas seleccionadas sobre una capa (RF-08) y registra errores y tiempos."""
    reglas = list(ReglaValidacion.objects.filter(codigo__in=codigos, activa=True, aplica_a=capa.tipo))
    ej = EjecucionValidacion.objects.create(capa=capa, usuario=usuario,
                                            reglas=", ".join(r.codigo for r in reglas))
    total = 0
    try:
        for regla in reglas:
            consulta, args = _llamada(regla, ej.id, capa.id, _parametros(regla, capa), capa.srid_origen)
            t0 = time.perf_counter()
            with transaction.atomic(), connection.cursor() as c:
                c.execute(consulta, args)
                n = c.fetchone()[0]
            TiempoRegla.objects.create(ejecucion=ej, regla=regla, segundos=round(time.perf_counter() - t0, 3), errores=n)
            total += n
        ej.estado = EjecucionValidacion.Estado.FINALIZADA
    except Exception as exc:
        log.exception("Fallo en la validación %s", ej.id)
        ej.estado = EjecucionValidacion.Estado.FALLIDA
        ej.detalle = str(exc)[:2000]
    ej.total_errores = total
    ej.fin = timezone.now()
    ej.save()
    return ej


def geocodificar(capa_viviendas, capa_areas):
    """Asigna cada vivienda a su área (RF-10) y actualiza el número de viviendas por área."""
    with connection.cursor() as c:
        c.execute("ANALYZE sig_vivienda; ANALYZE sig_area_empadronamiento;")
    t0 = time.perf_counter()
    with transaction.atomic(), connection.cursor() as c:
        c.execute("SELECT sig_geocodificar(%s, %s)", [capa_viviendas.id, capa_areas.id])
        asignadas = c.fetchone()[0]
        c.execute("""
            SELECT count(*) FILTER (WHERE a.n_viviendas IS NOT NULL),
                   count(*) FILTER (WHERE a.n_viviendas = coalesce(v.n, 0))
            FROM sig_area_empadronamiento a
            LEFT JOIN (SELECT area_id, count(*) n FROM sig_vivienda WHERE capa_id = %s GROUP BY 1) v ON v.area_id = a.id
            WHERE a.capa_id = %s AND v.n IS NOT NULL""", [capa_viviendas.id, capa_areas.id])
        con_declaradas, coinciden = c.fetchone()
    total = capa_viviendas.viviendas.count()
    return {"total": total, "asignadas": asignadas, "sin_area": total - asignadas,
            "areas_con_conteo": con_declaradas, "areas_coinciden": coinciden,
            "segundos": round(time.perf_counter() - t0, 2)}
