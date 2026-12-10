import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from utils.almacen import (
    clave_material_pedido,
    corregir_sin_sitio,
    listar_sin_sitio,
    mover_stock,
    obtener_sin_sitio_materiales,
    obtener_ubicaciones_materiales,
    ubicar_sin_sitio,
)


class MoverStockTest(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.directorio.name, "almacen.db")
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE almacenes (id INTEGER PRIMARY KEY, nombre TEXT);
            INSERT INTO almacenes VALUES (1, 'Nave 1');
            CREATE TABLE almacen_secciones (id INTEGER PRIMARY KEY, almacen_id INTEGER, nombre TEXT, activa INTEGER);
            CREATE TABLE almacen_ubicaciones (
                id INTEGER PRIMARY KEY, seccion_id INTEGER, codigo TEXT,
                activa INTEGER, capacidad_palets INTEGER);
            CREATE TABLE almacen_stock (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ubicacion_id INTEGER, material TEXT,
                codigo_material TEXT, palets INTEGER, unidades_por_palet INTEGER,
                unidades_sueltas INTEGER, espacios_por_palet INTEGER, actualizado TEXT);
            CREATE TABLE almacen_movimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, tipo TEXT, ubicacion_id INTEGER,
                material TEXT, codigo_material TEXT, palets INTEGER, unidades_por_palet INTEGER,
                unidades_sueltas INTEGER, referencia TEXT, albaran_id INTEGER);
            CREATE TABLE almacen_sin_sitio (
                id INTEGER PRIMARY KEY AUTOINCREMENT, almacen_id INTEGER, material TEXT,
                codigo_material TEXT, palets INTEGER, unidades_por_palet INTEGER,
                unidades_sueltas INTEGER, espacios_por_palet INTEGER, origen TEXT, actualizado TEXT);
            INSERT INTO almacen_secciones VALUES (1, 1, 'A', 1);
            INSERT INTO almacen_ubicaciones VALUES (1, 1, 'A-1', 1, 2), (2, 1, 'A-2', 1, 2);
            INSERT INTO almacen_stock VALUES (1, 1, 'Mat', 'X', 2, 10, 0, 1, '');
        """)
        conn.commit()
        conn.close()
        self.patch = patch(
            "utils.almacen.get_conn", side_effect=lambda: sqlite3.connect(self.db_path)
        )
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.directorio.cleanup()

    def _ubicacion_del_stock(self):
        conn = sqlite3.connect(self.db_path)
        try:
            return [f[0] for f in conn.execute("SELECT ubicacion_id FROM almacen_stock")]
        finally:
            conn.close()

    def test_mover_a_otra_ubicacion(self):
        self.assertEqual(mover_stock(1, [1, 2], 1), "A-2")
        self.assertEqual(self._ubicacion_del_stock(), [2])

    def test_dejar_sin_sitio_y_volver_a_ubicar(self):
        self.assertIsNone(mover_stock(1, [], 1))
        self.assertEqual(self._ubicacion_del_stock(), [])
        pendiente = listar_sin_sitio(1)
        self.assertEqual(len(pendiente), 1)
        self.assertEqual(ubicar_sin_sitio(pendiente[0][0], [2], 1), "A-2")
        self.assertEqual(listar_sin_sitio(1), [])
        self.assertEqual(self._ubicacion_del_stock(), [2])

    def test_corregir_material_sin_sitio_antes_de_ubicarlo(self):
        mover_stock(1, [], 1)
        pendiente = listar_sin_sitio(1)[0]
        corregir_sin_sitio(pendiente[0], 1, 1, 10, 3, 1)
        self.assertEqual(listar_sin_sitio(1)[0][3:6], (1, 10, 3))
        ubicar_sin_sitio(pendiente[0], [2], 1)
        conn = sqlite3.connect(self.db_path)
        try:
            fila = conn.execute(
                "SELECT id, palets, unidades_sueltas FROM almacen_stock"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(fila[1:], (1, 3))
        mover_stock(fila[0], [], 1)
        corregir_sin_sitio(listar_sin_sitio(1)[0][0], 1, 0, 10, 0, 1)
        self.assertEqual(listar_sin_sitio(1), [])

    def test_llevar_parte_del_material_a_sin_sitio(self):
        mover_stock(1, [], 1, 1, 0)
        conn = sqlite3.connect(self.db_path)
        try:
            restante = conn.execute("SELECT palets FROM almacen_stock").fetchone()
        finally:
            conn.close()
        self.assertEqual(restante, (1,))
        self.assertEqual(listar_sin_sitio(1)[0][3:6], (1, 10, 0))
        with self.assertRaises(ValueError):
            mover_stock(1, [], 1, 5, 0)

    def test_sin_capacidad_no_pierde_el_material(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE almacen_ubicaciones SET capacidad_palets=1 WHERE id=2")
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            mover_stock(1, [2], 1)
        self.assertEqual(self._ubicacion_del_stock(), [1])
    def test_albaran_usa_la_nueva_posicion_y_avisa_si_esta_sin_sitio(self):
        pedido = [{"material": "Mat", "codigo_material": "X", "unidades": 5}]
        clave = clave_material_pedido(pedido[0])
        mover_stock(1, [2], 1)
        ubicaciones = obtener_ubicaciones_materiales(pedido)[clave]
        self.assertEqual([fila["ubicacion"] for fila in ubicaciones], ["A-2"])

        mover_stock(2, [], 1)
        self.assertEqual(obtener_ubicaciones_materiales(pedido)[clave], [])
        sin_sitio = obtener_sin_sitio_materiales(pedido)[clave]
        self.assertEqual([fila["unidades"] for fila in sin_sitio], [20])


if __name__ == "__main__":
    unittest.main()
