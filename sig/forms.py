from django import forms

from administrativo.forms import FormBootstrap
from administrativo.models import Proyecto

from .models import CapaGeografica, ErrorValidacion, ReglaValidacion


class CargaCapaForm(FormBootstrap, forms.Form):
    proyecto = forms.ModelChoiceField(queryset=Proyecto.objects.exclude(estado=Proyecto.Estado.CERRADO))
    nombre = forms.CharField(max_length=200, label="Nombre de la capa")
    tipo = forms.ChoiceField(choices=CapaGeografica.Tipo.choices)
    archivo = forms.FileField(help_text="GeoPackage (.gpkg), GeoJSON (.geojson) o Shapefile comprimido (.zip con .shp, .shx, .dbf y .prj)")
    campo_codigo = forms.CharField(label="Campo del código", max_length=80,
                                   help_text="Nombre exacto del campo que contiene el código del área o de la vivienda")
    campo_viviendas = forms.CharField(label="Campo de n.º de viviendas (opcional)", max_length=80, required=False)
    campo_admin = forms.CharField(label="Campo del código administrativo (opcional)", max_length=80, required=False)
    regex_codigo = forms.CharField(label="Formato del código (expresión regular)", max_length=120, initial="^.+$",
                                   help_text="Ejemplo: ^[0-9]{6}$ para códigos de 6 dígitos")
    viviendas_min = forms.IntegerField(label="Viviendas mínimas por área", required=False, min_value=0)
    viviendas_max = forms.IntegerField(label="Viviendas máximas por área", required=False, min_value=0)


class ConfigCapaForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = CapaGeografica
        fields = ["nombre", "regex_codigo", "viviendas_min", "viviendas_max"]


class ValidacionForm(FormBootstrap, forms.Form):
    capa = forms.ModelChoiceField(queryset=CapaGeografica.objects.select_related("proyecto"))
    reglas = forms.ModelMultipleChoiceField(queryset=ReglaValidacion.objects.filter(activa=True),
                                            widget=forms.CheckboxSelectMultiple)

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["reglas"].widget.attrs = {}
        self.fields["capa"].label_from_instance = lambda c: f"{c.proyecto} · {c.nombre} ({c.get_tipo_display().split(' (')[0]})"


class RevisionErrorForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = ErrorValidacion
        fields = ["estado", "observacion"]
        widgets = {"observacion": forms.Textarea(attrs={"rows": 2})}


class GeocodificacionForm(FormBootstrap, forms.Form):
    capa_viviendas = forms.ModelChoiceField(queryset=CapaGeografica.objects.filter(tipo=CapaGeografica.Tipo.VIVIENDAS),
                                            label="Capa de viviendas (puntos)")
    capa_areas = forms.ModelChoiceField(queryset=CapaGeografica.objects.filter(tipo=CapaGeografica.Tipo.AREAS),
                                        label="Capa de áreas de destino")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for f in ("capa_viviendas", "capa_areas"):
            self.fields[f].label_from_instance = lambda c: f"{c.proyecto} · {c.nombre}"

    def clean(self):
        d = super().clean()
        v, a = d.get("capa_viviendas"), d.get("capa_areas")
        if v and a and v.proyecto_id != a.proyecto_id:
            raise forms.ValidationError("Ambas capas deben pertenecer al mismo proyecto.")
        return d
