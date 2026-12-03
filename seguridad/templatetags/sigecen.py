from django import template

register = template.Library()

COLORES = {
    "PROPUESTA": "secondary", "EJECUCION": "primary", "REVISION": "warning", "CERRADO": "success",
    "CARGADA": "secondary", "VALIDADA": "primary", "APROBADA": "success",
    "PENDIENTE": "danger", "CORREGIDO": "success", "EXCEPCION": "warning",
    "FINALIZADA": "success", "FALLIDA": "danger", "PROCESO": "info",
    "BORRADOR": "secondary", "ENVIADA": "info", "APROBADA_COT": "success", "RECHAZADA": "danger",
}


@register.filter
def color(estado):
    return COLORES.get(estado, "secondary")


@register.filter
def miles(valor):
    try:
        return f"{int(valor):,}".replace(",", " ")
    except (TypeError, ValueError):
        return valor


@register.filter
def dinero(valor):
    try:
        return f"{float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return valor
