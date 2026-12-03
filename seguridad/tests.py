"""Pruebas automatizadas de seguridad (CP-01, CP-02, CP-03)."""
from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase

from administrativo.models import Cliente, Proyecto
from seguridad.models import Bitacora, Perfil, Rol

CLAVE = "ClaveSegura2026!"


def crear_usuario(username, rol, cliente=None):
    u = User.objects.create_user(username, password=CLAVE, first_name=username.capitalize())
    Perfil.objects.create(usuario=u, rol=rol, cliente=cliente)
    return u


class SeguridadTests(TestCase):
    def setUp(self):
        self.c1 = Cliente.objects.create(razon_social="INE Uno", tipo="INE", pais="Bolivia")
        self.c2 = Cliente.objects.create(razon_social="INE Dos", tipo="INE", pais="Perú")
        self.gerente = crear_usuario("gerente", Rol.GERENTE)
        self.cliente1 = crear_usuario("cliente1", Rol.CLIENTE, self.c1)
        self.p2 = Proyecto.objects.create(cliente=self.c2, nombre="Proyecto ajeno", pais="Perú", responsable=self.gerente,
                                          fecha_inicio=date(2026, 1, 1), fecha_fin=date(2026, 6, 1))

    def test_cp01_inicio_sesion_valido(self):
        """CP-01: con credenciales válidas se accede al menú del rol y se registra en la bitácora."""
        r = self.client.post("/ingresar/", {"username": "gerente", "password": CLAVE}, follow=True)
        self.assertContains(r, "Panel de control")
        self.assertTrue(Bitacora.objects.filter(accion="Inicio de sesión", usuario=self.gerente).exists())

    def test_cp02_bloqueo_tras_cinco_intentos(self):
        """CP-02: tras 5 intentos fallidos la cuenta queda bloqueada aunque luego se use la clave correcta."""
        for _ in range(5):
            self.client.post("/ingresar/", {"username": "gerente", "password": "incorrecta"})
        r = self.client.post("/ingresar/", {"username": "gerente", "password": CLAVE})
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "bloqueada", status_code=403)

    def test_cp03_cliente_no_ve_proyecto_ajeno(self):
        """CP-03: un cliente no puede abrir por URL el proyecto de otra institución."""
        self.client.login(username="cliente1", password=CLAVE)
        self.assertEqual(self.client.get(f"/portal/proyectos/{self.p2.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/administracion/proyectos/{self.p2.pk}/").status_code, 403)
