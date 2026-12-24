"""Integración de Inicio, Configuración, comprobantes y restauración."""
import base64
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PIL import Image

from backend import database as db
from backend.api import InventarioAPI


class PreferenciasTest(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB_PATH", self.base / "inventario.db"))
        self.enterContext(patch.object(db, "BACKUP_DIR", self.base / "Backups"))
        db.inicializar_db(db.DB_PATH)
        self.api = InventarioAPI()
        db.agregar_producto("A", "Test", 5, 10, stock_minimo=2)
        db.ajustar_stock("A", 3, "Reposición")
        db.agregar_producto("B", "Sin stock", 2, 10)

    def test_inicio_activo_y_anulacion(self):
        venta = db.registrar_ticket({"A": 2}, "Débito", "$", 1)
        datos = self.api.inicio()
        self.assertEqual((datos["ventas_mes"], datos["ganancia"], datos["hoy"]), (1, 9, 19))
        self.assertEqual(len(datos["dias"]), 7)
        self.assertEqual(datos["dias"][-1], (date.today().isoformat(), 19))
        self.assertEqual(datos["top"][0]["cantidad"], 2)
        self.assertEqual(len(datos["criticos"]), 2)
        self.assertEqual(self.api.listar_productos({"estado": "critico"})["cantidad"], 2)
        self.api.anular_venta(venta["id"])
        self.assertEqual(self.api.inicio()["hoy"], 0)
        self.assertEqual(self.api.inicio()["top"], [])
        self.assertEqual(self.api.listar_productos({"estado": "critico"})["cantidad"], 1)

    def test_identidad_tema_y_valores_invalidos(self):
        logo = self.base / "comercio.png"
        Image.new("RGB", (200, 200)).save(logo)
        datos = dict(comercio=" Casa Norte ", iva="10,5", margen="40", ruta_logo=str(logo))
        with patch("backend.dialogos.elegir", return_value=logo):
            imagen = self.api.elegir_logo()["imagen"]
        self.assertTrue(imagen.startswith("data:image/png;base64,"))
        self.api.cambiar_tema("light")
        guardado = self.api.guardar_configuracion(datos)
        self.assertEqual(guardado["logo"], imagen)
        self.assertEqual(guardado["comercio"], "Casa Norte")
        self.assertEqual(guardado["iva"], "10.5")
        self.assertEqual(InventarioAPI().informacion()["tema"], "light")
        for cambios in ({"comercio": "  "}, {"margen": "-1"}, {"iva": "no"}, {"ruta_logo": "inexistente.jpg"}):
            with self.assertRaises(ValueError):
                self.api.guardar_configuracion({**datos, **cambios})
        self.assertEqual(db.configuracion()["comercio"], "Casa Norte")
        self.assertEqual(db.obtener_producto("A")["precio_venta"], 10)

    def test_diseno_persistente_entre_procesos_y_en_copia(self):
        logo = self.base / "marca.png"
        Image.new("RGBA", (640, 320), "green").save(logo)
        png = "data:image/png;base64," + base64.b64encode(logo.read_bytes()).decode()
        inicial = self.api.informacion()["diseno"]
        self.assertEqual(inicial["comercio"], "Mi comercio")
        self.assertEqual(inicial["formato"], "80")
        self.assertEqual(inicial["acento"], "#6366f1")
        self.api.guardar_diseno({
            "comercio": "Casa Ñandú", "subtitulo": "Desde 1955", "logo": png, "tema": "system",
            "acento": "#0E8Bb1", "densidad": "compacta", "direccion": "Norte 123",
            "telefono": "555-0123", "cuit": "10-00000000-1", "pie": "Gracias\n¡Hasta pronto!",
            "formato": "58", **{k: False for k in inicial if k.startswith("mostrar_")},
        })
        logo.unlink()
        self.assertIsNone(self.api.guardar_diseno({"mostrar_logo": True}, False))
        guardado = self.api.guardar_diseno({"formato": "58"})
        self.assertTrue(guardado["mostrar_logo"])
        self.assertFalse(guardado["mostrar_descuento"])
        self.assertEqual(guardado["acento"], "#0e8bb1")
        self.assertEqual(guardado["logo"], png)
        self.assertEqual(db.configuracion()["comercio"], "Casa Ñandú")
        info = self.api.guardar_precios_predeterminados("10,5", "30")
        self.assertEqual((info["iva"], info["margen"]), ("10.5", "30"))
        self.assertEqual(info["diseno"], guardado)
        # Arrancar con otro intérprete descarta cualquier estado o caché de este proceso.
        resultado = subprocess.check_output([
            sys.executable, "-c",
            "import json; from backend import database as db; from backend.api import InventarioAPI; "
            "db.inicializar_db(); print(json.dumps(InventarioAPI().informacion()['diseno']))",
        ], cwd=Path(__file__).resolve().parents[1], env={**os.environ, "GESTOR_PRO_DATA_DIR": str(self.base)})
        self.assertEqual(json.loads(resultado), guardado)
        archivo = db.BACKUP_DIR / self.api.crear_copia()
        self.api.guardar_diseno({"logo": None, "tema": "light", "formato": "texto"})
        self.assertIsNone(InventarioAPI().informacion()["diseno"]["logo"])
        with patch("backend.dialogos.elegir", return_value=archivo):
            token = self.api.elegir_copia()["id"]
        self.assertEqual(self.api.restaurar_copia(token)["info"]["diseno"], guardado)

    def test_migrar_logo_y_quitar_sin_recuperar_el_anterior(self):
        logo = self.base / "anterior.jpg"
        Image.new("RGB", (200, 100)).save(logo)
        db.guardar_configuracion({"comercio": "Almacén Sur", "tema": "light", "logo": str(logo)})
        previo = self.api.informacion()["diseno"]
        self.assertEqual(previo["comercio"], "Almacén Sur")
        self.assertTrue(previo["logo"].startswith("data:image/png;base64,"))
        self.api.guardar_diseno({"densidad": "compacta"})
        logo.unlink()
        self.assertEqual(InventarioAPI().informacion()["diseno"]["logo"], previo["logo"])
        self.api.guardar_diseno({"logo": None})
        with patch("backend.preferencias._logo", return_value=previo["logo"]):
            self.assertIsNone(InventarioAPI().informacion()["diseno"]["logo"])

    def test_validar_diseno_sin_escrituras_parciales(self):
        previo = self.api.informacion()["diseno"]
        for campo, valor in [
            ("acento", "rojo"), ("tema", "auto"), ("densidad", "rápida"), ("formato", 80),
            ("logo", "data:image/svg+xml;base64,PHN2Zy8+"), ("logo", "data:image/png;base64,ZmFrZQ=="),
            ("mostrar_pago", "false"), ("mostrar_fecha", 1), ("comercio", "  "), ("pie", "x" * 501),
            ("iva", "100"), ("logo", "https://example.com/logo.png"),
        ]:
            with self.subTest(campo=campo, valor=valor), self.assertRaises(ValueError):
                self.api.guardar_diseno({"subtitulo": "Cambio parcial", campo: valor})
        self.assertEqual(self.api.informacion()["diseno"], previo)
        with self.assertRaises(ValueError):
            self.api.guardar_precios_predeterminados("10", "-5")
        self.assertEqual(self.api.informacion()["iva"], "21")

    def test_comprobante_personalizado_y_estado_de_venta(self):
        venta = db.registrar_ticket({"A": 2}, "Débito", "$", 1)
        ticket = self.api.datos_comprobante(venta["id"])
        self.assertEqual(ticket["venta"]["total"], 19)
        self.assertEqual(ticket["items"][0]["cantidad"], 2)
        ruta = self.base / "ticket.txt"
        texto = "Almacén Sur\nTOTAL $ 19,00\n¡Gracias!"
        with patch("backend.caja.destino", return_value=ruta):
            self.api.guardar_comprobante(venta["id"], texto)
            self.assertEqual(ruta.read_text(encoding="utf-8"), texto)
            db.anular_venta(venta["id"])
            with self.assertRaises(ValueError):
                self.api.guardar_comprobante(venta["id"], texto)
            self.api.guardar_comprobante(venta["id"], "ANULADO\n" + texto)
            self.assertEqual(ruta.read_text(encoding="utf-8"), "ANULADO\n" + texto)
        for numero in (True, 0, 999):
            with self.assertRaises(ValueError):
                self.api.datos_comprobante(numero)

    def test_restaurar_respalda_e_invalida_tickets_y_listas(self):
        self.assertIsNone(self.api.ultima_copia())
        archivo = db.BACKUP_DIR / self.api.crear_copia()
        self.assertTrue(self.api.ultima_copia())
        db.ajustar_stock("A", 5, "Reposición")
        db.guardar_configuracion({"comercio": "Cambio posterior"})
        ticket = self.api.cotizar_venta([{"codigo": "A", "cantidad": 1, "precio_venta": 10}],
                                         "Efectivo", "%", "0", "")
        lista = self.base / "prov.csv"
        lista.write_text("Codigo;Producto;Costo\nA;Test;9\n", encoding="utf-8")
        ventana = Mock()
        ventana.create_file_dialog.side_effect = [(str(lista),), (str(archivo),)]
        with patch("webview.windows", [ventana]):
            datos = self.api.elegir_lista_precios()
            lote = self.api.analizar_precios(datos["id"], "", datos["automatico"], False, "30")
            copia = self.api.elegir_copia()
        with self.assertRaises(ValueError):
            self.api.restaurar_copia("no autorizado")
        resultado = self.api.restaurar_copia(copia["id"])
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 3)
        self.assertEqual(resultado["info"]["comercio"], "Gestor Pro")
        with db.conectar(db.BACKUP_DIR / resultado["respaldo"]) as conn:
            self.assertEqual(conn.execute("SELECT stock_actual FROM productos WHERE codigo='A'").fetchone()[0], 8)
        with self.assertRaises(ValueError):
            self.api.confirmar_venta(ticket["token"])
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(lote["id"], ["A"])
        with self.assertRaises(ValueError):
            self.api.restaurar_copia(copia["id"])

    def test_copia_invalida_y_cierre(self):
        archivo = self.base / "invalido.db"
        archivo.write_bytes(b"no sqlite")
        with patch("backend.dialogos.elegir", return_value=archivo):
            token = self.api.elegir_copia()["id"]
        with self.assertRaises(ValueError):
            self.api.restaurar_copia(token)
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 3)
        ventana = Mock()
        ventana.create_confirmation_dialog.return_value = False
        with patch.object(db, "crear_backup", side_effect=OSError("falló")):
            self.assertFalse(self.api._respaldo_cierre(ventana))
        self.assertTrue(self.api._respaldo_cierre(ventana))
        self.assertEqual(len(list(db.BACKUP_DIR.glob("*cierre*.db"))), 1)

    def test_actualizaciones_opcionales_sin_red(self):
        self.assertFalse(self.api.informacion()["actualizaciones"])
        self.assertTrue(self.api.actualizar_al_iniciar(True))
        self.assertTrue(InventarioAPI().informacion()["actualizaciones"])
        self.assertFalse(self.api.actualizar_al_iniciar(False))
        with patch("updates.check_for_update", return_value={"version": "7.1.0"}) as consulta:
            self.assertEqual(self.api.buscar_actualizacion(), "7.1.0")
            consulta.assert_called_once_with(self.api.informacion()["version"], "Gestor-Pro-v7.exe")
        with self.assertRaises(ValueError):
            self.api.instalar_actualizacion("3.0.0")
