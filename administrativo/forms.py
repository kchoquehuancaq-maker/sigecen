from django import forms
from django.contrib.auth.models import User
from django.forms import inlineformset_factory

from seguridad.models import Rol

from .models import Cliente, Cotizacion, Entregable, HitoPago, LineaCotizacion, Proyecto


class FormBootstrap:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            w = campo.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs.setdefault("class", "form-check-input")
            elif isinstance(w, forms.Select):
                w.attrs.setdefault("class", "form-select")
            else:
                w.attrs.setdefault("class", "form-control")


class Fecha(forms.DateInput):
    input_type = "date"

    def __init__(self, **kw):
        super().__init__(format="%Y-%m-%d", **kw)


class ClienteForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["razon_social", "tipo", "pais", "contacto", "correo", "telefono", "activo"]


class ProyectoForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = Proyecto
        fields = ["nombre", "cliente", "pais", "responsable", "fecha_inicio", "fecha_fin", "estado", "descripcion"]
        widgets = {"fecha_inicio": Fecha(), "fecha_fin": Fecha(), "descripcion": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cliente"].queryset = Cliente.objects.filter(activo=True)
        self.fields["responsable"].queryset = User.objects.filter(
            is_active=True, perfil__rol__in=[Rol.GERENTE, Rol.ADMIN, Rol.TECNICO]).order_by("first_name")
        self.fields["responsable"].label_from_instance = lambda u: u.get_full_name() or u.username

    def clean(self):
        datos = super().clean()
        ini, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
        if ini and fin and fin < ini:
            self.add_error("fecha_fin", "La fecha de fin no puede ser anterior a la de inicio.")
        return datos


class CotizacionForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = Cotizacion
        fields = ["fecha", "moneda", "estado", "validez_dias", "observaciones"]
        widgets = {"fecha": Fecha(), "observaciones": forms.Textarea(attrs={"rows": 2})}


class LineaForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = LineaCotizacion
        fields = ["linea_servicio", "descripcion", "unidad", "cantidad", "precio_unitario"]


LineasFormSet = inlineformset_factory(Cotizacion, LineaCotizacion, form=LineaForm, extra=3, can_delete=True,
                                      min_num=1, validate_min=True)


class HitoForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = HitoPago
        fields = ["descripcion", "porcentaje", "monto", "fecha_prevista", "pagado", "fecha_pago"]
        widgets = {"fecha_prevista": Fecha(), "fecha_pago": Fecha()}


class EntregableForm(FormBootstrap, forms.ModelForm):
    class Meta:
        model = Entregable
        fields = ["nombre", "version", "archivo", "publicado"]
