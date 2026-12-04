import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from utils.almacen import (
    OCUPACION_POR_STOCK_SQL,
    SECCIONES_SPOTCOOLER,
    ajustar_stock,
    analizar_materiales_albaran,
    buscar_stock_materiales,
    cancelar_albaran,
    listar_almacenes,
    listar_stock_ubicaciones,
    migrar_ubicaciones_estanteria,
    obtener_ubicaciones_materiales,
    procesar_albaran,
    registrar_movimiento,
    guardar_seccion,
    resumen_almacen,
    transferir_material,
)
from utils.db import _init_sqlite
from utils.inventario_exportacion import preparar_inventario


@contextmanager
def conectar_db(ruta):
    conn = sqlite3.connect(ruta)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class ProcesarAlbaranPrioridadNaveTest(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.directorio.name, "almacen.db")
        self._crear_esquema()
        self.get_conn_patch = patch(
            "utils.almacen.get_conn",
            side_effect=lambda: sqlite3.connect(self.db_path),
        )
        self.get_conn_patch.start()

    def tearDown(self):
        self.get_conn_patch.stop()
        self.directorio.cleanup()

    def _crear_esquema(self):
        with conectar_db(self.db_path) as conn:
            conn.executescript("""
                CREATE TABLE almacenes (id INTEGER PRIMARY KEY, nombre TEXT);
                CREATE TABLE almacen_secciones (
                    id INTEGER PRIMARY KEY,
                    almacen_id INTEGER,
                    nombre TEXT,
                    activa INTEGER
                );
                CREATE TABLE almacen_ubicaciones (
                    id INTEGER PRIMARY KEY,
                    seccion_id INTEGER,
                    codigo TEXT,
                    activa INTEGER,
                    capacidad_palets INTEGER DEFAULT 10
                );
                CREATE TABLE almacen_stock (
                    id INTEGER PRIMARY KEY,
                    ubicacion_id INTEGER,
                    material TEXT,
                    codigo_material TEXT,
                    palets INTEGER,
                    unidades_por_palet INTEGER,
                    unidades_sueltas INTEGER,
                    espacios_por_palet INTEGER NOT NULL DEFAULT 1,
                    actualizado TEXT
                );
                CREATE TABLE almacen_movimientos (
                    id INTEGER PRIMARY KEY,
                    fecha TEXT,
                    tipo TEXT,
                    ubicacion_id INTEGER,
                    material TEXT,
                    codigo_material TEXT,
                    palets INTEGER,
                    unidades_por_palet INTEGER,
                    unidades_sueltas INTEGER,
                    referencia TEXT,
                    albaran_id INTEGER,
                    espacios_por_palet INTEGER
                );
                CREATE TABLE albaranes (
                    id INTEGER PRIMARY KEY,
                    materiales TEXT,
                    estado TEXT,
                    observaciones TEXT,
                    mensaje_final TEXT,
                    foto_preparacion TEXT,
                    numero_serie TEXT,
                    procesado_en TEXT
                );
            """)
            conn.executemany(
                "INSERT INTO almacenes (id, nombre) VALUES (?, ?)",
                [(1, "Nave 2"), (2, "Nave 1")],
            )
            conn.executemany(
                "INSERT INTO almacen_secciones (id, almacen_id, nombre, activa) "
                "VALUES (?, ?, ?, 1)",
                [(1, 1, "Sección N2"), (2, 2, "Sección N1")],
            )
            conn.executemany(
                "INSERT INTO almacen_ubicaciones (id, seccion_id, codigo, activa) "
                "VALUES (?, ?, ?, 1)",
                [(1, 1, "N2-A1"), (2, 2, "N1-A1")],
            )
            conn.execute(
                "INSERT INTO albaranes "
                "(id, materiales, estado) VALUES (1, 'Material A - 4 unidades', 'entrada')"
            )

    def _guardar_stock(self, ubicacion_id, unidades, codigo="", espacios=1):
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "INSERT INTO almacen_stock "
                "(ubicacion_id, material, codigo_material, palets, "
                "unidades_por_palet, unidades_sueltas, espacios_por_palet, actualizado) "
                "VALUES (?, 'Material A', ?, 0, 10, ?, ?, '2026-10-05')",
                (ubicacion_id, codigo, unidades, espacios),
            )

    def test_cancelar_pendiente_exige_comentario_y_conserva_el_motivo(self):
        with self.assertRaisesRegex(ValueError, "comentario"):
            cancelar_albaran(1, "  ")
        with conectar_db(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM albaranes").fetchone()[0], "entrada")

        cancelar_albaran(1, "  Pedido incorrecto  ")
        with conectar_db(self.db_path) as conn:
            self.assertEqual(
                conn.execute("SELECT estado, mensaje_final FROM albaranes").fetchone(),
                ("cancelado", "Motivo de cancelación: Pedido incorrecto"),
            )
        with self.assertRaisesRegex(ValueError, "ya no"):
            cancelar_albaran(1, "Otro motivo")

    def test_procesar_albaran_sin_foto(self):
        procesar_albaran(1, "", None, "")

        with conectar_db(self.db_path) as conn:
            self.assertEqual(
                conn.execute("SELECT estado, foto_preparacion FROM albaranes").fetchone(),
                ("procesando", None),
            )

    def test_cancelar_procesado_devuelve_solo_descuentos_y_conserva_espacios(self):
        self._guardar_stock(1, 5)
        self._guardar_stock(2, 3, espacios=0)
        procesar_albaran(1, "", "", "")
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "INSERT INTO almacen_movimientos "
                "(fecha, tipo, ubicacion_id, material, codigo_material, palets, "
                "unidades_por_palet, unidades_sueltas, referencia, albaran_id) "
                "VALUES ('2026', 'salida', 1, 'Otro', '', 0, 1, 1, 'Manual', 1)"
            )
        cancelar_albaran(1, "Pedido incorrecto")
        with conectar_db(self.db_path) as conn:
            stock = conn.execute(
                "SELECT ubicacion_id, palets * unidades_por_palet + unidades_sueltas, "
                "espacios_por_palet FROM almacen_stock ORDER BY ubicacion_id"
            ).fetchall()
            devoluciones = conn.execute(
                "SELECT ubicacion_id, palets * unidades_por_palet + unidades_sueltas "
                "FROM almacen_movimientos WHERE tipo='entrada' ORDER BY ubicacion_id"
            ).fetchall()
        self.assertEqual(stock, [(1, 5, 1), (2, 3, 0)])
        self.assertEqual(devoluciones, [(1, 1), (2, 3)])
        with self.assertRaisesRegex(ValueError, "ya no"):
            cancelar_albaran(1, "Duplicado")

    def test_cancelacion_sin_capacidad_revierte_todo(self):
        self._guardar_stock(1, 5)
        self._guardar_stock(2, 3)
        procesar_albaran(1, "", "", "")
        with conectar_db(self.db_path) as conn:
            conn.execute("UPDATE almacen_ubicaciones SET capacidad_palets=0 WHERE id=2")
        with self.assertRaisesRegex(ValueError, "capacidad"):
            cancelar_albaran(1, "Pedido incorrecto")
        with conectar_db(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM albaranes").fetchone()[0], "procesando")
            self.assertEqual(
                conn.execute("SELECT ubicacion_id, unidades_sueltas FROM almacen_stock").fetchall(),
                [(1, 4)],
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM almacen_movimientos WHERE tipo='entrada'").fetchone()[0],
                0,
            )

    def test_cancelacion_movimiento_antiguo_sin_metadatos_no_inventa_espacios(self):
        self._guardar_stock(2, 4)
        procesar_albaran(1, "", "", "")
        with conectar_db(self.db_path) as conn:
            conn.execute("UPDATE almacen_movimientos SET espacios_por_palet=NULL")
        with self.assertRaisesRegex(ValueError, "movimiento antiguo"):
            cancelar_albaran(1, "Pedido incorrecto")
        with conectar_db(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM albaranes").fetchone()[0], "procesando")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM almacen_stock").fetchone()[0], 0)

    def test_resumen_almacen_excluye_las_16_secciones_spotcooler(self):
        nombres_spotcooler = (
            "SP1 A", "SP1 B", "SP1 C", "SP1D",
            "SP2A", "SP2B", "SP2C", "SP2D",
            "SP3A", "SP3B", "SP3C", "SP3D",
            "SP4A", "SP4B", "SP4C", "SP4D",
        )
        self.assertEqual(len(SECCIONES_SPOTCOOLER), 16)

        with conectar_db(self.db_path) as conn:
            for indice, nombre in enumerate(nombres_spotcooler, start=3):
                conn.execute(
                    "INSERT INTO almacen_secciones "
                    "(id, almacen_id, nombre, activa) VALUES (?, 1, ?, 1)",
                    (indice, nombre),
                )
                conn.execute(
                    "INSERT INTO almacen_ubicaciones "
                    "(id, seccion_id, codigo, activa, capacidad_palets) "
                    "VALUES (?, ?, ?, 1, 1)",
                    (indice, indice, f"SPOT-{indice}"),
                )
                conn.execute(
                    "INSERT INTO almacen_stock "
                    "(ubicacion_id, material, palets, unidades_por_palet, "
                    "unidades_sueltas, actualizado) "
                    "VALUES (?, ?, 1, 1, 0, '2026-10-20')",
                    (indice, f"Material {nombre}"),
                )
            conn.execute(
                "INSERT INTO almacen_secciones "
                "(id, almacen_id, nombre, activa) VALUES (19, 1, 'Zona normal', 1)"
            )
            conn.execute(
                "INSERT INTO almacen_ubicaciones "
                "(id, seccion_id, codigo, activa, capacidad_palets) "
                "VALUES (19, 19, 'NORMAL-1', 1, 3)"
            )
            conn.execute(
                "INSERT INTO almacen_stock "
                "(ubicacion_id, material, palets, unidades_por_palet, "
                "unidades_sueltas, actualizado) "
                "VALUES (19, 'Material normal', 1, 1, 0, '2026-10-20')"
            )

        resumen_completo = resumen_almacen(1)
        resumen_sin_spotcoolers = resumen_almacen(1, SECCIONES_SPOTCOOLER)

        self.assertEqual(resumen_completo, (29, 17))
        self.assertEqual(resumen_sin_spotcoolers, (13, 1))

    def test_descuenta_nave_1_antes_que_nave_2_aunque_tenga_mayor_id(self):
        self._guardar_stock(1, 5)
        self._guardar_stock(2, 3)

        ubicaciones = obtener_ubicaciones_materiales(["Material A"])[
            ("material a", "")
        ]
        resultado = procesar_albaran(1, "", "", "")

        self.assertEqual([fila["nave"] for fila in ubicaciones], ["Nave 1", "Nave 2"])
        self.assertEqual(
            [(fila["nave"], fila["unidades"]) for fila in resultado["descuentos"]],
            [("Nave 1", 3), ("Nave 2", 1)],
        )
        with conectar_db(self.db_path) as conn:
            stock_restante = conn.execute(
                "SELECT a.nombre, s.unidades_sueltas "
                "FROM almacen_stock s "
                "JOIN almacen_ubicaciones u ON u.id=s.ubicacion_id "
                "JOIN almacen_secciones sec ON sec.id=u.seccion_id "
                "JOIN almacenes a ON a.id=sec.almacen_id "
                "ORDER BY a.id"
            ).fetchall()
        self.assertEqual(stock_restante, [("Nave 2", 4)])

    def test_descuenta_de_nave_2_si_es_donde_unicamente_hay_stock(self):
        self._guardar_stock(1, 5)

        resultado = procesar_albaran(1, "", "", "")

        self.assertEqual(
            [(fila["nave"], fila["unidades"]) for fila in resultado["descuentos"]],
            [("Nave 2", 4)],
        )
        self.assertEqual(resultado["faltantes"], [])

    def test_busca_y_descuenta_por_codigo_de_material(self):
        self._guardar_stock(2, 7, "SKU-A")
        self._guardar_stock(2, 9, "SKU-B")
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "UPDATE albaranes SET materiales=? WHERE id=1",
                ("Material A [Codigo: SKU-B] - 4 unidades",),
            )

        pedido = analizar_materiales_albaran(
            "Material A [Codigo: SKU-B] - 4 unidades"
        )
        ubicaciones = obtener_ubicaciones_materiales(pedido)
        resultado = procesar_albaran(1, "", "", "")

        self.assertEqual(pedido[0]["codigo_material"], "SKU-B")
        self.assertEqual(
            [fila["codigo_material"] for fila in ubicaciones[("material a", "sku-b")]],
            ["SKU-B"],
        )
        self.assertEqual(
            [(fila["nave"], fila["unidades"]) for fila in resultado["descuentos"]],
            [("Nave 1", 4)],
        )
        with conectar_db(self.db_path) as conn:
            cantidades = conn.execute(
                "SELECT codigo_material, unidades_sueltas FROM almacen_stock "
                "ORDER BY codigo_material"
            ).fetchall()
        self.assertEqual(cantidades, [("SKU-A", 7), ("SKU-B", 5)])

    def test_busqueda_global_encuentra_fragmentos_de_nombre_y_codigo(self):
        self._guardar_stock(2, 7, "SKU-ABC-123")

        resultados_nombre = buscar_stock_materiales("terial a")
        resultados_codigo = buscar_stock_materiales("abc-12")

        self.assertEqual(len(resultados_nombre), 1)
        self.assertEqual(len(resultados_codigo), 1)
        self.assertEqual(resultados_codigo[0][4], "SKU-ABC-123")
        self.assertEqual(resultados_codigo[0][1], "Sección N1")
        self.assertEqual(resultados_codigo[0][5] * resultados_codigo[0][6] + resultados_codigo[0][7], 7)

    def test_inventario_exportado_usa_stock_activo_de_ambas_naves(self):
        self._guardar_stock(1, 5, "SKU-A")
        self._guardar_stock(2, 7, "SKU-A", espacios=0)
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "INSERT INTO almacen_ubicaciones (id, seccion_id, codigo, activa) "
                "VALUES (3, 1, 'INACTIVA', 0)"
            )
        self._guardar_stock(3, 100, "SKU-A")

        resumen, detalle = preparar_inventario(
            listar_almacenes(), listar_stock_ubicaciones
        )

        self.assertEqual(resumen, [("Material A", "SKU-A", 12)])
        self.assertEqual({fila[0] for fila in detalle}, {"Nave 1", "Nave 2"})
        self.assertNotIn("INACTIVA", [fila[2] for fila in detalle])
        self.assertEqual(next(fila[-1] for fila in detalle if fila[0] == "Nave 1"), 0)

    def test_entrada_valora_un_palet_como_tres_espacios(self):
        registrar_movimiento(
            "entrada",
            2,
            "Material grande",
            "SKU-L",
            1,
            10,
            0,
            espacios_por_palet=3,
        )

        with conectar_db(self.db_path) as conn:
            fila = conn.execute(
                "SELECT palets, espacios_por_palet FROM almacen_stock"
            ).fetchone()
            ocupacion = conn.execute(
                "SELECT " + OCUPACION_POR_STOCK_SQL.format(alias="s")
                + " FROM almacen_stock s"
            ).fetchone()[0]
        self.assertEqual(fila, (1, 3))
        self.assertEqual(ocupacion, 3)

    def test_migracion_estanteria_reparte_stock_en_niveles_de_dos_palets(self):
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "ALTER TABLE almacen_secciones ADD COLUMN filas INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_secciones ADD COLUMN columnas INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_secciones ADD COLUMN capacidad_palets INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN fila INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN almacen_id INTEGER DEFAULT 2"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN columna INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN alto_m REAL DEFAULT 2.5"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN ancho_m REAL DEFAULT 1.2"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN fondo_m REAL DEFAULT 1.2"
            )
            conn.execute(
                "INSERT INTO almacen_secciones "
                "(id, almacen_id, nombre, activa, capacidad_palets) "
                "VALUES (3, 2, 'EST A', 1, 8)"
            )
            conn.execute(
                "INSERT INTO almacen_ubicaciones "
                "(id, seccion_id, codigo, activa, capacidad_palets) "
                "VALUES (3, 3, 'EST-A-R01-C01', 1, 8)"
            )
            conn.execute(
                "INSERT INTO almacen_stock "
                "(ubicacion_id, material, codigo_material, palets, "
                "unidades_por_palet, unidades_sueltas, espacios_por_palet, actualizado) "
                "VALUES (3, 'Material A', 'SKU-A', 3, 10, 2, 1, '2026-10-14')"
            )

        migrar_ubicaciones_estanteria()

        with conectar_db(self.db_path) as conn:
            ubicaciones = conn.execute(
                "SELECT codigo, capacidad_palets, activa FROM almacen_ubicaciones "
                "WHERE seccion_id=3 AND activa=1 ORDER BY fila"
            ).fetchall()
            ubicacion_antigua = conn.execute(
                "SELECT codigo, activa FROM almacen_ubicaciones "
                "WHERE id=3"
            ).fetchone()
            stock = conn.execute(
                "SELECT u.codigo, s.palets, s.unidades_sueltas "
                "FROM almacen_stock s JOIN almacen_ubicaciones u ON u.id=s.ubicacion_id "
                "WHERE u.seccion_id=3 AND u.activa=1 ORDER BY u.fila"
            ).fetchall()

        self.assertEqual(
            ubicaciones,
            [
                ("EST A1", 2, 1),
                ("EST A2", 2, 1),
                ("EST A3", 2, 1),
                ("EST A4", 2, 1),
            ],
        )
        self.assertEqual(ubicacion_antigua, ("EST-A-R01-C01", 0))
        self.assertEqual(stock, [("EST A1", 2, 0), ("EST A2", 1, 2)])
        migrar_ubicaciones_estanteria()

    def test_migracion_fija_en_dos_palets_la_capacidad_de_cada_nivel(self):
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "ALTER TABLE almacen_secciones ADD COLUMN filas INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_secciones ADD COLUMN columnas INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_secciones ADD COLUMN capacidad_palets INTEGER DEFAULT 8"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN almacen_id INTEGER DEFAULT 2"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN fila INTEGER DEFAULT 1"
            )
            conn.execute(
                "ALTER TABLE almacen_ubicaciones ADD COLUMN columna INTEGER DEFAULT 1"
            )
            conn.execute(
                "INSERT INTO almacen_secciones "
                "(id, almacen_id, nombre, activa, capacidad_palets) "
                "VALUES (3, 2, 'EST A1', 1, 8)"
            )
            conn.execute(
                "INSERT INTO almacen_ubicaciones "
                "(id, seccion_id, almacen_id, codigo, activa, capacidad_palets) "
                "VALUES (3, 3, 2, 'EST-A1-R01-C01', 1, 8)"
            )
            conn.execute(
                "INSERT INTO almacen_stock "
                "(ubicacion_id, material, codigo_material, palets, "
                "unidades_por_palet, unidades_sueltas, espacios_por_palet, actualizado) "
                "VALUES (3, 'Material A', 'SKU-A', 1, 1, 1, 1, '2026-10-14')"
            )

        migrar_ubicaciones_estanteria()

        with conectar_db(self.db_path) as conn:
            seccion = conn.execute(
                "SELECT filas, columnas, capacidad_palets "
                "FROM almacen_secciones WHERE id=3"
            ).fetchone()
            ubicacion = conn.execute(
                "SELECT capacidad_palets FROM almacen_ubicaciones WHERE id=3"
            ).fetchone()
        self.assertEqual(seccion, (1, 1, 2))
        self.assertEqual(ubicacion, (2,))

    def test_unidades_en_estanteria_pueden_ocupar_cero_espacios_de_palet(self):
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "UPDATE almacen_ubicaciones SET capacidad_palets=0 WHERE id=2"
            )

        registrar_movimiento(
            "entrada",
            2,
            "Caja pequeña",
            "SKU-C",
            0,
            1,
            25,
            espacios_por_palet=0,
        )

        with conectar_db(self.db_path) as conn:
            fila = conn.execute(
                "SELECT palets, unidades_sueltas, espacios_por_palet "
                "FROM almacen_stock WHERE ubicacion_id=2"
            ).fetchone()
            ocupacion = conn.execute(
                "SELECT " + OCUPACION_POR_STOCK_SQL.format(alias="s")
                + " FROM almacen_stock s WHERE s.ubicacion_id=2"
            ).fetchone()[0]
        self.assertEqual(fila, (0, 25, 0))
        self.assertEqual(ocupacion, 0)

    def test_entrada_cambia_existencias_sueltas_a_cero_espacios_de_palet(self):
        self._guardar_stock(2, 10)

        registrar_movimiento(
            "entrada",
            2,
            "Material A",
            "",
            0,
            1,
            10,
            espacios_por_palet=0,
        )

        with conectar_db(self.db_path) as conn:
            fila = conn.execute(
                "SELECT palets, unidades_sueltas, espacios_por_palet "
                "FROM almacen_stock WHERE ubicacion_id=2"
            ).fetchone()
            ocupacion = conn.execute(
                "SELECT " + OCUPACION_POR_STOCK_SQL.format(alias="s")
                + " FROM almacen_stock s WHERE s.ubicacion_id=2"
            ).fetchone()[0]
        self.assertEqual(fila, (0, 20, 0))
        self.assertEqual(ocupacion, 0)

    def test_no_mezcla_palets_con_unidades_sin_ocupacion_en_la_misma_existencia(self):
        self._guardar_stock(2, 10)
        with conectar_db(self.db_path) as conn:
            conn.execute(
                "UPDATE almacen_stock SET palets=1, unidades_sueltas=0 "
                "WHERE ubicacion_id=2"
            )

        with self.assertRaisesRegex(ValueError, "ya tiene palets"):
            registrar_movimiento(
                "entrada",
                2,
                "Material A",
                "",
                0,
                1,
                1,
                espacios_por_palet=0,
            )

        with conectar_db(self.db_path) as conn:
            fila = conn.execute(
                "SELECT palets, unidades_sueltas, espacios_por_palet "
                "FROM almacen_stock WHERE ubicacion_id=2"
            ).fetchone()
        self.assertEqual(fila, (1, 0, 1))

    def test_ajuste_permite_configurar_huella_de_un_material_existente(self):
        self._guardar_stock(2, 10)

        ajustar_stock(2, 2, "Material A", "", 1, 10, 0, 3)

        with conectar_db(self.db_path) as conn:
            fila = conn.execute(
                "SELECT palets, espacios_por_palet FROM almacen_stock"
            ).fetchone()
            ocupacion = conn.execute(
                "SELECT " + OCUPACION_POR_STOCK_SQL.format(alias="s")
                + " FROM almacen_stock s"
            ).fetchone()[0]
        self.assertEqual(fila, (1, 3))
        self.assertEqual(ocupacion, 3)

    def test_ajuste_permite_cero_espacios_de_palet(self):
        self._guardar_stock(2, 10)

        ajustar_stock(2, 2, "Material A", "", 0, 10, 10, 0)

        with conectar_db(self.db_path) as conn:
            fila = conn.execute(
                "SELECT palets, unidades_sueltas, espacios_por_palet "
                "FROM almacen_stock WHERE ubicacion_id=2"
            ).fetchone()
            ocupacion = conn.execute(
                "SELECT " + OCUPACION_POR_STOCK_SQL.format(alias="s")
                + " FROM almacen_stock s WHERE s.ubicacion_id=2"
            ).fetchone()[0]
        self.assertEqual(fila, (0, 10, 0))
        self.assertEqual(ocupacion, 0)

    def test_migracion_conserva_stock_existente_con_un_espacio_por_palet(self):
        ruta_db = os.path.join(self.directorio.name, "legacy.db")
        with conectar_db(ruta_db) as conn:
            conn.execute(
                "CREATE TABLE app_migrations "
                "(nombre TEXT PRIMARY KEY, aplicada_en TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            conn.execute(
                "INSERT INTO app_migrations (nombre) "
                "VALUES ('reset_nave1_for_clean_start_20261001')"
            )
            conn.execute("""
                CREATE TABLE almacen_stock (
                    id INTEGER PRIMARY KEY,
                    ubicacion_id INTEGER NOT NULL,
                    material TEXT NOT NULL,
                    codigo_material TEXT NOT NULL DEFAULT '',
                    palets INTEGER NOT NULL DEFAULT 0,
                    unidades_por_palet INTEGER NOT NULL DEFAULT 1,
                    unidades_sueltas INTEGER NOT NULL DEFAULT 0,
                    actualizado TEXT NOT NULL
                )
            """)
            conn.execute(
                "INSERT INTO almacen_stock "
                "(id, ubicacion_id, material, palets, unidades_por_palet, actualizado) "
                "VALUES (1, 99, 'Material existente', 2, 10, '2026-10-07')"
            )

        with conectar_db(ruta_db) as conn:
            _init_sqlite(conn)
            fila = conn.execute(
                "SELECT material, palets, espacios_por_palet "
                "FROM almacen_stock WHERE id=1"
            ).fetchone()

        self.assertEqual(fila, ("Material existente", 2, 1))

    def test_rechaza_entrada_si_espacios_fisicos_superan_capacidad(self):
        with self.assertRaisesRegex(ValueError, "quedaria con 12"):
            registrar_movimiento(
                "entrada",
                2,
                "Material grande",
                "SKU-L",
                4,
                10,
                0,
                espacios_por_palet=3,
            )

    def test_traslado_conserva_espacios_por_palet(self):
        self._guardar_stock(1, 10, espacios=3)

        transferir_material(1, 2, "Material A", "", 1, 0)

        with conectar_db(self.db_path) as conn:
            destino = conn.execute(
                "SELECT espacios_por_palet FROM almacen_stock WHERE ubicacion_id=2"
            ).fetchone()
            ocupacion = conn.execute(
                "SELECT " + OCUPACION_POR_STOCK_SQL.format(alias="s")
                + " FROM almacen_stock s WHERE s.ubicacion_id=2"
            ).fetchone()[0]
        self.assertEqual(destino, (3,))
        self.assertEqual(ocupacion, 3)

    def test_traslado_conserva_cero_espacios_de_palet(self):
        self._guardar_stock(1, 10, espacios=0)

        transferir_material(1, 2, "Material A", "", 0, 5)

        with conectar_db(self.db_path) as conn:
            destino = conn.execute(
                "SELECT palets, unidades_sueltas, espacios_por_palet "
                "FROM almacen_stock WHERE ubicacion_id=2"
            ).fetchone()
            ocupacion = conn.execute(
                "SELECT " + OCUPACION_POR_STOCK_SQL.format(alias="s")
                + " FROM almacen_stock s WHERE s.ubicacion_id=2"
            ).fetchone()[0]
        self.assertEqual(destino, (0, 5, 0))
        self.assertEqual(ocupacion, 0)


if __name__ == "__main__":
    unittest.main()
