from django.conf import settings
from django.db import models
from django.utils import timezone


class Rol(models.TextChoices):
    ADMIN = "ADMIN", "Administrador"
    GERENTE = "GERENTE", "Gerente / Jefe de proyecto"
    TECNICO = "TECNICO", "Técnico SIG"
    CLIENTE = "CLIENTE", "Cliente"


class Perfil(models.Model):
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil")
    rol = models.CharField(max_length=10, choices=Rol.choices, default=Rol.TECNICO)
    cliente = models.ForeignKey("administrativo.Cliente", null=True, blank=True, on_delete=models.SET_NULL,
                                help_text="Solo para usuarios con rol Cliente")

    class Meta:
        verbose_name = "perfil"
        verbose_name_plural = "perfiles"

    def __str__(self):
        return f"{self.usuario.get_full_name() or self.usuario.username} ({self.get_rol_display()})"


class Bitacora(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    accion = models.CharField(max_length=60)
    detalle = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    fecha = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "registro de bitácora"
        verbose_name_plural = "bitácora"

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} {self.usuario} {self.accion}"


class BloqueoAcceso(models.Model):
    """Control de intentos fallidos de inicio de sesión (CU-01, flujo alterno 2a)."""
    username = models.CharField(max_length=150, unique=True)
    intentos = models.PositiveIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)

    def esta_bloqueado(self):
        return bool(self.bloqueado_hasta and self.bloqueado_hasta > timezone.now())
