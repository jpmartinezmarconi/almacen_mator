import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from unittest.mock import patch

from utils.ventas import (
    calcular_kpis,
    calcular_rango_fechas,
    crear_excel_ventas,
    crear_resumen_ventas,
    grafica_barras,
    grafica_barras_apiladas,
    grafica_barras_horizontales,
    grafica_linea,
    listar_equipos_con_salidas,
    obtener_salidas_almacen,
    top_clientes,
    ventas_diarias,
    ventas_mensuales,
    ventas_por_familia,
)


class VentasTest(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.addCleanup(self.directorio.cleanup)
        self.db_path = os.path.join(self.directorio.name, "ventas.db")
        with closing(sqlite3.connect(self.db_path)) as connection, connection:
            connection.executescript(
                """
                CREATE TABLE almacenes (id INTEGER PRIMARY KEY, nombre TEXT);
                CREATE TABLE almacen_secciones (
                    id INTEGER PRIMARY KEY, almacen_id INTEGER, nombre TEXT
                );
                CREATE TABLE almacen_ubicaciones (
                    id INTEGER PRIMARY KEY, seccion_id INTEGER, codigo TEXT
                );
                CREATE TABLE albaranes (
                    id INTEGER PRIMARY KEY, nombre TEXT, empresa TEXT, estado TEXT,
                    telefono TEXT, email TEXT, direccion_envio TEXT
                );
                CREATE TABLE almacen_movimientos (
                    id INTEGER PRIMARY KEY, fecha TEXT, tipo TEXT, ubicacion_id INTEGER,
                    material TEXT, codigo_material TEXT, palets INTEGER,
                    unidades_por_palet INTEGER, unidades_sueltas INTEGER,
                    referencia TEXT, albaran_id INTEGER
                );
                INSERT INTO almacenes VALUES (1, 'Nave 1');
                INSERT INTO almacen_secciones VALUES (1, 1, 'Sección A');
                INSERT INTO almacen_ubicaciones VALUES (1, 1, 'A-01');
                INSERT INTO albaranes VALUES
                    (1, 'Pedido procesado', 'Empresa A', 'procesando', '600123123', 'a@example.com', 'Calle 1'),
                    (2, 'Pedido cancelado', 'Empresa B', 'cancelado', '', '', ''),
                    (3, 'Pedido pendiente', 'Empresa C', 'entrada', '', '', ''),
                    (4, 'Pedido finalizado', 'Empresa D', 'finalizado', '', '', '');
                INSERT INTO almacen_movimientos VALUES
                    (1, '2026-03-01 08:00:00', 'salida', 1, 'Equipo A', 'A1', 1, 10, 2, 'Pedido 1', 1),
                    (2, '2026-03-02 08:00:00', 'salida', 1, 'Equipo B', 'B1', 0, 1, 1, 'Pedido 2', 2),
                    (3, '2026-03-03 08:00:00', 'salida', 1, 'Equipo C', 'C1', 0, 1, 1, 'Pedido 3', 3),
                    (4, '2026-03-04 08:00:00', 'salida', 1, 'Equipo D', 'D1', 0, 1, 3, 'Salida manual', NULL),
                    (5, '2026-03-05 08:00:00', 'salida', 1, 'Equipo A', 'A1', 0, 1, 5, 'Pedido 4', 4),
                    (6, '2026-03-01 09:00:00', 'entrada', 1, 'Equipo A', 'A1', 0, 1, 5, 'Devolución', 1);
                """
            )
        self.get_conn_patch = patch(
            "utils.ventas.get_conn",
            side_effect=lambda: sqlite3.connect(self.db_path),
        )
        self.get_conn_patch.start()
        self.addCleanup(self.get_conn_patch.stop)

    def test_solo_incluye_salidas_procesadas_en_el_rango_inclusivo(self):
        detalle = obtener_salidas_almacen(date(2026, 3, 1), date(2026, 3, 4))

        self.assertEqual(detalle["ID movimiento"].tolist(), [1, 4])
        self.assertEqual(detalle["Unidades"].tolist(), [12, 3])
        self.assertEqual(detalle["Equipo"].tolist(), ["Equipo A", "Equipo D"])
        self.assertEqual(detalle.loc[0, "Teléfono"], "600123123")

    def test_calcula_periodos_y_rango_personalizado(self):
        self.assertEqual(
            calcular_rango_fechas("Mes", referencia=date(2024, 2, 15)),
            (date(2024, 2, 1), date(2024, 2, 29)),
        )
        self.assertEqual(
            calcular_rango_fechas("Semana", referencia=date(2026, 12, 2)),
            (date(2026, 11, 30), date(2026, 12, 6)),
        )
        self.assertEqual(
            calcular_rango_fechas(
                "Trimestre", referencia=date(2026, 12, 2), trimestre=2
            ),
            (date(2026, 4, 1), date(2026, 6, 30)),
        )
        self.assertEqual(
            calcular_rango_fechas("Año", referencia=date(2026, 12, 2)),
            (date(2026, 1, 1), date(2026, 12, 31)),
        )
        self.assertEqual(
            calcular_rango_fechas(
                "Rango personalizado",
                fecha_inicio=date(2026, 12, 1),
                fecha_fin=date(2026, 12, 8),
            ),
            (date(2026, 12, 1), date(2026, 12, 8)),
        )
        with self.assertRaises(ValueError):
            calcular_rango_fechas(
                "Rango personalizado",
                fecha_inicio=date(2026, 12, 8),
                fecha_fin=date(2026, 12, 1),
            )

    def test_exporta_excel_con_detalle_y_resumen_y_grafica_svg(self):
        detalle = obtener_salidas_almacen(date(2026, 3, 1), date(2026, 3, 31))
        resumen = crear_resumen_ventas(detalle)

        archivo_excel = crear_excel_ventas(detalle, resumen)

        self.assertTrue(archivo_excel.startswith(b"PK"))
        self.assertEqual(int(resumen["Unidades"].sum()), 20)

    def test_calcula_kpis_y_graficas_del_dashboard(self):
        detalle = obtener_salidas_almacen(date(2026, 2, 1), date(2026, 3, 31))
        hoy = date(2026, 3, 5)

        kpis = calcular_kpis(detalle, hoy)
        self.assertEqual(kpis["hoy"], 5)
        self.assertEqual(kpis["mes"], 20)
        self.assertEqual(kpis["mes_anterior"], 0)
        self.assertIsNone(kpis["variacion"])
        self.assertEqual(kpis["pedidos"], 2)

        etiquetas, valores = ventas_diarias(detalle, hoy)
        self.assertEqual((len(etiquetas), valores[-1], sum(valores)), (30, 5, 20))
        etiquetas, valores = ventas_mensuales(detalle, hoy)
        self.assertEqual((etiquetas[-1], valores[-1]), ("03/2026", 20))
        etiquetas, series = ventas_por_familia(detalle, hoy)
        self.assertEqual(sum(series["EQUIPO"]), 20)
        self.assertEqual(
            top_clientes(detalle),
            (["Empresa A", "Empresa D", "Sin cliente"], [12, 5, 3]),
        )

        for svg in (
            grafica_linea(*ventas_diarias(detalle, hoy), "Línea"),
            grafica_barras(*ventas_mensuales(detalle, hoy), "Barras"),
            grafica_barras_horizontales(*top_clientes(detalle), "Clientes"),
            grafica_barras_apiladas(etiquetas, series, "Familias"),
        ):
            self.assertTrue(svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"'))
            self.assertTrue(svg.endswith("</svg>"))

    def test_filtra_por_equipo_y_lista_equipos_con_salidas(self):
        historial = obtener_salidas_almacen(date(2000, 1, 1), date(2026, 12, 31), equipo="Equipo A")

        self.assertEqual(set(historial["Equipo"]), {"Equipo A"})
        self.assertEqual(int(historial["Unidades"].sum()), 17)
        self.assertEqual(
            listar_equipos_con_salidas(), ["Equipo A", "Equipo D"]
        )

    def test_permite_descargar_excel_sin_salidas_en_el_periodo(self):
        detalle = obtener_salidas_almacen(date(2025, 3, 1), date(2025, 3, 31))
        resumen = crear_resumen_ventas(detalle)

        self.assertTrue(detalle.empty)
        self.assertTrue(crear_excel_ventas(detalle, resumen).startswith(b"PK"))


if __name__ == "__main__":
    unittest.main()
