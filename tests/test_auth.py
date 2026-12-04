import os
import unittest
from unittest.mock import patch

from utils.auth import (
    DURACION_SESION_SEGUNDOS,
    crear_token,
    get_password,
    hay_credenciales_configuradas,
    permisos_para_clave,
    validar_token,
)


class PasswordConfigurationTest(unittest.TestCase):
    def test_get_password_returns_configured_environment_value(self):
        with patch.dict(os.environ, {"ALMACEN_VIRTUAL_PASSWORD": "configured-value"}):
            self.assertEqual(get_password("ALMACEN_VIRTUAL_PASSWORD"), "configured-value")

    def test_get_password_returns_none_when_unconfigured(self):
        with patch.dict(os.environ):
            os.environ.pop("ALMACEN_VIRTUAL_PASSWORD", None)
            self.assertIsNone(get_password("ALMACEN_VIRTUAL_PASSWORD"))


class PermisosTest(unittest.TestCase):
    VARIABLES = {
        "ALBARANES_PASSWORD": "alb",
        "EQUIPOS_PASSWORD": "equ",
        "ALMACEN_VIRTUAL_PASSWORD": "alm",
        "CEO_PASSWORD": "ceo",
        "USUARIO_VENTAS_ONLINE": "ventas",
    }

    def setUp(self):
        patcher = patch.dict(os.environ, self.VARIABLES, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cada_clave_concede_sus_permisos(self):
        comunes = {"entrada", "finalizados", "reportes", "ventas"}
        self.assertEqual(permisos_para_clave("alb"), comunes | {"procesando"})
        self.assertEqual(permisos_para_clave("equ"), comunes | {"equipos"})
        self.assertEqual(permisos_para_clave("alm"), comunes | {"almacen"})
        self.assertEqual(permisos_para_clave("ceo"), comunes | {"almacen"})

    def test_usuario_ventas_online_accede_a_todo_menos_procesando(self):
        permisos = permisos_para_clave("ventas")
        self.assertNotIn("procesando", permisos)
        self.assertTrue({"entrada", "equipos", "almacen", "ventas"} <= permisos)

    def test_clave_incorrecta_o_vacia_no_concede_nada(self):
        self.assertEqual(permisos_para_clave("otra"), frozenset())
        self.assertEqual(permisos_para_clave(""), frozenset())

    def test_sin_credenciales_configuradas_nadie_entra(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(hay_credenciales_configuradas())
            self.assertEqual(permisos_para_clave(""), frozenset())


class TokenSesionTest(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {"CEO_PASSWORD": "ceo"}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_token_valido_conserva_permisos(self):
        token = crear_token({"entrada", "ventas"}, ahora=1000)
        self.assertEqual(validar_token(token, ahora=2000), {"entrada", "ventas"})

    def test_token_caduca(self):
        token = crear_token({"entrada"}, ahora=1000)
        self.assertIsNone(validar_token(token, ahora=1000 + DURACION_SESION_SEGUNDOS))

    def test_token_manipulado_o_con_otra_clave_se_rechaza(self):
        token = crear_token({"entrada"}, ahora=1000)
        cuerpo, firma = token.rsplit(".", 1)
        manipulado = crear_token({"procesando"}, ahora=1000).split(".")[0] + "." + firma
        self.assertIsNone(validar_token(manipulado, ahora=2000))
        self.assertIsNone(validar_token("basura", ahora=2000))
        with patch.dict(os.environ, {"CEO_PASSWORD": "nueva"}, clear=True):
            self.assertIsNone(validar_token(token, ahora=2000))


if __name__ == "__main__":
    unittest.main()
