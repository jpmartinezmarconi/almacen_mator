import os
import unittest
from unittest.mock import patch

from utils.auth import authenticate, can_access, get_password


class PasswordConfigurationTest(unittest.TestCase):
    def test_get_password_returns_configured_environment_value(self):
        with patch.dict(os.environ, {"ALBARANES_PASSWORD": "configured-value"}):
            self.assertEqual(get_password("ALBARANES_PASSWORD"), "configured-value")

    def test_get_password_returns_none_when_unconfigured(self):
        with patch.dict(os.environ):
            os.environ.pop("ALBARANES_PASSWORD", None)
            self.assertIsNone(get_password("ALBARANES_PASSWORD"))


ENV = {
    "ALBARANES_PASSWORD": "main-1",
    "ALMACEN_VIRTUAL_PASSWORD": "main-2",
    "EQUIPOS_PASSWORD": "main-3",
    "CEO_PASSWORD": "ceo-pw",
    "USUARIO_VENTAS_ONLINE": "ventas-pw",
}


class LoginPermissionsTest(unittest.TestCase):
    def test_main_user_accesses_everything_with_any_of_its_passwords(self):
        with patch.dict(os.environ, ENV):
            mains = [authenticate(pw) for pw in ("main-1", "main-2", "main-3")]
        for main in mains:
            self.assertTrue(can_access(main, "procesando"))
            self.assertTrue(can_access(main, "equipos"))

    def test_other_users_cannot_access_procesando(self):
        with patch.dict(os.environ, ENV):
            users = [authenticate("ceo-pw"), authenticate("ventas-pw")]
        for user in users:
            self.assertTrue(can_access(user, "equipos"))
            self.assertTrue(can_access(user, "reparaciones"))
            self.assertFalse(can_access(user, "procesando"))

    def test_wrong_or_unconfigured_password_is_rejected(self):
        with patch.dict(os.environ, ENV):
            self.assertIsNone(authenticate("nope"))
        with patch.dict(os.environ):
            for var in ENV:
                os.environ.pop(var, None)
            self.assertIsNone(authenticate(""))


if __name__ == "__main__":
    unittest.main()
