from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Cliente(models.Model):
    class Tipo(models.TextChoices):
        INE = "INE", "Instituto nacional de estadística"
        COOP = "COOP", "Organismo de cooperación internacional"
        ONG = "ONG", "ONG"
        GOB = "GOB", "Gobierno local o regional"
        EMP = "EMP", "Empresa privada"

    razon_social = models.CharField("razón social", max_length=200, unique=True)
    tipo = models.CharField(max_length=5, choices=Tipo.choices)
    pais = models.CharField("país", max_length=80)
    contacto = models.CharField("persona de contacto", max_length=120, blank=True)
    correo = models.EmailField(blank=True)
    telefono = models.CharField("teléfono", max_length=40, blank=True)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["razon_social"]

    def __str__(self):
        return self.razon_social


class Proyecto(models.Model):
    class Estado(models.TextChoices):
        PROPUESTA = "PROPUESTA", "En propuesta"
        EJECUCION = "EJECUCION", "En ejecución"
        REVISION = "REVISION", "En revisión"
        CERRADO = "CERRADO", "Cerrado"

    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="proyectos")
    nombre = models.CharField(max_length=200)
    pais = models.CharField("país", max_length=80)
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="proyectos_a_cargo")
    fecha_inicio = models.DateField("fecha de inicio")
    fecha_fin = models.DateField("fecha de fin prevista")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PROPUESTA)
    descripcion = models.TextField("descripción", blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_inicio"]

    def __str__(self):
        return self.nombre

    @property
    def avance(self):
        """Porcentaje de avance: capas validadas/aprobadas, entregables publicados e hitos cobrados."""
        if self.estado == self.Estado.CERRADO:
            return 100
        capas = list(self.capas.all())
        partes = []
        if capas:
            puntos = {"CARGADA": 0.3, "VALIDADA": 0.8, "APROBADA": 1.0}
            partes.append(sum(puntos.get(c.estado, 0) for c in capas) / len(capas))
        hitos = list(self.hitos.all())
        if hitos:
            partes.append(sum(1 for h in hitos if h.pagado) / len(hitos))
        if self.entregables.exists():
            partes.append(1.0 if self.entregables.filter(publicado=True).exists() else 0.5)
        if not partes:
            return 5 if self.estado == self.Estado.PROPUESTA else 10
        return round(100 * sum(partes) / len(partes))

    @property
    def monto_total(self):
        cot = self.cotizaciones.filter(estado=Cotizacion.Estado.APROBADA).first() or self.cotizaciones.first()
        return cot.total if cot else Decimal("0")


class Cotizacion(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador"
        ENVIADA = "ENVIADA", "Enviada"
        APROBADA = "APROBADA", "Aprobada"
        RECHAZADA = "RECHAZADA", "Rechazada"

    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="cotizaciones")
    fecha = models.DateField(default=timezone.localdate)
    moneda = models.CharField(max_length=3, default="USD")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    validez_dias = models.PositiveIntegerField("validez (días)", default=30)
    observaciones = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "cotización"
        verbose_name_plural = "cotizaciones"

    def __str__(self):
        return f"COT-{self.id:04d} · {self.proyecto}"

    @property
    def total(self):
        return sum((l.subtotal for l in self.lineas.all()), Decimal("0"))


class LineaCotizacion(models.Model):
    class Servicio(models.TextChoices):
        EA = "EA", "Actualización de marcos censales y EA"
        GEO = "GEO", "Geocodificación de viviendas"
        MAPAS = "MAPAS", "Mapas temáticos y productos cartográficos"
        AUTO = "AUTO", "Automatización de validación y limpieza"
        CAP = "CAP", "Capacitación en SIG"

    cotizacion = models.ForeignKey(Cotizacion, on_delete=models.CASCADE, related_name="lineas")
    linea_servicio = models.CharField("línea de servicio", max_length=6, choices=Servicio.choices)
    descripcion = models.CharField("descripción", max_length=200)
    unidad = models.CharField(max_length=30, default="EA")
    cantidad = models.DecimalField(max_digits=12, decimal_places=2)
    precio_unitario = models.DecimalField("precio unitario", max_digits=12, decimal_places=2)

    @property
    def subtotal(self):
        return (self.cantidad or 0) * (self.precio_unitario or 0)


class HitoPago(models.Model):
    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="hitos")
    descripcion = models.CharField("descripción", max_length=200)
    porcentaje = models.DecimalField(max_digits=5, decimal_places=2)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    fecha_prevista = models.DateField("fecha prevista")
    pagado = models.BooleanField(default=False)
    fecha_pago = models.DateField("fecha de pago", null=True, blank=True)

    class Meta:
        ordering = ["fecha_prevista"]
        verbose_name = "hito de pago"
        verbose_name_plural = "hitos de pago"

    def __str__(self):
        return self.descripcion

    @property
    def vencido(self):
        return not self.pagado and self.fecha_prevista < timezone.localdate()


def ruta_entregable(instancia, nombre):
    return f"entregables/proyecto_{instancia.proyecto_id}/{nombre}"


class Entregable(models.Model):
    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="entregables")
    nombre = models.CharField(max_length=200)
    version = models.PositiveIntegerField("versión", default=1)
    archivo = models.FileField(upload_to=ruta_entregable)
    publicado = models.BooleanField("publicado al cliente", default=False)
    fecha_publicacion = models.DateTimeField(null=True, blank=True)
    descargas = models.PositiveIntegerField(default=0)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]

    def __str__(self):
        return f"{self.nombre} v{self.version}"
