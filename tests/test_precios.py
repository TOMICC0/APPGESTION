"""Precios v4 sobre un inventario, reportes y respaldos de prueba."""
import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import pandas as pd
from openpyxl import load_workbook

from backend import database as db
from backend import precios


class Puente(precios.PreciosMixin):
    def __init__(self):
        self._lock = threading.RLock()


class PreciosTest(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.reportes = self.base / "Reportes"
        self.reportes.mkdir()
        self.enterContext(patch.object(precios, "REPORT_DIR", self.reportes))
        self.enterContext(patch.object(db, "DB_PATH", self.base / "inventario.db"))
        self.enterContext(patch.object(db, "BACKUP_DIR", self.base / "Backups"))
        db.inicializar_db(db.DB_PATH)
        db.agregar_producto("A01", "Taladro", 100, 135, stock_minimo=3)
        db.ajustar_stock("A01", 8, "Reposición")
        self.ventana = Mock()
        self.enterContext(patch("webview.windows", [self.ventana]))
        self.api = Puente()
        self.csv = self.base / "proveedor.csv"
        self.csv.write_text(
            "SKU;Producto;Importe;Categoría\n a01 ;Taladro;;\nA01;Taladro;95;Máquinas\n"
            "a01;Taladro;100,005;Máquinas\nNUEVO;Caja;9,95;Accesorios\n",
            encoding="utf-8",
        )
        self.ventana.create_file_dialog.return_value = (str(self.csv),)
        self.archivo = self.api.elegir_lista_precios()
        self.columnas = {**self.archivo["automatico"], "costo": "Importe"}

    def analizar(self, iva=False):
        return self.api.analizar_precios(self.archivo["id"], "Marca", self.columnas, iva, "35")

    def test_perfil_y_analisis(self):
        self.assertEqual(self.archivo["cantidad"], 4)
        self.assertEqual(self.columnas["codigo"], "SKU")
        self.assertEqual(self.archivo["automatico"]["costo"], "Importe")
        with self.assertRaises(ValueError):
            self.api.guardar_perfil_precios(self.archivo["id"], "Marca", {**self.columnas, "costo": ""})
        perfiles = self.api.guardar_perfil_precios(self.archivo["id"], "Marca", self.columnas)
        self.assertEqual(perfiles["Marca"], self.columnas)
        self.assertEqual(self.api.perfiles_precios(), perfiles)
        previo = self.analizar(True)
        json.dumps(previo, allow_nan=False)
        self.assertEqual((previo["invalidas"], previo["duplicadas"]), (1, 1))
        a, b = previo["filas"]
        self.assertNotIn("_anterior", a)
        self.assertEqual((a["Codigo"], a["Costo nuevo"], a["Precio de venta"]), ("A01", 121.01, 163.36))
        self.assertEqual((a["Estado"], b["Estado"]), ("Subió", "Producto Nuevo"))
        resumen = self.api.resumir_precios(previo["id"], ["NUEVO"])
        self.assertEqual(resumen, {"actualizados": 0, "nuevos": 1, "aumento_promedio": 0.0})
        self.assertEqual(db.obtener_producto("A01")["costo_actual"], 100)

    def test_seleccion_reporte_y_deshacer(self):
        previo = self.analizar(True)
        previo["filas"][0]["Precio de venta"] = 0
        token = previo["id"]
        for seleccion in ([], ["A01", "A01"], ["OTRO"], [{"Codigo": "A01"}]):
            with self.subTest(seleccion=seleccion), self.assertRaises(ValueError):
                self.api.aplicar_precios(token, seleccion)
        lote = self.api.aplicar_precios(token, ["A01"])
        self.assertTrue(list(db.BACKUP_DIR.glob("*_precios_*.db")))
        producto = db.obtener_producto("A01")
        self.assertEqual((producto["precio_venta"], producto["stock_actual"], producto["stock_minimo"]), (163.36, 8, 3))
        self.assertEqual(producto["proveedor"], "Marca")
        self.assertIsNone(db.obtener_producto("NUEVO"))
        libro = load_workbook(self.reportes / lote["reporte"], read_only=True)
        try:
            self.assertEqual(libro["Precios"].max_row, 2)
            self.assertEqual(libro["Precios"]["A2"].value, "A01")
        finally:
            libro.close()
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(token, ["A01"])
        db.ajustar_stock("A01", -1, "Rotura")
        self.assertEqual(self.api.deshacer_precios(), lote["lote"])
        a = db.obtener_producto("A01")
        self.assertEqual((a["stock_actual"], a["precio_venta"]), (7, 135))
        self.api.aplicar_precios(self.analizar()["id"], ["NUEVO"])
        self.assertEqual(len(list(self.reportes.glob("*.xlsx"))), 2)
        self.assertEqual(db.obtener_producto("NUEVO")["stock_actual"], 0)
        db.ajustar_stock("NUEVO", 4, "Reposición")
        self.api.deshacer_precios()
        self.assertEqual(db.obtener_producto("NUEVO")["activo"], 0)

    def test_archivo_cancelado_cambiado_o_restaurado(self):
        token = self.analizar()["id"]
        self.ventana.create_file_dialog.return_value = None
        self.assertIsNone(self.api.elegir_lista_precios())
        self.assertEqual(self.api.resumir_precios(token, ["NUEVO"])["nuevos"], 1)
        archivo = self.base / "lista.xlsx"
        pd.DataFrame({"Código": ["A01"], "Costo": [100]}).to_excel(archivo, index=False)
        self.ventana.create_file_dialog.return_value = (str(archivo),)
        nuevo = self.api.elegir_lista_precios()
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(token, ["A01"])
        with self.assertRaises(ValueError):
            self.analizar()
        datos = self.api.analizar_precios(nuevo["id"], "", nuevo["automatico"], False, "20")
        self.assertEqual(datos["filas"][0]["Estado"], "Sin cambios")
        self.api._invalidar_precios()
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(datos["id"], ["A01"])

    def test_no_se_aplican_importes_desactualizados(self):
        token = self.analizar(True)["id"]
        db.guardar_configuracion({"iva": "10,5"})
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(token, ["A01"])
        token = self.analizar()["id"]
        db.actualizar_precio("A01", "Taladro", 99, 140)
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(token, ["NUEVO", "A01"])
        self.assertIsNone(db.obtener_producto("NUEVO"))
        self.assertEqual(list(self.reportes.iterdir()), [])
        self.assertEqual(db.obtener_producto("A01")["precio_venta"], 140)
