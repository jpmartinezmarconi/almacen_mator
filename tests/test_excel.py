import os
import runpy
import sqlite3
import sys
import tempfile
import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

from openpyxl import load_workbook

from utils.excel import excel_albaran, generar_excel


class ExcelAlbaranTest(unittest.TestCase):
    def test_albaran_con_materiales_y_datos_actualizados(self):
        datos = {
            "fecha": "2026-12-10",
            "nombre": "Ana",
            "empresa": "Empresa",
            "solicitado_por": "Luis",
            "estado": "finalizado",
            "envio_recogida": "Vienen a buscar",
            "numero_serie": "001234",
            "materiales": "Cable - rojo - 12 unidades\nPieza - 2 unidades\nMaterial antiguo",
            "comentario": "Primera línea\nSegunda línea",
            "observaciones": "Preparado y revisado",
        }

        hoja = load_workbook(BytesIO(excel_albaran(datos, 42))).active

        self.assertEqual(hoja["A1"].value, "Albarán #42")
        self.assertEqual(hoja["B7"].value, "finalizado")
        self.assertEqual(hoja["B9"].value, "001234")
        self.assertEqual((hoja["A12"].value, hoja["D12"].value), ("Cable - rojo", 12))
        self.assertEqual((hoja["A13"].value, hoja["D13"].value), ("Pieza", 2))
        self.assertEqual((hoja["A14"].value, hoja["D14"].value), ("Material antiguo", None))
        self.assertEqual(hoja["B16"].value, datos["comentario"])
        self.assertEqual(hoja["B17"].value, datos["observaciones"])
        self.assertTrue(hoja["B16"].alignment.wrap_text)
        self.assertGreaterEqual(hoja.row_dimensions[16].height, 38)
        self.assertGreater(hoja.column_dimensions["A"].width, 15)

    def test_textos_largos_y_valores_que_parecen_formulas(self):
        datos = {
            "nombre": "=1+1",
            "materiales": "=SUM(1,2) - 1 unidades",
            "observaciones": "Observación extensa " * 20,
        }
        hoja = load_workbook(BytesIO(excel_albaran(datos, 1))).active

        self.assertEqual(hoja["B4"].value, "=1+1")
        self.assertEqual(hoja["B4"].data_type, "s")
        self.assertEqual(hoja["A12"].value, "=SUM(1,2)")
        self.assertEqual(hoja["A12"].data_type, "s")
        self.assertGreater(hoja.row_dimensions[15].height, 22)

    def test_generar_excel_guarda_el_mismo_formato(self):
        with tempfile.TemporaryDirectory() as directorio:
            ruta = os.path.join(directorio, "albaran_7.xlsx")
            abrir = open
            with patch("utils.excel.open", side_effect=lambda _, modo: abrir(ruta, modo), create=True):
                self.assertEqual(generar_excel({"nombre": "Ana"}, 7), "data/albaran_7.xlsx")
            hoja = load_workbook(ruta).active
            self.assertEqual(hoja["A1"].value, "Albarán #7")
            self.assertEqual(hoja["B4"].value, "Ana")

    def test_descargas_utilizan_datos_actuales_sin_archivo_guardado(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute("""
            CREATE TABLE albaranes (
                id, nombre, empresa, solicitado_por, materiales, comentario,
                envio_recogida, estado, observaciones, mensaje_final, fecha,
                foto_preparacion, numero_serie
            )
        """)
        conn.execute(
            "INSERT INTO albaranes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (42, "Ana", "Empresa", "Luis", "Cable - 3 unidades", "Comentario",
             "Vienen a buscar", "finalizado", "Revisado", "", "2026-12-10", None, "00123"),
        )
        streamlit = MagicMock()
        streamlit.text_input.return_value = ""
        streamlit.selectbox.return_value = "todos"
        streamlit.button.return_value = False
        pagina = os.path.join(os.path.dirname(__file__), "..", "pages", "03_Finalizados.py")

        with patch("utils.auth.require_login"), patch("utils.branding.mostrar_logo"), \
                patch("utils.db.get_conn", return_value=conn), \
                patch.dict(sys.modules, {"streamlit": streamlit}):
            runpy.run_path(pagina)

        descargas = {llamada.kwargs["key"]: llamada.kwargs["data"]
                     for llamada in streamlit.download_button.call_args_list}
        self.assertEqual(set(descargas), {"descargar_excel_42", "descargar_archivo_albaran_42.xlsx"})
        for contenido in descargas.values():
            hoja = load_workbook(BytesIO(contenido)).active
            self.assertEqual(hoja["B7"].value, "finalizado")
            self.assertEqual(hoja["B9"].value, "00123")
            self.assertEqual(hoja["B15"].value, "Revisado")


if __name__ == "__main__":
    unittest.main()
