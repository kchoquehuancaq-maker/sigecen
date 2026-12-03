"""Pruebas automatizadas del módulo SIG (CP-06, CP-07, CP-08 y CP-10 con datos sintéticos)."""
import shutil
import subprocess
import tempfile
import zipfile
from datetime import date
from pathlib import Path

from django.conf import settings
from django.test import TestCase

from administrativo.models import Cliente, Proyecto
from seguridad.models import Rol
from seguridad.tests import CLAVE, crear_usuario

from . import servicios
from .models import CapaGeografica

DATOS = Path(settings.BASE_DIR) / "datos_demo"


def geojson(tmp, nombre, features):
    import json
    ruta = Path(tmp) / nombre
    ruta.write_text(json.dumps({"type": "FeatureCollection",
                                "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32719"}},
                                "features": features}))
    return ruta


def cuadrado(x, y, lado=100, codigo="000001", viv=100):
    return {"type": "Feature", "properties": {"codigo": codigo, "viv": viv}, "geometry": {"type": "Polygon", "coordinates": [[
        [x, y], [x + lado, y], [x + lado, y + lado], [x, y + lado], [x, y]]]}}


class SigTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.tec = crear_usuario("tecnico", Rol.TECNICO)
        cli = Cliente.objects.create(razon_social="INE", tipo="INE", pais="Bolivia")
        self.p = Proyecto.objects.create(cliente=cli, nombre="P", pais="Bolivia", responsable=self.tec,
                                         fecha_inicio=date(2026, 1, 1), fecha_fin=date(2026, 6, 1))
        self.client.login(username="tecnico", password=CLAVE)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cp06_shapefile_sin_prj_es_rechazado(self):
        """CP-06: un Shapefile sin archivo .prj se rechaza indicando la falta de sistema de referencia."""
        src = geojson(self.tmp, "a.geojson", [cuadrado(500000, 8000000)])
        shp = Path(self.tmp) / "areas.shp"
        subprocess.run(["ogr2ogr", "-f", "ESRI Shapefile", str(shp), str(src)], check=True)
        shp.with_suffix(".prj").unlink()
        zipf = Path(self.tmp) / "areas.zip"
        with zipfile.ZipFile(zipf, "w") as z:
            for ext in (".shp", ".shx", ".dbf"):
                z.write(shp.with_suffix(ext), "areas" + ext)
        with open(zipf, "rb") as f:
            r = self.client.post("/sig/capas/cargar/", {"proyecto": self.p.pk, "nombre": "Sin prj", "tipo": "AREAS",
                                                        "archivo": f, "campo_codigo": "codigo", "regex_codigo": "^.+$"})
        self.assertContains(r, "no tiene sistema de referencia")
        self.assertFalse(CapaGeografica.objects.filter(nombre="Sin prj").exists())

    def test_cp07_geopackage_stereo70_reproyectado(self):
        """CP-07: un GeoPackage en Stereo70 (EPSG:3844) se carga y se reproyecta a EPSG:4326."""
        gpkg = Path(self.tmp) / "rumania.gpkg"
        subprocess.run(["ogr2ogr", "-f", "GPKG", str(gpkg), str(DATOS / "rumania_ssu_psu_piloto.gpkg"), "-limit", "20"], check=True)
        with open(gpkg, "rb") as f:
            r = self.client.post("/sig/capas/cargar/", {"proyecto": self.p.pk, "nombre": "SSU Rumania", "tipo": "AREAS",
                                                        "archivo": f, "campo_codigo": "calc_ssu_key",
                                                        "campo_viviendas": "ssu_nr_locuinte", "regex_codigo": "^.+$"}, follow=True)
        capa = CapaGeografica.objects.get(nombre="SSU Rumania")
        self.assertEqual(capa.srid_origen, 3844)
        self.assertEqual(capa.areas.count(), 20)
        a = capa.areas.first()
        self.assertEqual(a.geom.srid, 4326)
        self.assertTrue(20 < a.geom.centroid.x < 30 and 43 < a.geom.centroid.y < 49)  # Rumania en lon/lat
        self.assertContains(r, "EPSG:3844")

    def test_cp08_deteccion_de_errores_sinteticos(self):
        """CP-08 (sintético): superposición, hueco, código duplicado, formato y astilla son detectados."""
        # Grilla de 3 × 3 cuadrados de 100 m sin la celda central (hueco de 1 ha)
        feats, n = [], 0
        for fila in range(3):
            for col in range(3):
                if (fila, col) == (1, 1):
                    continue
                n += 1
                feats.append(cuadrado(500000 + 100 * col, 8000000 + 100 * fila, codigo=f"{n:06d}"))
        feats[-1]["properties"]["codigo"] = "000001"   # código duplicado
        feats[-2]["properties"]["codigo"] = "ABC"      # formato incorrecto
        feats.append(cuadrado(500050, 8000000, codigo="000010"))           # se superpone con 2 áreas
        feats.append(cuadrado(501000, 8000000, lado=10, codigo="000011"))  # astilla de 100 m²
        ruta = geojson(self.tmp, "eas.geojson", feats)
        capa = CapaGeografica.objects.create(proyecto=self.p, nombre="Sintética", regex_codigo="^[0-9]{6}$")
        servicios.importar_capa(capa, ruta, "codigo")
        ej = servicios.ejecutar_validacion(capa, ["RV-01", "RV-02", "RV-03", "RV-04", "RV-08"], self.tec)
        por_regla = {t.regla_id: t.errores for t in ej.tiempos.all()}
        self.assertEqual(por_regla["RV-01"], 0)
        self.assertEqual(por_regla["RV-02"], 2)
        self.assertEqual(por_regla["RV-03"], 1)
        self.assertEqual(por_regla["RV-04"], 3)   # dos con «000001» y uno con «ABC»
        self.assertEqual(por_regla["RV-08"], 1)

    def test_cp10_geocodificacion(self):
        """CP-10 (sintético): cada vivienda se asigna al área que la contiene."""
        areas = geojson(self.tmp, "a.geojson", [cuadrado(500000, 8000000, codigo="000001", viv=2),
                                                cuadrado(500100, 8000000, codigo="000002", viv=1)])
        pts = geojson(self.tmp, "v.geojson", [
            {"type": "Feature", "properties": {"id": str(i)}, "geometry": {"type": "Point", "coordinates": xy}}
            for i, xy in enumerate([[500010, 8000010], [500050, 8000050], [500150, 8000050], [600000, 8000000]])])
        ca = CapaGeografica.objects.create(proyecto=self.p, nombre="A")
        servicios.importar_capa(ca, areas, "codigo", "viv")
        cv = CapaGeografica.objects.create(proyecto=self.p, nombre="V", tipo=CapaGeografica.Tipo.VIVIENDAS)
        servicios.importar_capa(cv, pts, "id")
        r = servicios.geocodificar(cv, ca)
        self.assertEqual((r["total"], r["asignadas"], r["sin_area"], r["areas_coinciden"]), (4, 3, 1, 2))
        ej = servicios.ejecutar_validacion(cv, ["RV-07"], self.tec)
        self.assertEqual(ej.total_errores, 1)
