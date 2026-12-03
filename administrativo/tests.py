"""Pruebas automatizadas del módulo administrativo (CP-04, CP-05, CP-12)."""
from datetime import date

from django.core.files.base import ContentFile
from django.test import TestCase

from seguridad.models import Bitacora, Rol
from seguridad.tests import CLAVE, crear_usuario

from .models import Cliente, Cotizacion, Entregable, Proyecto


class AdministrativoTests(TestCase):
    def setUp(self):
        self.cli = Cliente.objects.create(razon_social="INE Uno", tipo="INE", pais="Bolivia")
        self.gerente = crear_usuario("gerente", Rol.GERENTE)
        self.client.login(username="gerente", password=CLAVE)
        self.p = Proyecto.objects.create(cliente=self.cli, nombre="Proyecto", pais="Bolivia", responsable=self.gerente,
                                         fecha_inicio=date(2026, 1, 1), fecha_fin=date(2026, 6, 1))

    def test_cp04_proyecto_sin_cliente(self):
        """CP-04: no se puede crear un proyecto sin cliente."""
        r = self.client.post("/administracion/proyectos/nuevo/", {
            "nombre": "Sin cliente", "pais": "Bolivia", "responsable": self.gerente.pk,
            "fecha_inicio": "2026-01-01", "fecha_fin": "2026-02-01", "estado": "PROPUESTA"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Este campo es obligatorio")
        self.assertFalse(Proyecto.objects.filter(nombre="Sin cliente").exists())

    def test_cp05_cotizacion_total_y_pdf(self):
        """CP-05: cotización con 3 líneas de servicio: total correcto y PDF generado."""
        datos = {"fecha": "2026-01-10", "moneda": "USD", "estado": "BORRADOR", "validez_dias": 30, "observaciones": "",
                 "lineas-TOTAL_FORMS": 3, "lineas-INITIAL_FORMS": 0, "lineas-MIN_NUM_FORMS": 1, "lineas-MAX_NUM_FORMS": 1000}
        for i, (serv, cant, precio) in enumerate([("EA", 100, 45), ("AUTO", 2, 600), ("CAP", 2, 350)]):
            datos.update({f"lineas-{i}-linea_servicio": serv, f"lineas-{i}-descripcion": f"Servicio {i}",
                          f"lineas-{i}-unidad": "u", f"lineas-{i}-cantidad": cant, f"lineas-{i}-precio_unitario": precio})
        self.client.post(f"/administracion/proyectos/{self.p.pk}/cotizaciones/nueva/", datos)
        cot = Cotizacion.objects.get(proyecto=self.p)
        self.assertEqual(cot.total, 100 * 45 + 2 * 600 + 2 * 350)
        r = self.client.get(f"/administracion/cotizaciones/{cot.pk}/pdf/")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))

    def test_cp12_descarga_de_entregable_por_el_cliente(self):
        """CP-12: el cliente descarga un entregable publicado y la descarga queda en la bitácora."""
        e = Entregable(proyecto=self.p, nombre="Capa validada", version=1, publicado=True)
        e.archivo.save("capa.gpkg", ContentFile(b"datos de prueba"), save=True)
        crear_usuario("cliente1", Rol.CLIENTE, self.cli)
        self.client.logout()
        self.client.login(username="cliente1", password=CLAVE)
        r = self.client.get(f"/administracion/entregables/{e.pk}/descargar/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"datos de prueba")
        e.refresh_from_db()
        self.assertEqual(e.descargas, 1)
        self.assertTrue(Bitacora.objects.filter(accion="Descarga de entregable").exists())
        e.archivo.delete(save=False)
