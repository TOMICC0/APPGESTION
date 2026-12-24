"""El historial y los cierres operan solo sobre la base temporal de cada prueba."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from unittest import TestCase
from unittest.mock import patch

from openpyxl import load_workbook

from backend import database as db
from backend.historial import HistorialMixin


class HistorialTest(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB_PATH", self.base / "inventario.db"))
        db.inicializar_db(db.DB_PATH)
        self.api = HistorialMixin()
        self.api._lock = RLock()
        db.importar_maestro([
            {"codigo": "A", "producto": "Mecha", "stock_actual": 10, "precio_venta": 10.01},
            {"codigo": "B", "producto": "Lija", "stock_actual": 8, "precio_venta": 40},
        ])
        with patch.object(db, "ahora", return_value="2025-04-30T23:59:59"):
            self.primera = db.registrar_ticket({"A": 2, "B": 1}, "Efectivo", "%", 10, 100)["id"]
        with patch.object(db, "ahora", return_value="2025-05-01T00:00:00"):
            self.segunda = db.registrar_ticket({"B": 1}, "Débito")["id"]
        self.filtros = {"desde": "2025-04-30", "hasta": "2025-05-01"}

    def test_filtros_orden_paginacion_y_totales(self):
        ventas = self.api.historial_ventas({**self.filtros, "limite": 1, "pagina": 2})
        self.assertEqual((ventas["cantidad"], ventas["paginas"]), (2, 2))
        self.assertEqual(ventas["ventas"][0]["id"], self.primera)
        self.assertEqual({k: ventas["resumen"][k] for k in ("facturado", "confirmadas", "anuladas")},
                         {"facturado": 94.02, "confirmadas": 2, "anuladas": 0})
        ordenadas = self.api.historial_ventas({**self.filtros, "orden": "total", "descendente": True})
        self.assertEqual([v["id"] for v in ordenadas["ventas"]], [self.primera, self.segunda])
        for filtro in ({"hasta": "2025-04-30"}, {"pago": "Efectivo"}, {"consulta": f"#{self.primera}"}):
            resultado = self.api.historial_ventas({**self.filtros, **filtro})
            self.assertEqual([v["id"] for v in resultado["ventas"]], [self.primera])
        json.dumps(ventas, allow_nan=False)

    def test_detalle_historico_y_anulacion_unica(self):
        db.actualizar_precio("A", "Otro", 40, 50)
        items = self.api.detalle_venta(self.primera)
        self.assertEqual([i["codigo"] for i in items], ["A", "B"])
        self.assertEqual((items[0]["producto"], items[0]["total"]), ("Mecha", 20.02))
        self.api.anular_venta(self.primera)
        with self.assertRaises(ValueError):
            self.api.anular_venta(self.primera)
        self.assertEqual([db.obtener_producto(c)["stock_actual"] for c in ("A", "B")], [10, 7])
        ventas = self.api.historial_ventas(self.filtros)
        self.assertEqual({k: ventas["resumen"][k] for k in ("facturado", "confirmadas", "anuladas")},
                         {"facturado": 40, "confirmadas": 1, "anuladas": 1})
        self.assertEqual(self.api.detalle_venta(self.primera), items)

    def test_resumen_por_operador_y_filtro_exacto(self):
        with db.conectar() as conn:
            conn.execute("UPDATE ventas SET operador_id=2,operador_nombre='Ana' WHERE id=?", (self.primera,))
            conn.execute("UPDATE ventas SET operador_id=3,operador_nombre='Luis' WHERE id=?", (self.segunda,))
        todos = self.api.historial_ventas(self.filtros)
        por_nombre = {g['operador_nombre']: g for g in todos['resumen']['por_operador']}
        self.assertEqual((por_nombre['Ana']['confirmadas'], por_nombre['Ana']['facturado']), (1, 54.02))
        self.assertEqual((por_nombre['Luis']['confirmadas'], por_nombre['Luis']['facturado']), (1, 40.0))
        ana = self.api.historial_ventas({**self.filtros, 'operador_id': 2})
        self.assertEqual([v['id'] for v in ana['ventas']], [self.primera])
        self.assertEqual(ana['resumen']['facturado'], 54.02)
        with self.assertRaises(ValueError):
            self.api.historial_ventas({**self.filtros, 'operador_id': True})

    def test_ticket_anterior_sin_desglose(self):
        with db.conectar() as conn:
            anterior = conn.execute("""INSERT INTO ventas
                (fecha_hora, codigo_producto, cantidad, precio_unitario, total)
                VALUES ('2025-05-01T14:00:00','B',1,32,32)""").lastrowid
        ventas = self.api.historial_ventas({**self.filtros, "pago": "Sin especificar"})
        self.assertEqual([v["id"] for v in ventas["ventas"]], [anterior])
        self.assertEqual(self.api.detalle_venta(anterior)[0]["total"], 32)

    def test_validacion_de_filtros_y_tickets(self):
        for filtro in ({"desde": "2025-02-30"}, {"desde": "2025-06-01"}, {"pago": "Otro"}, {"consulta": "abc"}):
            with self.subTest(filtro=filtro), self.assertRaises(ValueError):
                self.api.historial_ventas({**self.filtros, **filtro})
        for ticket in (True, -1, 1.1, 9999):
            with self.assertRaises(ValueError):
                self.api.detalle_venta(ticket)
            with self.assertRaises(ValueError):
                self.api.anular_venta(ticket)
        self.assertEqual(self.api.historial_ventas(self.filtros)["resumen"]["confirmadas"], 2)

    def test_cierre_de_todas_las_paginas_y_cancelacion(self):
        self.api.anular_venta(self.primera)
        archivo = self.base / "cierre.xlsx"
        with patch("backend.historial.destino", side_effect=[None, archivo]) as elegir:
            with self.assertRaises(ValueError):
                self.api.exportar_cierre({**self.filtros, "consulta": "99999"})
            elegir.assert_not_called()
            self.assertIsNone(self.api.exportar_cierre(self.filtros))
            self.assertFalse(archivo.exists())
            self.assertEqual(self.api.exportar_cierre({**self.filtros, "limite": 1}), archivo.name)
        libro = load_workbook(archivo, read_only=True)
        try:
            filas = list(libro["Tickets"].iter_rows(min_row=2, values_only=True))
            self.assertEqual({v[0]: v[-1] for v in filas}, {self.primera: "Anulada", self.segunda: "Confirmada"})
            resumen = list(libro["Resumen"].iter_rows(min_row=2, values_only=True))
            self.assertEqual(resumen, [("Débito", 1, 40), ("Total", 1, 40)])
        finally:
            libro.close()
