import streamlit as st
from utils.branding import mostrar_fondo_inicio, mostrar_logo
from utils.albaranes import (
    finalizar_albaranes_vencidos,
    iniciar_finalizador_automatico,
)
from utils.db import init_db
from utils.limpieza_fotos import iniciar_limpieza_automatica
from utils.login import (
    aplicar_cookie_pendiente,
    cerrar_sesion,
    mostrar_login,
    obtener_permisos,
)

init_db()
finalizar_albaranes_vencidos()
iniciar_limpieza_automatica()

st.set_page_config(page_title="Almacén Mator", layout="wide")
iniciar_finalizador_automatico()

permisos = obtener_permisos()
if permisos is None:
    mostrar_login()
    st.stop()
aplicar_cookie_pendiente()

paginas = [
    ("secciones/01_Entrada.py", "Entrada", "📥", "entrada"),
    ("secciones/02_Procesando.py", "Procesando", "⚙️", "procesando"),
    ("secciones/03_Finalizados.py", "Finalizados", "✅", "finalizados"),
    ("secciones/04_Reportes.py", "Reportes", "📊", "reportes"),
    ("secciones/05_Equipos.py", "Equipos", "🧰", "equipos"),
    ("secciones/06_Ventas.py", "Ventas", "💰", "ventas"),
    ("secciones/07_Almacen.py", "Almacen Virtual", "📦", "almacen"),
]
paginas = [pagina for pagina in paginas if pagina[3] in permisos]


def mostrar_inicio():
    mostrar_fondo_inicio()
    mostrar_logo()
    st.markdown("""
        <h1 style='text-align: left; color: #e6001a; font-family: Arial, sans-serif; font-weight: 800; font-style: italic; letter-spacing: -0.5px;'>
            Almacen Mator - Virtual storage
        </h1>
    """, unsafe_allow_html=True)

    st.markdown(
        '<p class="mator-home-label">Selecciona una sección:</p>',
        unsafe_allow_html=True,
    )

    with st.container():
        st.markdown(
            '<span class="mator-home-menu" aria-hidden="true"></span>',
            unsafe_allow_html=True,
        )

        for ruta, nombre, icono, _ in paginas:
            st.page_link(ruta, label=nombre, icon=icono)


with st.sidebar:
    if st.button("Cerrar sesión"):
        cerrar_sesion()
        st.rerun()

pagina = st.navigation(
    [
        st.Page(mostrar_inicio, title="Inicio", icon="🏠"),
        *[
            st.Page(ruta, title=nombre, icon=icono)
            for ruta, nombre, icono, _ in paginas
        ],
    ]
)
pagina.run()
