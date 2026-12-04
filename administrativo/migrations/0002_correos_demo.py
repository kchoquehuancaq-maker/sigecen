"""Actualiza los correos de los datos de demostración ya cargados (antes terminaban en .example)."""
from django.conf import settings
from django.db import migrations

CORREOS = {
    "admin@geocenso.example": "admin@geocenso.com.bo",
    "katia@geocenso.example": "katia.choquehuanca@geocenso.com.bo",
    "tecnico@geocenso.example": "tecnico.sig@geocenso.com.bo",
    "cliente@vbos.example": "usuario@vbos-censo.com",
    "cliente@ins.example": "usuario@ins-censo.com",
    "cartografia@vbos.example": "cartografia@vbos-censo.com",
    "muestreo@ins.example": "muestreo@ins-censo.com",
    "mapping@bss.example": "mapping@bss-censo.com",
}


def actualizar(apps, schema_editor):
    User = apps.get_model("auth", "User")
    Cliente = apps.get_model("administrativo", "Cliente")
    for viejo, nuevo in CORREOS.items():
        User.objects.filter(email=viejo).update(email=nuevo)
        Cliente.objects.filter(correo=viejo).update(correo=nuevo)


class Migration(migrations.Migration):
    dependencies = [
        ("administrativo", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [migrations.RunPython(actualizar, migrations.RunPython.noop)]
