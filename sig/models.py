from django.conf import settings
from django.contrib.gis.db import models
from django.utils import timezone


class CapaGeografica(models.Model):
    class Tipo(models.TextChoices):
        AREAS = "AREAS", "Áreas de empadronamiento (polígonos)"
        VIVIENDAS = "VIVIENDAS", "Viviendas (puntos)"

    class Estado(models.TextChoices):
        CARGADA = "CARGADA", "Cargada"
        VALIDADA = "VALIDADA", "Validada"
        APROBADA = "APROBADA", "Aprobada"

    proyecto = models.ForeignKey("administrativo.Proyecto", on_delete=models.CASCADE, related_name="capas")
    nombre = models.CharField(max_length=200)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.AREAS)
    srid_origen = models.IntegerField("SRID de origen", null=True, blank=True)
    archivo_origen = models.CharField(max_length=255, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.CARGADA)
    regex_codigo = models.CharField("formato del código (expresión regular)", max_length=120, default="^.+$")
    viviendas_min = models.PositiveIntegerField("viviendas mínimas por área", null=True, blank=True)
    viviendas_max = models.PositiveIntegerField("viviendas máximas por área", null=True, blank=True)
    cargada_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    fecha_carga = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sig_capa_geografica"
        ordering = ["-fecha_carga"]
        verbose_name = "capa geográfica"
        verbose_name_plural = "capas geográficas"

    def __str__(self):
        return f"{self.nombre} ({self.proyecto})"

    @property
    def cantidad(self):
        return self.viviendas.count() if self.tipo == self.Tipo.VIVIENDAS else self.areas.count()


class AreaEmpadronamiento(models.Model):
    capa = models.ForeignKey(CapaGeografica, on_delete=models.CASCADE, related_name="areas")
    codigo_ea = models.CharField("código", max_length=60, null=True, blank=True, db_index=True)
    cod_admin = models.CharField("código administrativo", max_length=120, blank=True, default="")
    n_viviendas = models.IntegerField("viviendas", null=True, blank=True)
    n_unidades_admin = models.IntegerField(default=1)
    geom = models.MultiPolygonField(srid=4326)

    class Meta:
        db_table = "sig_area_empadronamiento"
        verbose_name = "área de empadronamiento"
        verbose_name_plural = "áreas de empadronamiento"

    def __str__(self):
        return self.codigo_ea or f"EA {self.id}"


class Vivienda(models.Model):
    capa = models.ForeignKey(CapaGeografica, on_delete=models.CASCADE, related_name="viviendas")
    codigo_origen = models.CharField(max_length=80, blank=True, default="")
    area = models.ForeignKey(AreaEmpadronamiento, null=True, blank=True, on_delete=models.SET_NULL, db_constraint=False)
    geom = models.PointField(srid=4326)

    class Meta:
        db_table = "sig_vivienda"


class ReglaValidacion(models.Model):
    codigo = models.CharField(max_length=6, primary_key=True)
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField(blank=True)
    parametros = models.JSONField(default=dict, blank=True)
    activa = models.BooleanField(default=True)
    aplica_a = models.CharField(max_length=10, choices=CapaGeografica.Tipo.choices, default=CapaGeografica.Tipo.AREAS)

    class Meta:
        db_table = "sig_regla_validacion"
        ordering = ["codigo"]
        verbose_name = "regla de validación"
        verbose_name_plural = "reglas de validación"

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"


class EjecucionValidacion(models.Model):
    class Estado(models.TextChoices):
        PROCESO = "PROCESO", "En proceso"
        FINALIZADA = "FINALIZADA", "Finalizada"
        FALLIDA = "FALLIDA", "Fallida"

    capa = models.ForeignKey(CapaGeografica, on_delete=models.CASCADE, related_name="ejecuciones")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    reglas = models.CharField(max_length=200)
    inicio = models.DateTimeField(default=timezone.now)
    fin = models.DateTimeField(null=True, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PROCESO)
    total_errores = models.IntegerField(default=0)
    detalle = models.TextField(blank=True)

    class Meta:
        db_table = "sig_ejecucion_validacion"
        ordering = ["-inicio"]
        verbose_name = "ejecución de validación"
        verbose_name_plural = "ejecuciones de validación"

    def __str__(self):
        return f"Validación #{self.id} · {self.capa.nombre}"

    @property
    def segundos(self):
        return round((self.fin - self.inicio).total_seconds(), 2) if self.fin else None

    @property
    def pendientes(self):
        return self.errores.filter(estado=ErrorValidacion.Estado.PENDIENTE).count()


class ErrorValidacion(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        CORREGIDO = "CORREGIDO", "Corregido"
        EXCEPCION = "EXCEPCION", "Excepción justificada"

    ejecucion = models.ForeignKey(EjecucionValidacion, on_delete=models.CASCADE, related_name="errores")
    regla = models.ForeignKey(ReglaValidacion, on_delete=models.PROTECT)
    area = models.ForeignKey(AreaEmpadronamiento, null=True, blank=True, on_delete=models.SET_NULL,
                             db_constraint=False, related_name="+")
    area_2_id = models.BigIntegerField(null=True, blank=True)
    descripcion = models.TextField()
    medida = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    geom = models.GeometryField(srid=4326, null=True, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    observacion = models.TextField(blank=True)
    revisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        db_table = "sig_error_validacion"
        ordering = ["regla_id", "id"]
        verbose_name = "error de validación"
        verbose_name_plural = "errores de validación"


class TiempoRegla(models.Model):
    ejecucion = models.ForeignKey(EjecucionValidacion, on_delete=models.CASCADE, related_name="tiempos")
    regla = models.ForeignKey(ReglaValidacion, on_delete=models.PROTECT)
    segundos = models.DecimalField(max_digits=10, decimal_places=3)
    errores = models.IntegerField()

    class Meta:
        db_table = "sig_tiempo_regla"
        ordering = ["regla_id"]
