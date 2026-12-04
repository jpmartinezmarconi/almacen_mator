from datetime import date, datetime
from zoneinfo import ZoneInfo

import streamlit as st
import streamlit.components.v1 as components

from utils.branding import mostrar_logo
from utils.ventas import (
    calcular_rango_fechas,
    crear_excel_ventas,
    crear_grafica_ventas,
    crear_resumen_ventas,
    obtener_salidas_almacen,
)


mostrar_logo()
st.title("Ventas")
st.caption(
    "Consulta las salidas registradas al procesar albaranes o movimientos del "
    "almacén. Los albaranes cancelados no se incluyen."
)

hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
periodo = st.selectbox(
    "Periodo de la gráfica",
    ["Mes", "Semana", "Trimestre", "Año", "Rango personalizado"],
    key="periodo_ventas",
)

referencia = None
trimestre = None
fecha_inicio = None
fecha_fin = None

if periodo in ("Mes", "Semana"):
    referencia = st.date_input(
        "Selecciona una fecha de referencia",
        value=hoy,
        key=f"referencia_ventas_{periodo.lower()}",
    )
elif periodo == "Trimestre":
    anio = st.number_input(
        "Año del trimestre",
        min_value=2000,
        max_value=hoy.year + 1,
        value=hoy.year,
        step=1,
        key="anio_trimestre_ventas",
    )
    referencia = date(int(anio), 1, 1)
    trimestre = st.selectbox(
        "Trimestre",
        options=[1, 2, 3, 4],
        index=(hoy.month - 1) // 3,
        format_func=lambda valor: f"T{valor}",
        key="trimestre_ventas",
    )
elif periodo == "Año":
    anio = st.number_input(
        "Año",
        min_value=2000,
        max_value=hoy.year + 1,
        value=hoy.year,
        step=1,
        key="anio_ventas",
    )
    referencia = date(int(anio), 1, 1)
else:
    columnas_fechas = st.columns(2)
    with columnas_fechas[0]:
        fecha_inicio = st.date_input(
            "Desde",
            value=hoy.replace(day=1),
            key="fecha_inicio_ventas",
        )
    with columnas_fechas[1]:
        fecha_fin = st.date_input(
            "Hasta",
            value=hoy,
            key="fecha_fin_ventas",
        )

try:
    desde, hasta = calcular_rango_fechas(
        periodo,
        referencia=referencia,
        trimestre=trimestre,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
except ValueError as error:
    st.error(str(error))
    st.stop()

st.caption(f"Fechas incluidas: {desde:%d/%m/%Y} – {hasta:%d/%m/%Y}")
detalle = obtener_salidas_almacen(desde, hasta)
resumen = crear_resumen_ventas(detalle)

if detalle.empty:
    st.info("No hay salidas procesadas en el periodo seleccionado.")
else:
    st.metric(
        "Unidades de salida",
        f"{int(detalle['Unidades'].sum()):,}".replace(",", "."),
    )
    st.subheader("Salidas por fecha y equipo")
    grafica = crear_grafica_ventas(resumen, desde, hasta)
    components.html(grafica, height=720, scrolling=False)
    st.caption(
        "La gráfica agrupa por equipo y desglosa cada barra por referencia; los "
        "menos frecuentes se agrupan como «Otros equipos» y «Otras referencias». "
        "El Excel incluye todas las salidas."
    )
    st.download_button(
        "Descargar gráfica SVG",
        data=grafica.encode("utf-8"),
        file_name=f"ventas_{desde.isoformat()}_{hasta.isoformat()}.svg",
        mime="image/svg+xml",
        key="descargar_grafica_ventas",
    )
    st.subheader("Detalle de salidas")
    st.dataframe(detalle, use_container_width=True, hide_index=True)

archivo_excel = crear_excel_ventas(detalle, resumen)
st.download_button(
    "Descargar Excel de ventas",
    data=archivo_excel,
    file_name=f"ventas_{desde.isoformat()}_{hasta.isoformat()}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    key="descargar_excel_ventas",
)
