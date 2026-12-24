"""Pruebas de la API de escritorio sobre una base temporal independiente."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from openpyxl import load_workbook

from backend import database as db
from backend.api import InventarioAPI


class InventarioTest(TestCase):
    def setUp(self):
        directorio = self.enterContext(TemporaryDirectory())
        self.base = Path(directorio)
        self.enterContext(patch.object(db, "DB_PATH", self.base / "inventario.db"))
        db.inicializar_db(db.DB_PATH)
        self.api = InventarioAPI()
        self.producto = {
            "codigo": "  fer-01  ", "producto": "Martillo",
            "categoria": "Herramientas", "costo_actual": "10,555",
            "precio_venta": "18.235", "stock_minimo": 2,
        }

    def test_alta_edicion_y_redondeo(self):
        p = self.api.crear_producto({**self.producto, "stock_actual": 20})
        self.assertEqual((p["codigo"], p["stock_actual"]), ("FER-01", 0))
        self.assertEqual((p["costo_actual"], p["precio_venta"]), (10.56, 18.24))
        with self.assertRaises(ValueError):
            self.api.crear_producto(self.producto)
        self.api.ajustar_stock("FER-01", 4, "Reposición")
        p = self.api.editar_producto("FER-01", {
            "producto": "Martillo carpintero", "codigo": "OTRO",
            "precio_venta": "35,90", "stock_actual": 100, "stock_minimo": "3",
        })
        self.assertEqual((p["codigo"], p["stock_actual"], p["stock_minimo"]), ("FER-01", 4, 3))
        self.assertEqual((p["producto"], p["precio_venta"]), ("Martillo carpintero", 35.9))
        self.assertEqual(db.obtener_producto("FER-01"), p)

    def test_ajustes_con_motivo_y_limites(self):
        self.api.crear_producto(self.producto)
        for cantidad, motivo in [(10, "Reposición"), (-2, "Rotura"), (1, "Devolución"), (-3, "Conteo físico")]:
            self.api.ajustar_stock("FER-01", cantidad, motivo)
        for cantidad, motivo in [(0, "Rotura"), (1, "Rotura"), (-7, "Rotura"), (-1, "Reposición"),
                                 (1.1, "Reposición"), (True, "Reposición"), (1, "Otro")]:
            with self.subTest(cantidad=cantidad, motivo=motivo), self.assertRaises(ValueError):
                self.api.ajustar_stock("FER-01", cantidad, motivo)
        self.assertEqual(db.obtener_producto("FER-01")["stock_actual"], 6)
        with db.conectar() as conn:
            movimientos = conn.execute("SELECT anterior, nuevo, motivo FROM movimientos_stock ORDER BY id").fetchall()
        self.assertEqual(len(movimientos), 4)
        self.assertEqual(tuple(movimientos[-1]), (9, 6, "Conteo físico"))

    def test_busqueda_filtros_paginacion_y_resumen(self):
        for i, stock in enumerate([0, 2, 3]):
            self.api.crear_producto({**self.producto, "codigo": f"F{i}", "producto": f"Martillo {i}"})
            if stock:
                self.api.ajustar_stock(f"F{i}", stock, "Reposición")
        self.api.crear_producto({**self.producto, "codigo": "A", "producto": "Tuerca", "categoria": "Fijación"})
        resumen = self.api.resumen()
        self.assertEqual(resumen, {"total": 4, "agotado": 2, "bajo": 1, "disponible": 1, "archivado": 0,
                                    "categorias": ["Fijación", "Herramientas"]})
        resultado = self.api.listar_productos({"buscar": "MARTI", "estado": "bajo", "categoria": "Herramientas"})
        self.assertEqual([p["codigo"] for p in resultado["productos"]], ["F1"])
        self.assertEqual(resultado["resumen"], resumen)
        self.assertEqual(self.api.listar_productos({"buscar": " f0 "})["cantidad"], 1)
        pagina = self.api.listar_productos({"orden": "stock_actual", "descendente": True, "pagina": 2, "limite": 1})
        self.assertEqual((pagina["paginas"], pagina["productos"][0]["codigo"]), (4, "F1"))
        json.dumps([self.api.informacion(), pagina], allow_nan=False)

    def test_archivo_y_reactivacion(self):
        self.api.crear_producto(self.producto)
        self.api.ajustar_stock("FER-01", 1, "Reposición")
        self.api.archivar_producto("FER-01", True)
        self.assertEqual(self.api.listar_productos({})["cantidad"], 0)
        self.assertEqual(self.api.listar_productos({"estado": "archivado"})["cantidad"], 1)
        with self.assertRaises(ValueError):
            self.api.ajustar_stock("FER-01", 2, "Reposición")
        with self.assertRaises(ValueError):
            self.api.editar_producto("FER-01", {"precio_venta": 100})
        reactivado = self.api.archivar_producto("FER-01", False)
        self.assertEqual((reactivado["activo"], reactivado["stock_actual"]), (1, 1))

    def test_pedido_de_reposicion(self):
        for i in range(4):
            self.api.crear_producto({**self.producto, "codigo": f"P{i}"})
        self.api.ajustar_stock("P1", 2, "Reposición")
        self.api.ajustar_stock("P2", 3, "Reposición")
        self.api.archivar_producto("P3", True)
        ventana = Mock()
        destino = self.base / "pedido.xlsx"
        ventana.create_file_dialog.side_effect = [None, (str(destino),)]
        with patch("webview.windows", [ventana]):
            self.assertIsNone(self.api.exportar_pedido())
            self.assertEqual(self.api.exportar_pedido(), destino.name)
        libro = load_workbook(destino, read_only=True)
        try:
            datos = libro["Reposición"].iter_rows(min_row=2, values_only=True)
            self.assertEqual({fila[0]: fila[-1] for fila in datos}, {"P0": 3, "P1": 1})
        finally:
            libro.close()
