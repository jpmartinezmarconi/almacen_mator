import streamlit as st
import streamlit.components.v1 as components

from utils.auth import (
    DURACION_SESION_SEGUNDOS,
    crear_token,
    hay_credenciales_configuradas,
    permisos_para_clave,
    validar_token,
)
from utils.branding import mostrar_logo

COOKIE_SESION = "almacen_mator_sesion"


def _escribir_cookie(valor, max_age):
    components.html(
        "<script>"
        f"const c='{COOKIE_SESION}={valor}; path=/; max-age={max_age}; SameSite=Lax'"
        "+(window.parent.location.protocol==='https:'?'; Secure':'');"
        "window.parent.document.cookie=c;"
        "</script>",
        height=0,
    )


def obtener_permisos():
    permisos = st.session_state.get("permisos")
    if permisos:
        return frozenset(permisos)
    if st.session_state.get("sesion_cerrada"):
        return None
    cookies = getattr(st.context, "cookies", {})
    permisos = validar_token(cookies.get(COOKIE_SESION))
    if permisos:
        st.session_state["permisos"] = sorted(permisos)
    return permisos


def aplicar_cookie_pendiente():
    token = st.session_state.pop("cookie_pendiente", None)
    if token:
        _escribir_cookie(token, DURACION_SESION_SEGUNDOS)


def cerrar_sesion():
    st.session_state.pop("permisos", None)
    st.session_state["sesion_cerrada"] = True
    st.session_state["borrar_cookie"] = True


def mostrar_login():
    mostrar_logo()
    if st.session_state.pop("borrar_cookie", False):
        _escribir_cookie("", 0)
    st.title("Almacén Mator")
    st.subheader("Iniciar sesión")
    if not hay_credenciales_configuradas():
        st.error("No hay credenciales configuradas en las variables de entorno de Render.")
        return
    with st.form("login"):
        clave = st.text_input("Contraseña", type="password")
        enviado = st.form_submit_button("Entrar")
    if not enviado:
        return
    permisos = permisos_para_clave(clave)
    if not permisos:
        st.error("Contraseña incorrecta.")
        return
    st.session_state["permisos"] = sorted(permisos)
    st.session_state["cookie_pendiente"] = crear_token(permisos)
    st.session_state.pop("sesion_cerrada", None)
    st.rerun()
