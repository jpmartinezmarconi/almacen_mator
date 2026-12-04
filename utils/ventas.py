import calendar
import io
from datetime import date, timedelta
from html import escape

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from utils.db import get_conn


COLUMNAS_VENTAS = (
    "ID movimiento",
    "Fecha",
    "Albarán",
    "Estado",
    "Solicitado por",
    "Empresa",
    "Teléfono",
    "Email",
    "Dirección de envío",
    "Equipo",
    "Código",
    "Palets",
    "Unidades por palet",
    "Unidades sueltas",
    "Unidades",
    "Referencia",
    "Almacén",
    "Sección",
    "Ubicación",
)
COLUMNAS_RESUMEN = ("Fecha", "Equipo", "Código", "Unidades")


def calcular_rango_fechas(
    periodo,
    referencia=None,
    trimestre=None,
    fecha_inicio=None,
    fecha_fin=None,
):
    if periodo == "Rango personalizado":
        if fecha_inicio is None or fecha_fin is None or fecha_inicio > fecha_fin:
            raise ValueError("Selecciona un rango de fechas válido.")
        return fecha_inicio, fecha_fin

    if referencia is None:
        raise ValueError("Selecciona una fecha de referencia.")

    if periodo == "Mes":
        ultimo_dia = calendar.monthrange(referencia.year, referencia.month)[1]
        return referencia.replace(day=1), referencia.replace(day=ultimo_dia)
    if periodo == "Semana":
        inicio = referencia - timedelta(days=referencia.weekday())
        return inicio, inicio + timedelta(days=6)
    if periodo == "Trimestre":
        if trimestre not in (1, 2, 3, 4):
            raise ValueError("Selecciona un trimestre válido.")
        mes_inicio = (trimestre - 1) * 3 + 1
        ultimo_mes = mes_inicio + 2
        return (
            date(referencia.year, mes_inicio, 1),
            date(
                referencia.year,
                ultimo_mes,
                calendar.monthrange(referencia.year, ultimo_mes)[1],
            ),
        )
    if periodo == "Año":
        return date(referencia.year, 1, 1), date(referencia.year, 12, 31)
    raise ValueError("Selecciona un periodo válido.")


def obtener_salidas_almacen(fecha_inicio, fecha_fin):
    if fecha_inicio > fecha_fin:
        raise ValueError("La fecha de inicio no puede ser posterior a la fecha final.")

    conn = get_conn()
    try:
        filas = conn.execute(
            "SELECT m.id, m.fecha, m.albaran_id, COALESCE(a.estado, ''), "
            "COALESCE(a.nombre, ''), COALESCE(a.empresa, ''), "
            "COALESCE(a.telefono, ''), COALESCE(a.email, ''), "
            "COALESCE(a.direccion_envio, ''), m.material, "
            "COALESCE(m.codigo_material, ''), m.palets, m.unidades_por_palet, "
            "m.unidades_sueltas, "
            "(m.palets * m.unidades_por_palet + m.unidades_sueltas), "
            "COALESCE(m.referencia, ''), COALESCE(alm.nombre, ''), "
            "COALESCE(sec.nombre, ''), COALESCE(u.codigo, '') "
            "FROM almacen_movimientos m "
            "LEFT JOIN albaranes a ON a.id=m.albaran_id "
            "JOIN almacen_ubicaciones u ON u.id=m.ubicacion_id "
            "JOIN almacen_secciones sec ON sec.id=u.seccion_id "
            "JOIN almacenes alm ON alm.id=sec.almacen_id "
            "WHERE m.tipo='salida' AND substr(m.fecha, 1, 10) BETWEEN ? AND ? "
            "AND (m.albaran_id IS NULL OR a.estado IN ('procesando', 'finalizado')) "
            "ORDER BY m.fecha, m.id",
            (fecha_inicio.isoformat(), fecha_fin.isoformat()),
        ).fetchall()
    finally:
        conn.close()
    return pd.DataFrame(filas, columns=COLUMNAS_VENTAS)


def crear_resumen_ventas(detalle):
    if detalle.empty:
        return pd.DataFrame(columns=COLUMNAS_RESUMEN)

    resumen = detalle.assign(Fecha=detalle["Fecha"].str.slice(0, 10))
    return (
        resumen.groupby(["Fecha", "Equipo", "Código"], as_index=False, sort=True)[
            "Unidades"
        ]
        .sum()
        .loc[:, COLUMNAS_RESUMEN]
    )


