import hmac
import os
from typing import Optional

PAGINAS_COMUNES = frozenset({"entrada", "finalizados", "reportes", "ventas"})
TODAS_LAS_PAGINAS = PAGINAS_COMUNES | {"procesando", "equipos", "almacen"}
SIN_PROCESANDO = TODAS_LAS_PAGINAS - {"procesando"}
PERFILES = (
    # Usuario principal: cualquiera de estas contraseñas da acceso a todo.
    ("ALBARANES_PASSWORD", TODAS_LAS_PAGINAS),
    ("ALMACEN_VIRTUAL_PASSWORD", TODAS_LAS_PAGINAS),
    ("EQUIPOS_PASSWORD", TODAS_LAS_PAGINAS),
    ("EQUIPOS_PASSWORD_ADICIONAL", PAGINAS_COMUNES | {"equipos"}),
    ("ALMACEN_VIRTUAL_PASSWORD_ADICIONAL", PAGINAS_COMUNES | {"almacen"}),
    ("ALMACEN_VIRTUAL_PASSWORD_TERCERA", PAGINAS_COMUNES | {"almacen"}),
    # Resto de usuarios: todo salvo procesando.
    ("CEO_PASSWORD", SIN_PROCESANDO),
    ("USUARIO_VENTAS_ONLINE", SIN_PROCESANDO),
)


def get_password(name: str) -> Optional[str]:
    return os.environ.get(name) or None


def hay_credenciales_configuradas() -> bool:
    return any(get_password(nombre) for nombre, _ in PERFILES)


def permisos_para_clave(clave: str) -> frozenset:
    permisos = set()
    for nombre, paginas in PERFILES:
        configurada = get_password(nombre)
        if configurada and hmac.compare_digest(
            clave.encode("utf-8"), configurada.encode("utf-8")
        ):
            permisos |= paginas
    return frozenset(permisos)
