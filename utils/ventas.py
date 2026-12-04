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
    "Unidades",
    "Referencia",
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


def obtener_salidas_almacen(fecha_inicio, fecha_fin, equipo=None):
    if fecha_inicio > fecha_fin:
        raise ValueError("La fecha de inicio no puede ser posterior a la fecha final.")

    filtro_equipo = " AND m.material = ?" if equipo else ""
    parametros = (fecha_inicio.isoformat(), fecha_fin.isoformat()) + (
        (equipo,) if equipo else ()
    )
    conn = get_conn()
    try:
        filas = conn.execute(
            "SELECT m.id, m.fecha, m.albaran_id, COALESCE(a.estado, ''), "
            "COALESCE(a.nombre, ''), COALESCE(a.empresa, ''), "
            "COALESCE(a.telefono, ''), COALESCE(a.email, ''), "
            "COALESCE(a.direccion_envio, ''), m.material, "
            "COALESCE(m.codigo_material, ''), "
            "(m.palets * m.unidades_por_palet + m.unidades_sueltas), "
            "COALESCE(m.referencia, '') "
            "FROM almacen_movimientos m "
            "LEFT JOIN albaranes a ON a.id=m.albaran_id "
            "WHERE m.tipo='salida' AND substr(m.fecha, 1, 10) BETWEEN ? AND ? "
            "AND (m.albaran_id IS NULL OR a.estado IN ('procesando', 'finalizado'))"
            + filtro_equipo
            + " ORDER BY m.fecha, m.id",
            parametros,
        ).fetchall()
    finally:
        conn.close()
    return pd.DataFrame(filas, columns=COLUMNAS_VENTAS)


def listar_equipos_con_salidas():
    conn = get_conn()
    try:
        filas = conn.execute(
            "SELECT DISTINCT m.material FROM almacen_movimientos m "
            "LEFT JOIN albaranes a ON a.id=m.albaran_id "
            "WHERE m.tipo='salida' AND m.material <> '' "
            "AND (m.albaran_id IS NULL OR a.estado IN ('procesando', 'finalizado')) "
            "ORDER BY m.material"
        ).fetchall()
    finally:
        conn.close()
    return [fila[0] for fila in filas]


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


COLORES_GRAFICA = (
    "#2266a8", "#36a37c", "#e0a12f", "#9d68b5",
    "#de6652", "#39a9c5", "#718096", "#b0b0b0",
)


def _numero(valor):
    return f"{valor:,.0f}".replace(",", ".")


def _texto(x, y, contenido, tamano=13, ancla="start", color="#455a64", negrita=False, giro=None):
    peso = ' font-weight="bold"' if negrita else ""
    transformacion = f' transform="rotate({giro} {x:.1f} {y:.1f})"' if giro else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancla}" font-family="sans-serif" '
        f'font-size="{tamano}" fill="{color}"{peso}{transformacion}>{escape(str(contenido))}</text>'
    )


def _inicio_svg(ancho, alto, titulo):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}">',
        '<rect width="100%" height="100%" fill="white"/>',
        _texto(20, 32, titulo, tamano=20, color="#17324d", negrita=True),
    ]


def _cuadricula_vertical(elementos, maximo, izquierda, arriba, x_fin, y_fin):
    for marca in range(6):
        y = y_fin - (y_fin - arriba) * marca / 5
        elementos.append(
            f'<line x1="{izquierda}" y1="{y:.1f}" x2="{x_fin}" y2="{y:.1f}" stroke="#d9e0e7"/>'
        )
        elementos.append(
            _texto(izquierda - 10, y + 5, _numero(maximo * marca / 5), ancla="end")
        )


