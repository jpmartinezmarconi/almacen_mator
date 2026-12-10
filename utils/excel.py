import re
import textwrap
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill


def _escribir_texto(celda, valor):
    celda.value = "" if valor is None else str(valor)
    celda.data_type = "s"
    celda.alignment = Alignment(vertical="top", wrap_text=True)


def _altura_fila(texto, ancho):
    lineas = sum(
        max(1, len(textwrap.wrap(linea, width=ancho)))
        for linea in str(texto or "").split("\n")
    )
    return min(409, max(22, lineas * 16 + 6))


def excel_albaran(datos, id_albaran):
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Albarán"
    for columna, ancho in {"A": 22, "B": 25, "C": 25, "D": 18}.items():
        hoja.column_dimensions[columna].width = ancho

    hoja.merge_cells("A1:D1")
    hoja["A1"] = f"Albarán #{id_albaran}"
    hoja["A1"].font = Font(bold=True, color="FFFFFF", size=16)
    hoja["A1"].fill = PatternFill("solid", fgColor="1F4E78")
    hoja["A1"].alignment = Alignment(vertical="center")
    hoja.row_dimensions[1].height = 30

    def escribir_campo(fila, etiqueta, valor):
        hoja.cell(fila, 1, etiqueta).font = Font(bold=True, color="1F4E78")
        hoja.merge_cells(start_row=fila, start_column=2, end_row=fila, end_column=4)
        _escribir_texto(hoja.cell(fila, 2), valor)
        hoja.row_dimensions[fila].height = _altura_fila(valor, 60)

    fila = 3
    for etiqueta, clave in (
        ("Fecha", "fecha"),
        ("Nombre", "nombre"),
        ("Empresa", "empresa"),
        ("Teléfono", "telefono"),
        ("Email", "email"),
        ("Dirección de envío", "direccion_envio"),
        ("Solicitado por", "solicitado_por"),
        ("Estado", "estado"),
        ("Entrega", "envio_recogida"),
    ):
        escribir_campo(fila, etiqueta, datos.get(clave))
        fila += 1

    fila += 1
    hoja.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=3)
    for columna, titulo in ((1, "Material"), (4, "Unidades")):
        celda = hoja.cell(fila, columna, titulo)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
        celda.alignment = Alignment(vertical="center")
    hoja.row_dimensions[fila].height = 24
    fila += 1

    for linea in (datos.get("materiales") or "").splitlines():
        linea = linea.strip()
        if not linea:
            continue
        coincidencia = re.fullmatch(r"(.*?)\s*-\s*(\d+)\s+unidad(?:es)?\s*", linea, re.IGNORECASE)
        material = coincidencia.group(1) if coincidencia else linea
        unidades = int(coincidencia.group(2)) if coincidencia else None
        hoja.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=3)
        _escribir_texto(hoja.cell(fila, 1), material)
        hoja.cell(fila, 4, unidades).alignment = Alignment(vertical="top")
        hoja.row_dimensions[fila].height = _altura_fila(material, 60)
        fila += 1

    fila += 1
    for etiqueta, clave in (
        ("Comentario", "comentario"),
        ("Observaciones", "observaciones"),
        ("Mensaje final", "mensaje_final"),
        ("Ubicaciones", "ubicaciones"),
    ):
        escribir_campo(fila, etiqueta, datos.get(clave))
        fila += 1

    hoja.sheet_view.showGridLines = False
    hoja.sheet_properties.pageSetUpPr.fitToPage = True
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def leer_ubicaciones_excel(ruta):
    libro = load_workbook(ruta, read_only=True)
    try:
        filas = libro.active.iter_rows(values_only=True)
        cabecera = next(filas, ())
        if "ubicaciones" in cabecera:
            datos = next(filas, ())
            indice = cabecera.index("ubicaciones")
            return datos[indice] if indice < len(datos) else None
        for fila in filas:
            if len(fila) > 1 and fila[0] == "Ubicaciones":
                return fila[1]
        return None
    finally:
        libro.close()


def generar_excel(datos, id_albaran):
    ruta = f"data/albaran_{id_albaran}.xlsx"
    with open(ruta, "wb") as archivo:
        archivo.write(excel_albaran(datos, id_albaran))
    return ruta
