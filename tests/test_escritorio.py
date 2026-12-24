from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from backend import database as db
from backend.escritorio import EscritorioAPI


class EscritorioTest(TestCase):
    def setUp(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB_PATH", base / "inventario.db"))
        self.enterContext(patch.object(db, "BACKUP_DIR", base / "Backups"))
        db.inicializar_db(db.DB_PATH)
        self.api = EscritorioAPI()

    def test_descuento_por_producto_y_tickets(self):
        lineas = [{"codigo": codigo, "cantidad": 1, "precio_venta": precio}
                  for codigo, precio in [("A", 20), ("B", 80)]]
        db.importar_maestro([dict(item, producto=item["codigo"], stock_actual=3)
                             for item in lineas])
        cotizacion = self.api.cotizar_venta(lineas, "Efectivo", "%", "10", "100")
        self.api.confirmar_venta(cotizacion["token"])
        inicio = self.api.inicio()
        self.assertEqual(sum(inicio["tickets"].values()), 1)
        self.assertEqual({i["codigo"]: i["facturado"] for i in inicio["top"]},
                         {"A": 18, "B": 72})

    def test_archivo_soltado_se_lee_una_sola_vez(self):
        ventana = Mock()
        ruta = db.DB_PATH.with_name("lista.csv")
        ruta.write_text("Codigo,Producto,Costo\nA,Lija,20\n", encoding="utf-8")
        self.api._soltar(ventana, {"dataTransfer": {"files": [
            {"pywebviewFullPath": str(ruta)}]}})
        token, _ = self.api._pendiente
        ventana.evaluate_js.assert_called_once()
        self.assertIn(token, ventana.evaluate_js.call_args.args[0])
        self.api.leer_archivo_soltado(token)
        with self.assertRaises(ValueError):
            self.api.leer_archivo_soltado(token)
