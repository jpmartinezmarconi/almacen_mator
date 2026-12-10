import os
import runpy
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime
from io import BytesIO
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook

from utils.excel import excel_albaran, generar_excel, leer_ubicaciones_excel


def valor_para_etiqueta(hoja, etiqueta):
    for fila in hoja.iter_rows():
        if fila[0].value == etiqueta:
            return fila[1].value
    raise AssertionError(f"No se encontró la etiqueta {etiqueta}")


class ExcelAlbaranesTest(unittest.TestCase):
    def test_formato_datos_completos_y_materiales_separados(self):
        datos = {
            "fecha": "2026-12-10", "nombre": "=Ana", "empresa": "Empresa",
            "telefono": "00123", "email": "ana@example.test",
            "direccion_envio": "Primera línea\nSegunda línea", "solicitado_por": "Luis",
            "estado": "finalizado", "envio_recogida": "Vienen a buscar",
            "materiales": "Cable - rojo [Codigo: 001] - 12 unidades\nPieza-2 unidad\nMaterial antiguo",
            "comentario": "Comentario", "observaciones": "Revisado",
            "mensaje_final": "Entregado", "ubicaciones": "Nave 1 / A / A1",
        }
        hoja = load_workbook(BytesIO(excel_albaran(datos, 42))).active

        self.assertEqual(hoja["A1"].value, "Albarán #42")
        for etiqueta, valor in (
            ("Nombre", "=Ana"), ("Teléfono", "00123"),
            ("Email", datos["email"]), ("Dirección de envío", datos["direccion_envio"]),
            ("Estado", "finalizado"), ("Comentario", "Comentario"),
            ("Observaciones", "Revisado"), ("Mensaje final", "Entregado"),
            ("Ubicaciones", "Nave 1 / A / A1"),
        ):
            self.assertEqual(valor_para_etiqueta(hoja, etiqueta), valor)
        nombre = next(fila[1] for fila in hoja.iter_rows() if fila[0].value == "Nombre")
        self.assertEqual(nombre.data_type, "s")
        direccion = next(fila[1] for fila in hoja.iter_rows() if fila[0].value == "Dirección de envío")
        self.assertTrue(direccion.alignment.wrap_text)
        self.assertGreaterEqual(hoja.row_dimensions[direccion.row].height, 38)
        filas = [(fila[0].value, fila[3].value) for fila in hoja.iter_rows()]
        self.assertIn(("Cable - rojo [Codigo: 001]", 12), filas)
        self.assertIn(("Pieza", 2), filas)
        self.assertIn(("Material antiguo", None), filas)

    def test_ubicaciones_se_conservan_en_archivos_antiguos_y_nuevos(self):
        with tempfile.TemporaryDirectory() as directorio:
            ruta = os.path.join(directorio, "albaran_7.xlsx")
            libro = Workbook()
            libro.active.append(["nombre", "ubicaciones"])
            libro.active.append(["Ana", "Nave 1 / A1"])
            libro.save(ruta)
            self.assertEqual(leer_ubicaciones_excel(ruta), "Nave 1 / A1")

            abrir = open
            with patch("utils.excel.open", side_effect=lambda _, modo: abrir(ruta, modo), create=True):
                generar_excel({"ubicaciones": "Nave 2 / B1"}, 7)
            self.assertEqual(leer_ubicaciones_excel(ruta), "Nave 2 / B1")

    def test_descarga_usa_datos_actuales_y_ubicaciones_guardadas(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("""
            CREATE TABLE albaranes (
                id, nombre, empresa, telefono, email, direccion_envio, solicitado_por,
                materiales, comentario, envio_recogida, estado, observaciones,
                mensaje_final, fecha, foto_preparacion
            )
        """)
        hoy = datetime.now(ZoneInfo("Europe/Madrid")).date().isoformat()
        conn.execute(
            "INSERT INTO albaranes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (42, "Ana", "Empresa", "00123", "ana@example.test", "Calle 1", "Luis",
             "Cable - 3 unidades", "Comentario", "Vienen a buscar", "finalizado",
             "Revisado", "Entregado", hoy, None),
        )
        streamlit = MagicMock()
        streamlit.text_input.return_value = ""
        streamlit.selectbox.return_value = "todos"
        streamlit.button.return_value = False
        pagina = os.path.join(os.path.dirname(__file__), "..", "secciones", "03_Finalizados.py")

        with tempfile.TemporaryDirectory() as directorio:
            ruta = os.path.join(directorio, "albaran_42.xlsx")
            libro = Workbook()
            libro.active.append(["nombre", "estado", "ubicaciones"])
            libro.active.append(["Ana", "entrada", "Nave 1 / A1"])
            libro.save(ruta)
            with patch("utils.branding.mostrar_logo"), patch("utils.db.get_conn", return_value=conn), \
                    patch("utils.excel.load_workbook",
                          side_effect=lambda _, **kwargs: load_workbook(ruta, **kwargs)), \
                    patch("os.path.isfile", return_value=True), \
                    patch.dict(sys.modules, {"streamlit": streamlit}):
                runpy.run_path(pagina)

        descarga = streamlit.download_button.call_args.kwargs
        hoja = load_workbook(BytesIO(descarga["data"])).active
        self.assertEqual(valor_para_etiqueta(hoja, "Estado"), "finalizado")
        self.assertEqual(valor_para_etiqueta(hoja, "Observaciones"), "Revisado")
        self.assertEqual(valor_para_etiqueta(hoja, "Mensaje final"), "Entregado")
        self.assertEqual(valor_para_etiqueta(hoja, "Ubicaciones"), "Nave 1 / A1")

        streamlit.reset_mock()
        with patch("utils.branding.mostrar_logo"), patch("utils.db.get_conn", return_value=conn), \
                patch("os.path.isfile", return_value=False), \
                patch.dict(sys.modules, {"streamlit": streamlit}):
            runpy.run_path(pagina)
        contenido = streamlit.download_button.call_args.kwargs["data"]
        hoja = load_workbook(BytesIO(contenido)).active
        self.assertEqual(valor_para_etiqueta(hoja, "Estado"), "finalizado")
        self.assertIsNone(valor_para_etiqueta(hoja, "Ubicaciones"))


if __name__ == "__main__":
    unittest.main()