def crear_excel_ventas(detalle, resumen):
    libro = Workbook()
    libro.remove(libro.active)
    for titulo, dataframe in (("Detalle", detalle), ("Resumen", resumen)):
        hoja = libro.create_sheet(titulo)
        hoja.append(list(dataframe.columns))
        for celda in hoja[1]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill("solid", fgColor="245A81")
            celda.alignment = Alignment(wrap_text=True)
        for fila in dataframe.itertuples(index=False, name=None):
            hoja.append(list(fila))
            for celda in hoja[hoja.max_row]:
                if isinstance(celda.value, str):
                    celda.data_type = "s"
                    celda.alignment = Alignment(wrap_text=True, vertical="top")
        hoja.freeze_panes = "A2"
        hoja.auto_filter.ref = hoja.dimensions
        for indice, columna in enumerate(dataframe.columns, start=1):
            valores = dataframe[columna].astype(str).tolist()
            ancho = max([len(str(columna))] + [len(valor) for valor in valores])
            hoja.column_dimensions[get_column_letter(indice)].width = min(ancho + 2, 40)

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def crear_grafica_ventas(resumen, fecha_inicio, fecha_fin):
    etiquetas_equipo = resumen["Equipo"].astype(str)
    codigos = resumen["Código"].fillna("").astype(str)
    etiquetas = etiquetas_equipo.where(
        codigos.eq(""), etiquetas_equipo + " (" + codigos + ")"
    )
    datos = resumen.assign(Equipo_grafica=etiquetas)
    por_equipo = datos.groupby("Equipo_grafica")["Unidades"].sum().sort_values(
        ascending=False
    )
    principales = list(por_equipo.head(7).index)
    datos["Equipo_grafica"] = datos["Equipo_grafica"].where(
        datos["Equipo_grafica"].isin(principales), "Otros equipos"
    )
    datos = datos.groupby(
        ["Fecha", "Equipo_grafica"], as_index=False, sort=True
    )["Unidades"].sum()
    tabla = datos.pivot(
        index="Fecha", columns="Equipo_grafica", values="Unidades"
    ).fillna(0)
    equipos = [equipo for equipo in principales if equipo in tabla.columns]
    if "Otros equipos" in tabla.columns:
        equipos.append("Otros equipos")

    ancho, alto = 1400, 720
    izquierda, arriba, abajo, ancho_leyenda = 100, 100, 120, 330
    derecha = ancho - ancho_leyenda
    grafica_ancho = derecha - izquierda
    grafica_alto = alto - arriba - abajo
    total_unidades = int(resumen["Unidades"].sum())
    titulo = (
        f"Salidas de almacen: {fecha_inicio:%d/%m/%Y} - {fecha_fin:%d/%m/%Y}"
    )
    maximo = max(float(tabla[equipos].sum(axis=1).max()), 1)
    colores = ("#2266a8", "#36a37c", "#e0a12f", "#9d68b5", "#de6652", "#39a9c5", "#718096", "#b0b0b0")
    x_fin = izquierda + grafica_ancho
    y_fin = arriba + grafica_alto
    elementos_svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{izquierda}" y="45" font-family="sans-serif" font-size="26" font-weight="bold" fill="#17324d">{escape(titulo)}</text>',
        f'<text x="{izquierda}" y="75" font-family="sans-serif" font-size="17" fill="#455a64">Total: {total_unidades:,} unidades</text>',
    ]
    for marca in range(6):
        valor = maximo * marca / 5
        y = y_fin - grafica_alto * marca / 5
        texto = f"{valor:,.0f}".replace(",", ".")
        elementos_svg.append(
            f'<line x1="{izquierda}" y1="{y:.1f}" x2="{x_fin}" y2="{y:.1f}" stroke="#d9e0e7"/>'
        )
        elementos_svg.append(
            f'<text x="{izquierda - 12}" y="{y + 5:.1f}" text-anchor="end" font-family="sans-serif" font-size="14" fill="#455a64">{escape(texto)}</text>'
        )

    categorias = len(tabla.index)
    paso = grafica_ancho / max(categorias, 1)
    ancho_barra = max(2, min(32, paso * 0.72))
    for indice, fecha in enumerate(tabla.index):
        x_centro = izquierda + paso * (indice + 0.5)
        y_base = y_fin
        for color_indice, equipo in enumerate(equipos):
            unidades = float(tabla.at[fecha, equipo])
            if not unidades:
                continue
            alto_barra = grafica_alto * unidades / maximo
            elementos_svg.append(
                f'<rect x="{x_centro - ancho_barra / 2:.1f}" y="{y_base - alto_barra:.1f}" '
                f'width="{ancho_barra:.1f}" height="{alto_barra:.1f}" '
                f'fill="{colores[color_indice % len(colores)]}"/>'
            )
            y_base -= alto_barra

    max_etiquetas = 12
    intervalo = max(1, (categorias + max_etiquetas - 1) // max_etiquetas)
    indices_etiqueta = list(range(0, categorias, intervalo))
    if categorias and indices_etiqueta[-1] != categorias - 1:
        indices_etiqueta.append(categorias - 1)
    for indice in indices_etiqueta:
        fecha = tabla.index[indice]
        x = izquierda + paso * (indice + 0.5)
        elementos_svg.append(
            f'<line x1="{x:.1f}" y1="{y_fin}" x2="{x:.1f}" y2="{y_fin + 6}" stroke="#455a64"/>'
        )
        etiqueta_fecha = f"{fecha[8:10]}/{fecha[5:7]}"
        elementos_svg.append(
            f'<text x="{x:.1f}" y="{y_fin + 27}" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#455a64">{etiqueta_fecha}</text>'
        )

    elementos_svg.append(
        f'<text x="{izquierda + grafica_ancho / 2:.1f}" y="{alto - 24}" text-anchor="middle" font-family="sans-serif" font-size="16" fill="#455a64">Fecha</text>'
    )
    elementos_svg.append(
        f'<text x="26" y="{arriba + grafica_alto / 2:.1f}" transform="rotate(-90 26 {arriba + grafica_alto / 2:.1f})" text-anchor="middle" font-family="sans-serif" font-size="16" fill="#455a64">Unidades</text>'
    )
    for indice, equipo in enumerate(equipos):
        y = arriba + indice * 32
        color = colores[indice % len(colores)]
        elementos_svg.append(
            f'<rect x="{derecha + 24}" y="{y}" width="18" height="18" fill="{color}"/>'
        )
        elementos_svg.append(
            f'<text x="{derecha + 52}" y="{y + 15}" font-family="sans-serif" font-size="15" fill="#263238">{escape(equipo[:39])}</text>'
        )
    elementos_svg.append("</svg>")
    return "\n".join(elementos_svg)