def _etiquetas_x(elementos, etiquetas, izquierda, paso, y_fin, maximo_etiquetas, giro=None):
    intervalo = max(1, -(-len(etiquetas) // maximo_etiquetas))
    for indice, etiqueta in enumerate(etiquetas):
        if indice % intervalo and indice != len(etiquetas) - 1:
            continue
        x = izquierda + paso * (indice + 0.5)
        elementos.append(
            _texto(x, y_fin + 22, etiqueta, ancla="end" if giro else "middle", giro=giro)
        )


def _leyenda(elementos, nombres, x, arriba):
    for indice, nombre in enumerate(nombres):
        y = arriba + indice * 28
        elementos.append(
            f'<rect x="{x}" y="{y}" width="16" height="16" fill="{COLORES_GRAFICA[indice % len(COLORES_GRAFICA)]}"/>'
        )
        elementos.append(_texto(x + 24, y + 13, str(nombre)[:28], tamano=14, color="#263238"))


def grafica_linea(etiquetas, valores, titulo):
    ancho, alto = 1000, 420
    izquierda, arriba, y_fin, x_fin = 80, 60, 350, 970
    maximo = max(max(valores, default=0), 1)
    elementos = _inicio_svg(ancho, alto, titulo)
    _cuadricula_vertical(elementos, maximo, izquierda, arriba, x_fin, y_fin)
    paso = (x_fin - izquierda) / max(len(valores), 1)
    puntos = [
        (izquierda + paso * (indice + 0.5), y_fin - (y_fin - arriba) * valor / maximo)
        for indice, valor in enumerate(valores)
    ]
    if puntos:
        trazado = " ".join(f"{x:.1f},{y:.1f}" for x, y in puntos)
        elementos.append(
            f'<polyline points="{trazado}" fill="none" stroke="{COLORES_GRAFICA[0]}" stroke-width="3"/>'
        )
        for x, y in puntos:
            elementos.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{COLORES_GRAFICA[0]}"/>')
    _etiquetas_x(elementos, etiquetas, izquierda, paso, y_fin, 15, giro=-35)
    elementos.append("</svg>")
    return "\n".join(elementos)


def grafica_barras_apiladas(etiquetas, series, titulo, leyenda=True):
    ancho, alto = (1000 if leyenda else 700), 420
    derecha = ancho - (230 if leyenda else 30)
    izquierda, arriba, y_fin = 80, 60, 350
    nombres = list(series)
    totales = [
        sum(series[nombre][indice] for nombre in nombres)
        for indice in range(len(etiquetas))
    ]
    maximo = max(max(totales, default=0), 1)
    elementos = _inicio_svg(ancho, alto, titulo)
    _cuadricula_vertical(elementos, maximo, izquierda, arriba, derecha, y_fin)
    paso = (derecha - izquierda) / max(len(etiquetas), 1)
    ancho_barra = max(4, min(60, paso * 0.65))
    for indice in range(len(etiquetas)):
        x = izquierda + paso * (indice + 0.5) - ancho_barra / 2
        y_base = y_fin
        for numero, nombre in enumerate(nombres):
            valor = series[nombre][indice]
            if not valor:
                continue
            alto_barra = (y_fin - arriba) * valor / maximo
            elementos.append(
                f'<rect x="{x:.1f}" y="{y_base - alto_barra:.1f}" width="{ancho_barra:.1f}" '
                f'height="{alto_barra:.1f}" fill="{COLORES_GRAFICA[numero % len(COLORES_GRAFICA)]}"/>'
            )
            y_base -= alto_barra
        if totales[indice]:
            elementos.append(
                _texto(x + ancho_barra / 2, y_base - 6, _numero(totales[indice]), tamano=12, ancla="middle")
            )
    _etiquetas_x(elementos, etiquetas, izquierda, paso, y_fin, 12, giro=-35)
    if leyenda:
        _leyenda(elementos, nombres, derecha + 20, arriba)
    elementos.append("</svg>")
    return "\n".join(elementos)


def grafica_barras(etiquetas, valores, titulo):
    return grafica_barras_apiladas(etiquetas, {"Unidades": list(valores)}, titulo, leyenda=False)


def grafica_barras_horizontales(etiquetas, valores, titulo):
    ancho = 1000
    izquierda, derecha, arriba = 260, 950, 60
    alto_fila = 34
    alto = arriba + max(len(etiquetas), 1) * alto_fila + 30
    maximo = max(max(valores, default=0), 1)
    elementos = _inicio_svg(ancho, alto, titulo)
    for indice, (etiqueta, valor) in enumerate(zip(etiquetas, valores)):
        y = arriba + indice * alto_fila
        largo = (derecha - izquierda - 60) * valor / maximo
        elementos.append(_texto(izquierda - 10, y + 19, str(etiqueta)[:34], tamano=14, ancla="end", color="#263238"))
        elementos.append(
            f'<rect x="{izquierda}" y="{y + 4}" width="{largo:.1f}" height="22" fill="{COLORES_GRAFICA[0]}"/>'
        )
        elementos.append(_texto(izquierda + largo + 8, y + 20, _numero(valor), tamano=13))
    elementos.append("</svg>")
    return "\n".join(elementos)


def inicio_base_dashboard(hoy, meses=12):
    mes = hoy.year * 12 + hoy.month - 1 - (meses - 1)
    return date(mes // 12, mes % 12 + 1, 1)


def _con_periodos(detalle):
    return detalle.assign(
        Dia=detalle["Fecha"].str.slice(0, 10), Mes=detalle["Fecha"].str.slice(0, 7)
    )


def _lista_meses(hoy, meses):
    inicio = inicio_base_dashboard(hoy, meses)
    resultado = []
    for desplazamiento in range(meses):
        indice = inicio.year * 12 + inicio.month - 1 + desplazamiento
        resultado.append(f"{indice // 12}-{indice % 12 + 1:02d}")
    return resultado


def calcular_kpis(detalle, hoy):
    datos = _con_periodos(detalle)
    mes_actual = hoy.strftime("%Y-%m")
    mes_anterior = (hoy.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    en_mes = datos[datos["Mes"] == mes_actual]
    unidades_mes = int(en_mes["Unidades"].sum())
    unidades_anterior = int(datos.loc[datos["Mes"] == mes_anterior, "Unidades"].sum())
    variacion = (
        (unidades_mes - unidades_anterior) / unidades_anterior * 100
        if unidades_anterior
        else None
    )
    return {
        "hoy": int(datos.loc[datos["Dia"] == hoy.isoformat(), "Unidades"].sum()),
        "mes": unidades_mes,
        "mes_anterior": unidades_anterior,
        "variacion": variacion,
        "pedidos": int(en_mes["Albarán"].dropna().nunique()),
    }


def ventas_diarias(detalle, hoy, dias=30):
    datos = _con_periodos(detalle)
    por_dia = datos.groupby("Dia")["Unidades"].sum()
    fechas = [hoy - timedelta(days=dias - 1 - numero) for numero in range(dias)]
    return (
        [f"{fecha:%d/%m}" for fecha in fechas],
        [int(por_dia.get(fecha.isoformat(), 0)) for fecha in fechas],
    )


def ventas_mensuales(detalle, hoy, meses=12):
    por_mes = _con_periodos(detalle).groupby("Mes")["Unidades"].sum()
    claves = _lista_meses(hoy, meses)
    return [f"{clave[5:]}/{clave[:4]}" for clave in claves], [
        int(por_mes.get(clave, 0)) for clave in claves
    ]


def familia_producto(equipo):
    palabras = str(equipo or "").split()
    return palabras[0].upper() if palabras else "SIN FAMILIA"


def ventas_por_familia(detalle, hoy, meses=12, maximo_familias=6):
    claves = _lista_meses(hoy, meses)
    etiquetas = [f"{clave[5:]}/{clave[:4]}" for clave in claves]
    datos = _con_periodos(detalle)
    datos = datos.assign(Familia=datos["Equipo"].map(familia_producto))
    principales = list(
        datos.groupby("Familia")["Unidades"].sum().sort_values(ascending=False).head(maximo_familias).index
    )
    datos["Familia"] = datos["Familia"].where(datos["Familia"].isin(principales), "OTRAS")
    por_familia = datos.groupby(["Familia", "Mes"])["Unidades"].sum()
    nombres = principales + (["OTRAS"] if "OTRAS" in set(datos["Familia"]) else [])
    series = {
        nombre: [int(por_familia.get((nombre, clave), 0)) for clave in claves]
        for nombre in nombres
    }
    return etiquetas, series


def top_clientes(detalle, limite=10):
    clientes = detalle["Empresa"].where(detalle["Empresa"].str.strip().ne(""), detalle["Solicitado por"])
    clientes = clientes.where(clientes.str.strip().ne(""), "Sin cliente")
    ranking = (
        detalle.assign(Cliente=clientes)
        .groupby("Cliente")["Unidades"]
        .sum()
        .sort_values(ascending=False)
        .head(limite)
    )
    return list(ranking.index), [int(valor) for valor in ranking.values]


