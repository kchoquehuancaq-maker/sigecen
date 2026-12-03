"""Caso de prueba CP-08: siembra 25 errores conocidos en una copia de una capa real
y verifica cuántos detecta el motor de validación.

Uso:  python manage.py prueba_cp08 [--capa ID]   (por defecto, «EA originales de la muestra»)
"""
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from sig import servicios
from sig.models import CapaGeografica

SEMBRAR = r"""
CREATE TEMP TABLE cand ON COMMIT DROP AS
SELECT id, codigo_ea, geom, row_number() OVER (ORDER BY codigo_ea, id) AS r
FROM sig_area_empadronamiento WHERE capa_id = %(p)s AND ST_IsValid(geom) AND ST_NumGeometries(geom) = 1;

CREATE TEMP TABLE sembrado (n serial, regla text, area_id bigint, detalle text, geom geometry) ON COMMIT DROP;

CREATE TEMP TABLE libre ON COMMIT DROP AS
SELECT c.id, p.pt FROM cand c CROSS JOIN LATERAL (
  SELECT ST_SetSRID(ST_MakePoint(ST_X(ST_Centroid(c.geom)) + d.dx, ST_Y(ST_Centroid(c.geom)) + d.dy), 4326) AS pt
  FROM (VALUES (0.0,1),(0.0,-1),(1,0.0),(-1,0.0),(1,1),(-1,-1),(1,-1),(-1,1)) o(ox, oy)
  CROSS JOIN (VALUES (1),(2),(3),(5),(8)) k(f)
  CROSS JOIN LATERAL (SELECT (ST_XMax(c.geom) - ST_XMin(c.geom)) / 2 * o.ox + 0.003 * k.f * o.ox AS dx,
                             (ST_YMax(c.geom) - ST_YMin(c.geom)) / 2 * o.oy + 0.003 * k.f * o.oy AS dy) d
  WHERE NOT EXISTS (SELECT 1 FROM sig_area_empadronamiento a WHERE a.capa_id = %(p)s
        AND ST_DWithin(a.geom::geography, ST_SetSRID(ST_MakePoint(ST_X(ST_Centroid(c.geom)) + d.dx,
                                                             ST_Y(ST_Centroid(c.geom)) + d.dy), 4326)::geography, 250))
  ORDER BY k.f LIMIT 1) p;

-- RV-01: parte con autointersección (moño) en un lugar libre
WITH b AS (SELECT l.id, ST_X(l.pt) x, ST_Y(l.pt) y FROM libre l JOIN cand c USING (id) WHERE c.r IN (3, 8, 13, 18, 23))
UPDATE sig_area_empadronamiento a SET geom = ST_Multi(ST_Collect(ST_GeometryN(a.geom, 1),
   ST_GeomFromText(format('POLYGON((%%s %%s,%%s %%s,%%s %%s,%%s %%s,%%s %%s))',
     b.x - 0.0008, b.y - 0.0008, b.x + 0.0008, b.y + 0.0008, b.x + 0.0008, b.y - 0.0008,
     b.x - 0.0008, b.y + 0.0008, b.x - 0.0008, b.y - 0.0008), 4326))) FROM b WHERE a.id = b.id;
INSERT INTO sembrado (regla, area_id, detalle) SELECT 'RV-01', id, 'parte con autointersección' FROM cand WHERE r IN (3, 8, 13, 18, 23);

-- RV-02: círculo de hasta 60 m dentro de la EA vecina más cercana
CREATE TEMP TABLE sup ON COMMIT DROP AS
SELECT s.id, v.id AS vecina, ST_Buffer(((v.mic).center)::geography, LEAST(60, (v.mic).radius * 111000 * 0.6))::geometry AS circ
FROM cand s CROSS JOIN LATERAL (SELECT c2.id, ST_MaximumInscribedCircle(c2.geom) AS mic FROM cand c2
  WHERE c2.id <> s.id ORDER BY c2.geom <-> s.geom LIMIT 1) v WHERE s.r IN (30, 35, 40, 45, 50);
UPDATE sig_area_empadronamiento a SET geom = ST_Multi(ST_Collect(ST_GeometryN(a.geom, 1), sup.circ)) FROM sup WHERE a.id = sup.id;
INSERT INTO sembrado (regla, area_id, detalle, geom) SELECT 'RV-02', id, 'se superpone con el área ' || vecina, circ FROM sup;

-- RV-03: hueco circular interior de hasta 40 m
CREATE TEMP TABLE hue ON COMMIT DROP AS
SELECT id, ST_Buffer((ST_MaximumInscribedCircle(geom)).center::geography,
                     LEAST(40, (ST_MaximumInscribedCircle(geom)).radius * 111000 * 0.5))::geometry AS circ
FROM cand WHERE r IN (60, 65, 70, 75, 80);
UPDATE sig_area_empadronamiento a SET geom = ST_Multi(ST_Difference(a.geom, hue.circ)) FROM hue WHERE a.id = hue.id;
INSERT INTO sembrado (regla, area_id, detalle, geom) SELECT 'RV-03', id, 'hueco circular interior', circ FROM hue;

-- RV-04: 2 duplicados, 2 con formato incorrecto y 1 vacío
UPDATE sig_area_empadronamiento a SET codigo_ea = (SELECT codigo_ea FROM cand WHERE r = 1) FROM cand c WHERE c.id = a.id AND c.r = 90;
UPDATE sig_area_empadronamiento a SET codigo_ea = (SELECT codigo_ea FROM cand WHERE r = 2) FROM cand c WHERE c.id = a.id AND c.r = 95;
UPDATE sig_area_empadronamiento a SET codigo_ea = '40A015'  FROM cand c WHERE c.id = a.id AND c.r = 100;
UPDATE sig_area_empadronamiento a SET codigo_ea = '4010150' FROM cand c WHERE c.id = a.id AND c.r = 105;
UPDATE sig_area_empadronamiento a SET codigo_ea = NULL      FROM cand c WHERE c.id = a.id AND c.r = 110;
INSERT INTO sembrado (regla, area_id, detalle) SELECT 'RV-04', id,
  CASE r WHEN 90 THEN 'código duplicado' WHEN 95 THEN 'código duplicado' WHEN 100 THEN 'formato: letra'
         WHEN 105 THEN 'formato: 7 dígitos' ELSE 'código vacío' END FROM cand WHERE r IN (90, 95, 100, 105, 110);

-- RV-08: astilla de ~200 m² separada de la EA
CREATE TEMP TABLE ast ON COMMIT DROP AS
SELECT l.id, ST_Buffer(l.pt::geography, 8)::geometry AS circ FROM libre l JOIN cand c USING (id) WHERE c.r IN (120, 125, 130, 135, 140);
UPDATE sig_area_empadronamiento a SET geom = ST_Multi(ST_Collect(ST_GeometryN(a.geom, 1), ast.circ)) FROM ast WHERE a.id = ast.id;
INSERT INTO sembrado (regla, area_id, detalle, geom) SELECT 'RV-08', id, 'astilla de ~200 m²', circ FROM ast;
"""

