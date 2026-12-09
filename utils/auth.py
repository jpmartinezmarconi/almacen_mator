import hmac
import os
from typing import Optional

ADMIN_ONLY_PAGES = {"procesando"}
ADMIN_PASSWORD_VARS = ("ALBARANES_PASSWORD", "ALMACEN_VIRTUAL_PASSWORD", "EQUIPOS_PASSWORD")
USER_PASSWORD_VARS = {"CEO_PASSWORD": "ceo", "USUARIO_VENTAS_ONLINE": "ventas online"}


def get_password(name: str) -> Optional[str]:
    return os.environ.get(name) or None


def get_accounts() -> list:
    """Cuentas definidas por variables de entorno.

    Las contraseñas de ADMIN_PASSWORD_VARS pertenecen al usuario principal, que
    accede a todo; el resto accede a todo salvo las páginas exclusivas del principal.
    """
    accounts = []
    for var in ADMIN_PASSWORD_VARS:
        if password := get_password(var):
            accounts.append({"username": "principal", "password": password, "admin": True})
    for var, username in USER_PASSWORD_VARS.items():
        if password := get_password(var):
            accounts.append({"username": username, "password": password, "admin": False})
    return accounts


def authenticate(password: str) -> Optional[dict]:
    for account in get_accounts():
        if hmac.compare_digest(account["password"].encode(), password.encode()):
            return {"username": account["username"], "admin": account["admin"]}
    return None


def can_access(user: Optional[dict], page: str) -> bool:
    return bool(user) and (user["admin"] or page not in ADMIN_ONLY_PAGES)


def require_login(page: str) -> dict:
    """Pide login una vez por sesión de navegador y comprueba el permiso de la página."""
    import streamlit as st

    user = st.session_state.get("usuario")
    if user is None:
        st.title("Iniciar sesión")
        if not get_accounts():
            st.error("Las contraseñas de acceso no están configuradas.")
            st.stop()
        with st.form("login"):
            password = st.text_input("Contraseña", type="password")
            submitted = st.form_submit_button("Entrar")
        if submitted:
            user = authenticate(password)
            if user is None:
                st.error("Contraseña incorrecta.")
            else:
                st.session_state["usuario"] = user
                st.rerun()
        st.stop()

    st.sidebar.write(f"Sesión: {user['username']}")
    if st.sidebar.button("Cerrar sesión"):
        del st.session_state["usuario"]
        st.rerun()
    if not can_access(user, page):
        st.error("No tienes permiso para acceder a esta página.")
        st.stop()
    return user