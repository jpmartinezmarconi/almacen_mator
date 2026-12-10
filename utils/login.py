import streamlit as st

from utils.auth import hay_credenciales_configuradas, permisos_para_clave
from utils.branding import mostrar_logo


def obtener_permisos():
    # El acceso vive solo en la sesión del navegador: al cerrar la web hay que volver a entrar.
    permisos = st.session_state.get("permisos")
    return frozenset(permisos) if permisos else None


def cerrar_sesion():
    st.session_state.pop("permisos", None)


def mostrar_login():
    mostrar_logo()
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
    try:
        permisos = permisos_para_clave(clave)
    except ValueError as error:
        st.error(str(error))
        return
    if not permisos:
        st.error("Contraseña incorrecta.")
        return
    st.session_state["permisos"] = sorted(permisos)
    st.rerun()