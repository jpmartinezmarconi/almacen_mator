import os
import unittest
from unittest.mock import MagicMock, patch

from utils.auth import (
    get_password,
    hay_credenciales_configuradas,
    permisos_para_clave,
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
        "ALMACEN_VIRTUAL_PASSWORD": "alm",
        "EQUIPOS_PASSWORD": "equ",
        "CEO_PASSWORD": "ceo",
        "USUARIO_VENTAS_ONLINE": "ventas",
        "SAT_PASSWORD": "sat",
    }
    TODAS = {"entrada", "finalizados", "reportes", "ventas", "procesando", "equipos", "almacen"}

    def setUp(self):
        patcher = patch.dict(os.environ, self.VARIABLES, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_las_tres_claves_del_usuario_principal_dan_acceso_a_todo(self):
        for clave in ("alb", "alm", "equ"):
            self.assertEqual(permisos_para_clave(clave), self.TODAS)

    def test_ceo_y_ventas_online_acceden_a_todo_menos_procesando(self):
        for clave in ("ceo", "ventas"):
            self.assertEqual(permisos_para_clave(clave), self.TODAS - {"procesando"})

    def test_sat_accede_solo_a_las_tres_secciones(self):
        self.assertEqual(permisos_para_clave("sat"), {"entrada", "finalizados", "reportes"})

    def test_sat_no_puede_compartir_clave_con_otro_perfil(self):
        for variable in (
            "ALBARANES_PASSWORD", "ALMACEN_VIRTUAL_PASSWORD", "EQUIPOS_PASSWORD",
            "EQUIPOS_PASSWORD_ADICIONAL", "ALMACEN_VIRTUAL_PASSWORD_ADICIONAL",
            "ALMACEN_VIRTUAL_PASSWORD_TERCERA", "CEO_PASSWORD", "USUARIO_VENTAS_ONLINE",
        ):
            with self.subTest(variable=variable), patch.dict(os.environ, {variable: "sat"}):
                with self.assertRaisesRegex(ValueError, "SAT_PASSWORD"):
                    permisos_para_clave("sat")
                self.assertEqual(permisos_para_clave("otra"), frozenset())

    def test_login_muestra_error_si_la_clave_de_sat_coincide(self):
        from utils.login import mostrar_login

        streamlit = MagicMock()
        streamlit.text_input.return_value = "sat"
        streamlit.form_submit_button.return_value = True
        streamlit.session_state = {}
        with patch.dict(os.environ, {"ALBARANES_PASSWORD": "sat"}), \
                patch("utils.login.st", streamlit), patch("utils.login.mostrar_logo"):
            mostrar_login()
        streamlit.error.assert_called_once_with(
            "SAT_PASSWORD debe ser diferente de las demás contraseñas de acceso."
        )
        self.assertNotIn("permisos", streamlit.session_state)

    def test_clave_incorrecta_o_vacia_no_concede_nada(self):
        self.assertEqual(permisos_para_clave("otra"), frozenset())
        self.assertEqual(permisos_para_clave(""), frozenset())

    def test_sin_credenciales_configuradas_nadie_entra(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(hay_credenciales_configuradas())
            self.assertEqual(permisos_para_clave(""), frozenset())


if __name__ == "__main__":
    unittest.main()