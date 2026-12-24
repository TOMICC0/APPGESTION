"""Migración segura y permisos de perfiles locales."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from backend import database as db
from backend.api import InventarioAPI


class OperadoresTest(TestCase):
    def setUp(self):
        self.temp = self.enterContext(TemporaryDirectory())
        self.base = Path(self.temp) / "inventario.db"
        self.enterContext(patch.object(db, "DB_PATH", self.base))
        self.enterContext(patch.object(db, "BACKUP_DIR", Path(self.temp) / "Backups"))
        db.inicializar_db(self.base)
        self.api = InventarioAPI()
        db.importar_maestro([{"codigo": "X", "producto": "Producto de prueba",
                              "costo_actual": 20, "precio_venta": 40, "stock_actual": 10}])

    def test_perfil_general_inicial_y_persistencia_del_pin(self):
        session = self.api.sesion()
        self.assertEqual(session["activo"]["nombre"], "General")
        self.assertTrue(session["admin"])
        session = self.api.guardar_operador({"nombre": "Ana", "rol": "dueno", "pin": "1234",
                                             "color_avatar": "#18a574", "activo": True})
        ana = next(op for op in session["operadores"] if op["nombre"] == "Ana")
        self.assertEqual(session["activo"]["id"], ana["id"])
        self.assertTrue(ana["tiene_pin"])
        with self.assertRaises(ValueError):
            self.api.cambiar_operador(session["operadores"][-1]["id"], "0000")
        self.api.cambiar_operador(next(op["id"] for op in session["operadores"] if op["nombre"] == "General"))
        other = InventarioAPI()
        self.assertIsNone(other.sesion()["activo"])
        self.assertEqual(other.cambiar_operador(ana["id"], "1234")["activo"]["nombre"], "Ana")

    def test_atribuye_ventas_ajustes_y_anulacion(self):
        session = self.api.guardar_operador({"nombre": "Ana", "rol": "dueno", "pin": "", "activo": True})
        operator_id = session["activo"]["id"]
        quote = self.api.cotizar_venta([{"codigo": "X", "cantidad": 2, "precio_venta": 40}],
                                       "Efectivo", "%", "0", "")
        sale = self.api.confirmar_venta(quote["token"])
        with db.conectar() as conn:
            record = conn.execute("SELECT operador_id, operador_nombre FROM ventas WHERE id=?", (sale["id"],)).fetchone()
            movement = conn.execute("SELECT operador_id, operador_nombre FROM movimientos_stock WHERE venta_id=?",
                                    (sale["id"],)).fetchone()
        self.assertEqual(tuple(record), (operator_id, "Ana"))
        self.assertEqual(tuple(movement), (operator_id, "Ana"))
        self.api.anular_venta(sale["id"])
        with db.conectar() as conn:
            reversal = conn.execute("SELECT operador_id,motivo FROM movimientos_stock WHERE venta_id=? ORDER BY id DESC",
                                    (sale["id"],)).fetchone()
        self.assertEqual(reversal["operador_id"], operator_id)
        self.assertEqual(reversal["motivo"], "Anulación")

    def test_vendedor_no_edita_y_oculta_costos_en_consultas(self):
        owner = self.api.guardar_operador({"nombre": "Ana", "rol": "dueno", "pin": "", "activo": True})
        seller = self.api.guardar_operador({"nombre": "Leo", "rol": "vendedor", "pin": "", "activo": True})
        leo = next(op["id"] for op in seller["operadores"] if op["nombre"] == "Leo")
        self.api.ocultar_costos_vendedor(True)
        seller = self.api.cambiar_operador(leo)
        self.assertFalse(seller["admin"])
        self.assertFalse(seller["ver_costos"])
        product = self.api.listar_productos({"buscar": "", "pagina": 1, "limite": 25})["productos"][0]
        self.assertNotIn("costo_actual", product)
        with self.assertRaises(PermissionError):
            self.api.ajustar_stock("X", 1, "Reposición")
        self.api.cambiar_operador(owner["activo"]["id"])
        with self.assertRaises(ValueError):
            self.api.guardar_operador({"id": owner["activo"]["id"], "nombre": "Ana", "rol": "vendedor",
                                       "color_avatar": "#18a574", "activo": True})

    def test_migracion_de_schema_v6_y_ventas_anteriores(self):
        old = self.base.with_name("v6.db")
        import sqlite3
        with sqlite3.connect(old) as conn:
            conn.executescript("""
                CREATE TABLE productos(codigo TEXT PRIMARY KEY, producto TEXT NOT NULL,
                    costo_actual REAL NOT NULL DEFAULT 0, precio_venta REAL NOT NULL DEFAULT 0,
                    stock_actual INTEGER NOT NULL DEFAULT 0, stock_minimo INTEGER NOT NULL DEFAULT 5);
                CREATE TABLE ventas(id INTEGER PRIMARY KEY AUTOINCREMENT, fecha_hora TEXT NOT NULL,
                    codigo_producto TEXT NOT NULL, cantidad INTEGER NOT NULL, precio_unitario REAL NOT NULL, total REAL NOT NULL);
                CREATE TABLE movimientos_stock(id INTEGER PRIMARY KEY, fecha_hora TEXT NOT NULL,
                    codigo TEXT NOT NULL, cantidad INTEGER NOT NULL, anterior INTEGER NOT NULL,
                    nuevo INTEGER NOT NULL, motivo TEXT NOT NULL, venta_id INTEGER);
                INSERT INTO productos VALUES('X','Anterior',20,40,9,5);
                INSERT INTO ventas VALUES(1,'2026-12-20T10:00:00','X',1,40,40);
                INSERT INTO movimientos_stock VALUES(1,'2026-12-20T10:00:00','X',-1,10,9,'Venta',1);
            """)
        conn.close()
        db.inicializar_db(old)
        with db.conectar(old) as conn:
            general = conn.execute("SELECT id,nombre FROM operadores WHERE rol='general'").fetchone()
            venta = conn.execute("SELECT operador_id,operador_nombre FROM ventas WHERE id=1").fetchone()
            movimiento = conn.execute("SELECT operador_id,operador_nombre FROM movimientos_stock WHERE id=1").fetchone()
            self.assertEqual(tuple(venta), (general["id"], "General"))
            self.assertEqual(tuple(movimiento), (general["id"], "General"))
            self.assertEqual(conn.execute("SELECT stock_actual FROM productos WHERE codigo='X'").fetchone()[0], 9)
        conn.close()
        db.inicializar_db(old)
        with db.conectar(old) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM operadores WHERE rol='general'").fetchone()[0], 1)
