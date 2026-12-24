"""Pruebas de caja con un inventario temporal y sin diálogos de escritorio."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from unittest import TestCase
from unittest.mock import patch

from backend import database as db
from backend.caja import CajaMixin


class CajaTest(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB_PATH", self.base / "inventario.db"))
        db.inicializar_db(db.DB_PATH)
        db.importar_maestro([
            {"codigo": "A", "producto": "Tornillo", "precio_venta": 10.05, "stock_actual": 12},
            {"codigo": "B", "producto": "Lija", "precio_venta": 5.25, "stock_actual": 4},
            {"codigo": "C", "producto": "Lámpara", "precio_venta": 12.99, "stock_actual": 0},
        ])
        db.guardar_configuracion({"comercio": "Ferretería Los Álamos"})
        self.api = CajaMixin()
        self.api._lock = RLock()
        self.lineas = [
            {"codigo": " a ", "cantidad": 2, "precio_venta": 10.05},
            {"codigo": "B", "cantidad": 1, "precio_venta": 5.25},
        ]

    def cotizar(self, pago="Efectivo", tipo="%", descuento="", recibido=""):
        return self.api.cotizar_venta(self.lineas, pago, tipo, descuento, recibido)

    def stock(self):
        return tuple(db.obtener_producto(codigo)["stock_actual"] for codigo in ("A", "B"))

    def test_efectivo_redondeo_cambio_y_resumen(self):
        db.archivar_producto("C")
        catalogo = self.api.catalogo_caja()
        self.assertEqual({p["codigo"] for p in catalogo["productos"]}, {"A", "B"})
        self.assertEqual(catalogo["hoy"], {"cantidad": 0, "total": 0})
        previo = self.cotizar(descuento="10", recibido="30,00")
        self.assertEqual(previo["importes"], [20.1, 5.25])
        self.assertEqual((previo["subtotal"], previo["descuento"], previo["total"], previo["vuelto"]),
                         (25.35, 2.54, 22.81, 7.19))
        self.assertEqual(self.stock(), (12, 4))
        ticket = self.api.confirmar_venta(previo["token"])
        for campo in ("subtotal", "total", "descuento", "recibido", "vuelto"):
            self.assertEqual(ticket[campo], previo[campo])
        self.assertEqual(self.stock(), (10, 3))
        self.assertEqual(len(db.items_venta(ticket["id"])), 2)
        self.assertEqual(self.api.catalogo_caja()["hoy"], {"cantidad": 1, "total": 22.81})
        json.dumps([catalogo, previo, ticket], allow_nan=False)
        db.anular_venta(ticket["id"])
        self.assertEqual(self.stock(), (12, 4))
        self.assertEqual(self.api.catalogo_caja()["hoy"], catalogo["hoy"])

    def test_medios_de_pago_y_descuento_fijo(self):
        for pago in db.PAGOS:
            with self.subTest(pago=pago):
                previo = self.cotizar(pago, "$", "1,35", "" if pago == "Efectivo" else "0,01")
                ticket = self.api.confirmar_venta(previo["token"])
                self.assertEqual(ticket["total"], 24)
                self.assertEqual(ticket["vuelto"], 0)
                self.assertEqual(ticket["recibido"], 24 if pago == "Efectivo" else None)
        self.assertEqual(self.stock(), (4, 0))
        self.assertEqual(self.api.catalogo_caja()["hoy"], {"cantidad": 4, "total": 96})

    def test_previas_invalidas_y_efectivo_insuficiente(self):
        previa = self.cotizar()
        faltante = self.cotizar(recibido="19,00")
        self.assertEqual(faltante["faltante"], 6.35)
        self.assertIsNone(faltante["token"])
        for token in (faltante["token"], previa["token"]):
            with self.assertRaises(ValueError):
                self.api.confirmar_venta(token)
        for parametros in ({"descuento": "100,01"}, {"descuento": "-1"}, {"tipo": "$", "descuento": "26"},
                           {"tipo": "x"}, {"recibido": "abc"}, {"pago": "Sin especificar"}):
            with self.subTest(parametros=parametros), self.assertRaises(ValueError):
                self.cotizar(**parametros)
        a = self.lineas[0]
        invalidas = [[], {}, [None], [a, dict(a, codigo="A")], [dict(a, codigo="")], [dict(a, precio_venta=-1)]]
        invalidas.extend([[dict(a, cantidad=n)] for n in (0, -1, 1.2, True, 1000001)])
        for lineas in invalidas:
            with self.subTest(lineas=lineas), self.assertRaises(ValueError):
                self.api.cotizar_venta(lineas, "Débito", "%", 0, "")
        self.assertEqual(self.stock(), (12, 4))

    def test_cambio_de_precio_stock_o_archivo_impide_cobro_parcial(self):
        previa = self.cotizar()
        db.actualizar_precio("B", "Lija", 2, 7)
        with self.assertRaisesRegex(ValueError, "precio"):
            self.api.confirmar_venta(previa["token"])
        self.assertEqual(self.stock(), (12, 4))
        self.lineas[1]["precio_venta"] = 7
        previa = self.cotizar()
        db.archivar_producto("B")
        with self.assertRaises(ValueError):
            self.api.confirmar_venta(previa["token"])
        db.archivar_producto("B", False)
        previa = self.cotizar()
        db.ajustar_stock("B", -4, "Rotura")
        with self.assertRaises(ValueError):
            self.api.confirmar_venta(previa["token"])
        self.assertEqual(self.stock(), (12, 0))
        self.assertEqual(self.api.catalogo_caja()["hoy"]["cantidad"], 0)

    def test_un_solo_cobro_para_dos_confirmaciones(self):
        token = self.cotizar()["token"]
        with ThreadPoolExecutor(max_workers=2) as tareas:
            resultados = [tareas.submit(self.api.confirmar_venta, token) for _ in range(2)]
        self.assertEqual(sum(isinstance(f.exception(), ValueError) for f in resultados), 1)
        self.assertEqual(sum(f.exception() is None for f in resultados), 1)
        self.assertEqual(self.stock(), (10, 3))
        self.assertEqual(self.api.catalogo_caja()["hoy"]["cantidad"], 1)

    def test_comprobante_txt_y_anulacion(self):
        ticket = self.api.confirmar_venta(self.cotizar(recibido="50")["token"])
        ruta = self.base / "ticket.txt"
        with patch("backend.caja.destino", side_effect=[None, ruta, ruta]):
            self.assertIsNone(self.api.guardar_comprobante(ticket["id"]))
            self.assertFalse(ruta.exists())
            self.assertEqual(self.api.guardar_comprobante(ticket["id"]), ruta.name)
            texto = ruta.read_text(encoding="utf-8")
            for fragmento in ("Ferretería Los Álamos", "2 × Tornillo", "1 × Lija", "TOTAL: $ 25,35", "Vuelto: $ 24,65"):
                self.assertIn(fragmento, texto)
            db.anular_venta(ticket["id"])
            self.api.guardar_comprobante(ticket["id"])
            self.assertIn("ANULADO", ruta.read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            self.api.guardar_comprobante(999)
