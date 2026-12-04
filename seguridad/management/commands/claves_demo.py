"""Asigna la contraseña de la variable CLAVE_DEMO a los usuarios de demostración.

En la versión publicada en internet se ejecuta al iniciar el contenedor, de modo que la
contraseña de evaluación se define en el hosting (Render) y no queda escrita en GitHub.

    CLAVE_DEMO=MiClave python manage.py claves_demo
"""
import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from seguridad.models import BloqueoAcceso

USUARIOS = ["admin", "kchoquehuanca", "tecnico", "vbos", "ins"]


class Command(BaseCommand):
    help = "Asigna la contraseña CLAVE_DEMO a los usuarios de demostración y desbloquea sus cuentas."

    def handle(self, *args, **o):
        clave = os.environ.get("CLAVE_DEMO", "")
        if len(clave) < 8:
            raise CommandError("Defina CLAVE_DEMO con al menos 8 caracteres.")
        n = 0
        for u in User.objects.filter(username__in=USUARIOS):
            if not u.check_password(clave):
                u.set_password(clave)
                u.save(update_fields=["password"])
                n += 1
        BloqueoAcceso.objects.filter(username__in=USUARIOS).delete()
        self.stdout.write(self.style.SUCCESS(f"Contraseña de evaluación aplicada a {n} usuario(s)."))
