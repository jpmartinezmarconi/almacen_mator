from datetime import date, datetime
import re
from zoneinfo import ZoneInfo

import streamlit as st
import streamlit.components.v1 as components

from utils.branding import mostrar_logo
from utils.ventas import (
    calcular_kpis,
    calcular_rango_fechas,
    crear_excel_ventas,
    crear_resumen_ventas,
    grafica_barras,
    grafica_barras_apiladas,    grafica_barras_horizontales,
    grafica_linea,
    inicio_base_dashboard,
    listar_equipos_con_salidas,
    obtener_salidas_almacen,
    top_clientes,
    ventas_diarias,
    ventas_mensuales,
    ventas_por_familia,
)


def mostrar_grafica(svg, nombre_archivo, clave):
    alto = int(re.search(r'height="(\d+)"', svg).group(1))
    adaptable = svg.replace("<svg ", '<svg style="width:100%;max-width:1000px;height:auto" ', 1)
    components.html(adaptable, height=alto + 10, scrolling=False)
    st.download_button(
        "Descargar gráfica SVG",
        data=svg.encode("utf-8"),
        file_name=nombre_archivo,
        mime="image/svg+xml",
        key=clave,
    )


mostrar_logo()
st.title("Ventas")
st.caption(
    "Unidades de salida registradas al procesar albaranes o movimientos del "
    "almacén. Los albaranes cancelados no se incluyen."
)

hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()

base = obtener_salidas_almacen(inicio_base_dashboard(hoy), hoy)
kpis = calcular_kpis(base, hoy)
tarjetas = st.columns(4)
tarjetas[0].metric("Ventas hoy", f"{kpis['hoy']:,}".replace(",", "."))
tarjetas[1].metric("Ventas mes actual", f"{kpis['mes']:,}".replace(",", "."))
tarjetas[2].metric(
    "Comparación con mes anterior",
    "—" if kpis["variacion"] is None else f"{kpis['variacion']:+.1f}%",
    help=f"Mes anterior: {kpis['mes_anterior']:,} unidades".replace(",", "."),
)
tarjetas[3].metric("Número de pedidos (mes actual)", kpis["pedidos"])

st.subheader("Ventas por día (últimos 30 días)")
etiquetas, valores = ventas_diarias(base, hoy)
mostrar_grafica(
    grafica_linea(etiquetas, valores, "Ventas por día (últimos 30 días)"),
    "ventas_por_dia.svg",
    "descargar_linea_ventas",
)

st.subheader("Ventas por mes")
etiquetas, valores = ventas_mensuales(base, hoy)
mostrar_grafica(
    grafica_barras(etiquetas, valores, "Ventas por mes (últimos 12 meses)"),
    "ventas_por_mes.svg",
    "descargar_barras_ventas",
)

st.subheader("Ventas por familia de producto")
etiquetas, series = ventas_por_familia(base, hoy)
mostrar_grafica(
    grafica_barras_apiladas(etiquetas, series, "Ventas por familia de producto"),
    "ventas_por_familia.svg",
    "descargar_familia_ventas",
)
st.caption("La familia de producto es la primera palabra del nombre del equipo.")

st.divider()
st.subheader("Top 10 clientes y detalle por periodo")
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
    st.subheader("Top 10 clientes")
    etiquetas, valores = top_clientes(detalle)
    mostrar_grafica(
        grafica_barras_horizontales(
            etiquetas,
            valores,
            f"Top 10 clientes: {desde:%d/%m/%Y} - {hasta:%d/%m/%Y}",
        ),
        f"top_clientes_{desde.isoformat()}_{hasta.isoformat()}.svg",
        "descargar_clientes_ventas",
    )
    st.caption("El cliente es la empresa del albarán (o quien lo solicita si no hay empresa).")
    st.subheader("Detalle de salidas")
    st.dataframe(detalle, use_container_width=True, hide_index=True)

st.divider()
st.subheader("Albaranes procesados por equipo")
equipos_disponibles = listar_equipos_con_salidas()
equipo = st.selectbox(
    "Buscar equipo (escribe para filtrar)",
    equipos_disponibles,
    index=None,
    placeholder="Escribe el nombre del equipo",
    key="equipo_ventas",
)
if equipo:
    historial = obtener_salidas_almacen(date(2000, 1, 1), hoy, equipo=equipo)
    st.metric(
        "Unidades procesadas de este equipo",
        f"{int(historial['Unidades'].sum()):,}".replace(",", "."),
    )
    st.caption(
        f"{historial['Albarán'].dropna().nunique()} albaranes procesados "
        "(histórico completo, sin límite de fechas)."
    )
    st.dataframe(historial, use_container_width=True, hide_index=True)
    nombre_equipo = re.sub(r"[^A-Za-z0-9_-]+", "_", equipo).strip("_") or "equipo"
    st.download_button(
        "Descargar albaranes del equipo (Excel)",
        data=crear_excel_ventas(historial, crear_resumen_ventas(historial)),
        file_name=f"albaranes_{nombre_equipo}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="descargar_equipo_ventas",
    )

archivo_excel = crear_excel_ventas(detalle, resumen)
st.download_button(
    "Descargar Excel de ventas",
    data=archivo_excel,
    file_name=f"ventas_{desde.isoformat()}_{hasta.isoformat()}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    key="descargar_excel_ventas",
)
