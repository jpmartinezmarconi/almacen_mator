import base64
import hashlib
import hmac
import json
import os
import time
from typing import Iterable, Optional

DURACION_SESION_SEGUNDOS = 30 * 24 * 3600

PAGINAS_COMUNES = frozenset({"entrada", "finalizados", "reportes", "ventas"})
PERFILES = (
    ("ALBARANES_PASSWORD", PAGINAS_COMUNES | {"procesando"}),
    ("EQUIPOS_PASSWORD", PAGINAS_COMUNES | {"equipos"}),
    ("EQUIPOS_PASSWORD_ADICIONAL", PAGINAS_COMUNES | {"equipos"}),
    ("ALMACEN_VIRTUAL_PASSWORD", PAGINAS_COMUNES | {"almacen"}),
    ("ALMACEN_VIRTUAL_PASSWORD_ADICIONAL", PAGINAS_COMUNES | {"almacen"}),
    ("ALMACEN_VIRTUAL_PASSWORD_TERCERA", PAGINAS_COMUNES | {"almacen"}),
    ("CEO_PASSWORD", PAGINAS_COMUNES | {"almacen"}),
    ("USUARIO_VENTAS_ONLINE", PAGINAS_COMUNES | {"equipos", "almacen"}),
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


def _secreto() -> bytes:
    explicito = get_password("SESION_SECRET")
    if explicito:
        return explicito.encode("utf-8")
    claves = sorted(get_password(nombre) or "" for nombre, _ in PERFILES)
    return hashlib.sha256("\n".join(claves).encode("utf-8")).digest()


def _firmar(contenido: bytes) -> str:
    return hmac.new(_secreto(), contenido, hashlib.sha256).hexdigest()


def crear_token(permisos: Iterable[str], ahora: Optional[float] = None) -> str:
    ahora = time.time() if ahora is None else ahora
    contenido = json.dumps(
        {"p": sorted(permisos), "e": int(ahora + DURACION_SESION_SEGUNDOS)}
    ).encode("utf-8")
    cuerpo = base64.urlsafe_b64encode(contenido).decode("ascii")
    return f"{cuerpo}.{_firmar(cuerpo.encode('ascii'))}"


def validar_token(token: Optional[str], ahora: Optional[float] = None) -> Optional[frozenset]:
    if not token or "." not in token:
        return None
    cuerpo, firma = token.rsplit(".", 1)
    if not hmac.compare_digest(firma, _firmar(cuerpo.encode("ascii", "ignore"))):
        return None
    try:
        datos = json.loads(base64.urlsafe_b64decode(cuerpo.encode("ascii")))
        permisos = frozenset(datos["p"])
        expira = datos["e"]
    except (ValueError, KeyError, TypeError):
        return None
    ahora = time.time() if ahora is None else ahora
    if ahora >= expira or not permisos:
        return None
    return permisos