DETECCION = """
SELECT s.regla, count(*) AS sembrados, count(*) FILTER (WHERE EXISTS (
  SELECT 1 FROM sig_error_validacion e WHERE e.ejecucion_id = %(ej)s AND e.regla_id = s.regla AND (
       (s.regla IN ('RV-01', 'RV-04') AND e.area_id = s.area_id)
    OR (s.regla = 'RV-08' AND e.area_id = s.area_id AND ST_Intersects(e.geom, s.geom))
    OR (s.regla = 'RV-02' AND s.area_id IN (e.area_id, e.area_2_id) AND ST_Intersects(e.geom, s.geom))
    OR (s.regla = 'RV-03' AND ST_Intersects(e.geom, ST_PointOnSurface(s.geom)))))) AS detectados
FROM sembrado s GROUP BY 1 ORDER BY 1
"""


class Command(BaseCommand):
    help = "CP-08: siembra 25 errores conocidos en una copia de una capa y mide la detección"

    def add_arguments(self, parser):
        parser.add_argument("--capa", type=int)

    def handle(self, *args, **o):
        base = (CapaGeografica.objects.filter(pk=o["capa"]).first() if o["capa"]
                else CapaGeografica.objects.filter(nombre="EA originales de la muestra").first())
        if not base:
            raise CommandError("No se encontró la capa base. Ejecute primero cargar_demo.")
        CapaGeografica.objects.filter(proyecto=base.proyecto, nombre="Prueba CP-08 (errores sembrados)").delete()
        copia = CapaGeografica.objects.create(proyecto=base.proyecto, nombre="Prueba CP-08 (errores sembrados)",
                                              regex_codigo=base.regex_codigo, srid_origen=base.srid_origen,
                                              archivo_origen=f"copia de «{base.nombre}»", cargada_por=base.cargada_por)
        with transaction.atomic(), connection.cursor() as c:
            c.execute("""INSERT INTO sig_area_empadronamiento (capa_id, codigo_ea, cod_admin, n_viviendas, n_unidades_admin, geom)
                         SELECT %s, codigo_ea, cod_admin, n_viviendas, n_unidades_admin, geom
                         FROM sig_area_empadronamiento WHERE capa_id = %s ORDER BY id""", [copia.id, base.id])
            c.execute(SEMBRAR, {"p": copia.id})
            usuario = User.objects.filter(username="tecnico").first()
            ej = servicios.ejecutar_validacion(copia, ["RV-01", "RV-02", "RV-03", "RV-04", "RV-08"], usuario)
            c.execute(DETECCION, {"ej": ej.id})
            filas = c.fetchall()
        tot_s = sum(f[1] for f in filas); tot_d = sum(f[2] for f in filas)
        self.stdout.write("\nCP-08 · Errores sembrados frente a errores detectados")
        self.stdout.write(f"Capa: {copia.nombre} (copia de «{base.nombre}», {copia.areas.count()} áreas) · validación #{ej.id}")
        self.stdout.write("-" * 46)
        self.stdout.write(f"{'Regla':<8}{'Sembrados':>12}{'Detectados':>12}")
        for regla, s, d in filas:
            self.stdout.write(f"{regla:<8}{s:>12}{d:>12}")
        self.stdout.write("-" * 46)
        self.stdout.write(f"{'Total':<8}{tot_s:>12}{tot_d:>12}   ({100 * tot_d / tot_s:.0f} %)")
        self.stdout.write(f"Errores totales reportados por la validación: {ej.total_errores} "
                          f"(incluye los que ya existían en la capa real). Tiempo: {ej.segundos} s")
        estilo = self.style.SUCCESS if tot_d == tot_s else self.style.ERROR
        self.stdout.write(estilo("RESULTADO: APROBADO" if tot_d == tot_s else "RESULTADO: OBSERVADO"))
