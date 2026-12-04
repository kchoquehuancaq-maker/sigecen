"""Carga los datos de demostración de SIGECEN con capas reales de Vanuatu y Rumania.

Uso:
    python manage.py cargar_demo                       # usuarios, clientes, proyectos y capas
    python manage.py cargar_demo --viviendas RUTA.gpkg # además, viviendas de Bucarest (puntos)
    python manage.py cargar_demo --sin-validar         # no ejecuta las validaciones iniciales
    python manage.py cargar_demo --muestra-viviendas   # muestra de 16 471 viviendas de Bucarest (versión en internet)
    python manage.py cargar_demo --si-vacia            # solo carga si la base todavía no tiene usuarios
"""
import uuid
from datetime import date
from decimal import Decimal
from io import BytesIO
import os
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from psycopg2 import sql
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from administrativo.models import Cliente, Cotizacion, Entregable, HitoPago, LineaCotizacion, Proyecto
from seguridad.models import Perfil, Rol
from sig import servicios
from sig.models import CapaGeografica

DATOS = Path(settings.BASE_DIR) / "datos_demo"
CLAVE = os.environ.get("CLAVE_DEMO") or "Sigecen2026!"   # en internet se define CLAVE_DEMO


def usuario(username, nombre, apellido, rol, correo, cliente=None, superuser=False):
    u, _ = User.objects.get_or_create(username=username)
    u.first_name, u.last_name, u.email = nombre, apellido, correo
    u.is_staff = u.is_superuser = superuser
    u.set_password(CLAVE)
    u.save()
    Perfil.objects.update_or_create(usuario=u, defaults={"rol": rol, "cliente": cliente})
    return u


def pdf_simple(titulo, lineas):
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setFont("Helvetica-Bold", 15); c.drawString(72, 720, titulo)
    c.setFont("Helvetica", 10)
    for i, l in enumerate(lineas):
        c.drawString(72, 690 - 16 * i, l)
    c.showPage(); c.save()
    return buf.getvalue()


