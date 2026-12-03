from .models import Rol
from .utils import rol_de


def rol(request):
    r = rol_de(request.user)
    return {
        "rol_actual": r,
        "rol_nombre": Rol(r).label if r else "",
        "es_admin": r == Rol.ADMIN,
        "es_gerente": r in (Rol.ADMIN, Rol.GERENTE),
        "es_tecnico": r in (Rol.ADMIN, Rol.TECNICO, Rol.GERENTE),
        "es_cliente": r == Rol.CLIENTE,
    }