class Command(BaseCommand):
    help = "Carga datos de demostración (Vanuatu y Rumania) en SIGECEN"

    def add_arguments(self, parser):
        parser.add_argument("--viviendas", help="GeoPackage de viviendas de Bucarest (bucarest_puntos.gpkg)")
        parser.add_argument("--sin-validar", action="store_true")
        parser.add_argument("--muestra-viviendas", action="store_true",
                            help="Carga datos_demo/bucarest_viviendas_muestra.gpkg (cabe en una base gratuita de 500 MB)")
        parser.add_argument("--si-vacia", action="store_true", help="No hace nada si ya existen usuarios")

    def handle(self, *args, **o):
        if o["si_vacia"] and User.objects.exists():
            self.stdout.write("La base ya tiene datos; no se carga la demostración.")
            return
        if o["muestra_viviendas"] and not o.get("viviendas"):
            o["viviendas"] = str(DATOS / "bucarest_viviendas_muestra.gpkg")
        self.stdout.write("Creando clientes y usuarios…")
        vbos, _ = Cliente.objects.update_or_create(razon_social="Vanuatu Bureau of Statistics (VBoS)", defaults=dict(
            tipo="INE", pais="Vanuatu", contacto="Unidad de Cartografía", correo="cartografia@vbos-censo.com"))
        ins, _ = Cliente.objects.update_or_create(razon_social="Institutul Național de Statistică (INS)", defaults=dict(
            tipo="INE", pais="Rumania", contacto="Departamento de Muestreo", correo="muestreo@ins-censo.com"))
        bss, _ = Cliente.objects.update_or_create(razon_social="Barbados Statistical Service", defaults=dict(
            tipo="INE", pais="Barbados", contacto="Census Mapping Unit", correo="mapping@bss-censo.com"))

        admin = usuario("admin", "Administrador", "SIGECEN", Rol.ADMIN, "admin@geocenso.com.bo", superuser=True)
        katia = usuario("kchoquehuanca", "Katia", "Choquehuanca Quispe", Rol.GERENTE, "katia.choquehuanca@geocenso.com.bo")
        tecnico = usuario("tecnico", "Técnico", "SIG", Rol.TECNICO, "tecnico.sig@geocenso.com.bo")
        usuario("vbos", "Usuario", "VBoS", Rol.CLIENTE, "usuario@vbos-censo.com", cliente=vbos)
        usuario("ins", "Usuario", "INS Rumania", Rol.CLIENTE, "usuario@ins-censo.com", cliente=ins)

        self.stdout.write("Creando proyectos, cotizaciones e hitos…")
        p_vut, _ = Proyecto.objects.update_or_create(nombre="Vanuatu – EA de la muestra para encuesta de hogares", defaults=dict(
            cliente=vbos, pais="Vanuatu", responsable=katia, fecha_inicio=date(2026, 6, 1), fecha_fin=date(2026, 8, 31),
            estado=Proyecto.Estado.REVISION,
            descripcion="Revisión, segmentación y control de calidad de las áreas de empadronamiento seleccionadas en la muestra."))
        p_rou, _ = Proyecto.objects.update_or_create(nombre="Rumania – conformación de PSU piloto (judets 387 y 403)", defaults=dict(
            cliente=ins, pais="Rumania", responsable=katia, fecha_inicio=date(2026, 9, 15), fecha_fin=date(2026, 12, 15),
            estado=Proyecto.Estado.EJECUCION,
            descripcion="Agrupación de SSU en unidades primarias de muestreo de 900 a 1 300 viviendas y control de calidad."))
        p_bar, _ = Proyecto.objects.update_or_create(nombre="Barbados – actualización cartográfica con imágenes satelitales", defaults=dict(
            cliente=bss, pais="Barbados", responsable=katia, fecha_inicio=date(2027, 1, 10), fecha_fin=date(2027, 4, 30),
            estado=Proyecto.Estado.PROPUESTA, descripcion="Propuesta de actualización del marco de viviendas."))

        def cotizar(p, estado, lineas):
            if p.cotizaciones.exists():
                return p.cotizaciones.first()
            c = Cotizacion.objects.create(proyecto=p, estado=estado, fecha=p.fecha_inicio)
            for serv, desc, uni, cant, precio in lineas:
                LineaCotizacion.objects.create(cotizacion=c, linea_servicio=serv, descripcion=desc, unidad=uni,
                                               cantidad=Decimal(cant), precio_unitario=Decimal(precio))
            return c

        c1 = cotizar(p_vut, "APROBADA", [("EA", "Revisión y segmentación de EA de la muestra", "EA", 161, 45),
                                         ("AUTO", "Validación automática y reporte de calidad", "capa", 2, 600),
                                         ("CAP", "Capacitación al equipo de cartografía", "jornada", 2, 350)])
        c2 = cotizar(p_rou, "APROBADA", [("EA", "Conformación de PSU a partir de SSU", "PSU", 850, 12),
                                         ("GEO", "Geocodificación de viviendas de Bucarest", "lote", 1, 1800),
                                         ("AUTO", "Control de calidad automatizado", "capa", 2, 750)])
        cotizar(p_bar, "ENVIADA", [("EA", "Actualización de manzanas y EA con imágenes satelitales", "EA", 580, 30),
                                   ("MAPAS", "Mapas para empadronadores", "mapa", 580, 6), ("CAP", "Capacitación", "jornada", 3, 350)])
        for p, c, fechas, pagos in ((p_vut, c1, (date(2026, 6, 5), date(2026, 9, 5)), (True, False)),
                                    (p_rou, c2, (date(2026, 9, 20), date(2026, 12, 20)), (True, False))):
            if not p.hitos.exists():
                HitoPago.objects.create(proyecto=p, descripcion="Anticipo a la firma del contrato", porcentaje=40,
                                        monto=(c.total * Decimal("0.40")).quantize(Decimal("0.01")),
                                        fecha_prevista=fechas[0], pagado=pagos[0], fecha_pago=fechas[0] if pagos[0] else None)
                HitoPago.objects.create(proyecto=p, descripcion="Saldo contra entrega y conformidad", porcentaje=60,
                                        monto=(c.total * Decimal("0.60")).quantize(Decimal("0.01")), fecha_prevista=fechas[1])
        if not p_vut.entregables.exists():
            e = Entregable(proyecto=p_vut, nombre="EA de la muestra – entrega V8", version=8, publicado=False)
            e.archivo.save("vanuatu_eas_v8.geojson", ContentFile((DATOS / "vanuatu_eas_v8.geojson").read_bytes()), save=True)

        self.stdout.write("Cargando capas geográficas…")
        capas = []
        if not p_vut.capas.exists():
            c = CapaGeografica.objects.create(proyecto=p_vut, nombre="EA originales de la muestra", regex_codigo="^[0-9]{6}$",
                                              archivo_origen="VANUATU orginal.geojson", cargada_por=tecnico)
            n = servicios.importar_capa(c, DATOS / "vanuatu_eas_original.geojson", "ea2016")
            self.stdout.write(f"  {c.nombre}: {n}"); capas.append(c)
            c = CapaGeografica.objects.create(proyecto=p_vut, nombre="Entrega V8 (EA segmentadas)", regex_codigo="^[0-9]{6}$",
                                              archivo_origen="VANUATU - Selected EAs in sample V8.geojson", cargada_por=tecnico)
            n = servicios.importar_capa(c, DATOS / "vanuatu_eas_v8.geojson", "ea2016")
            self.stdout.write(f"  {c.nombre}: {n}"); capas.append(c)
        if not p_rou.capas.exists():
            ssu = CapaGeografica.objects.create(proyecto=p_rou, nombre="SSU del piloto",
                                                regex_codigo="^1kmN[0-9]{4}E[0-9]{4}#ssu_[0-9]+$",
                                                archivo_origen="ssu_psu_pilot.gpkg", cargada_por=tecnico)
            n = servicios.importar_capa(ssu, DATOS / "rumania_ssu_psu_piloto.gpkg", "calc_ssu_key", "ssu_nr_locuinte", "cod_uat")
            self.stdout.write(f"  {ssu.nombre}: {n}"); capas.append(ssu)
            psu = CapaGeografica.objects.create(proyecto=p_rou, nombre="PSU conformadas", regex_codigo="^[0-9]{3}-[0-9]{4}$",
                                                viviendas_min=900, viviendas_max=1300, srid_origen=3844,
                                                archivo_origen="ssu_psu_pilot.gpkg (unión por psu_id)", cargada_por=tecnico)
            self._psu(psu); capas.append(psu)
            if o.get("viviendas"):
                viv = CapaGeografica.objects.create(proyecto=p_rou, nombre="Viviendas de Bucarest",
                                                    tipo=CapaGeografica.Tipo.VIVIENDAS, archivo_origen=Path(o["viviendas"]).name,
                                                    cargada_por=tecnico)
                n = servicios.importar_capa(viv, o["viviendas"], "id_locuinta")
                self.stdout.write(f"  {viv.nombre}: {n}")
                r = servicios.geocodificar(viv, ssu)
                self.stdout.write(f"  Geocodificación: {r}")
                capas.append(viv)

        if not o["sin_validar"]:
            self.stdout.write("Ejecutando validaciones iniciales…")
            for c in capas:
                codigos = ["RV-07"] if c.tipo == CapaGeografica.Tipo.VIVIENDAS else \
                    ["RV-01", "RV-02", "RV-03", "RV-04", "RV-08"] + (["RV-05", "RV-06"] if c.viviendas_max else [])
                ej = servicios.ejecutar_validacion(c, codigos, tecnico)
                self.stdout.write(f"  {c.nombre}: {ej.total_errores} errores en {ej.segundos} s ({ej.estado})")
        self.stdout.write(self.style.SUCCESS(
            f"Listo. Usuarios: admin, kchoquehuanca (gerente), tecnico, vbos y ins (clientes). Contraseña: {CLAVE}"))

    def _psu(self, capa):
        tabla = f"tmp_psu_{uuid.uuid4().hex[:8]}"
        servicios._ogr2ogr(DATOS / "rumania_ssu_psu_piloto.gpkg", tabla, reproyectar=False)
        try:
            with transaction.atomic(), connection.cursor() as c:
                c.execute(sql.SQL("""
                    INSERT INTO sig_area_empadronamiento (capa_id, codigo_ea, cod_admin, n_viviendas, n_unidades_admin, geom, geom_nativa)
                    SELECT %s, psu_id, cod, viv, n_adm, ST_Transform(g, 4326), g FROM (
                      SELECT psu_id, string_agg(DISTINCT cod_uat::text, ',') cod, max(psu_dwellings) viv, count(DISTINCT cod_uat) n_adm,
                             ST_Multi(ST_CollectionExtract(ST_Union(ST_MakeValid(geom)), 3)) g
                      FROM {} GROUP BY psu_id) t""").format(sql.Identifier(tabla)), [capa.id])
                self.stdout.write(f"  {capa.nombre}: {c.rowcount}")
        finally:
            with connection.cursor() as c:
                c.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(tabla)))
