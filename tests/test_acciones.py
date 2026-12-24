from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from backend import database as db
from backend.escritorio import EscritorioAPI


class AccionesTest(TestCase):
    def setUp(self):
        carpeta = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB_PATH", carpeta / "inventario.db"))
        self.enterContext(patch.object(db, "BACKUP_DIR", carpeta / "Backups"))
        db.inicializar_db(db.DB_PATH)
        db.importar_maestro([{"codigo": c, "producto": "Producto " + c,
                              "stock_actual": 5, "precio_venta": 100} for c in ("A", "B")])
        self.api = EscritorioAPI()

    def vender(self, cantidad=2):
        filas = [{"codigo": c, "precio_venta": 100, "cantidad": cantidad} for c in "AB"]
        precio = self.api.cotizar_venta(filas, "Débito", "%", "10", "")
        return self.api.confirmar_venta(precio["token"])["id"]

    def test_revertir_y_no_duplicar(self):
        venta = self.vender()
        token = self.api.anular_venta(venta)["token"]
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 5)
        self.api.deshacer_accion(token)
        self.assertEqual(self.api.inicio()["hoy"], 360)
        self.assertEqual(db.obtener_producto("B")["stock_actual"], 3)
        with self.assertRaises(ValueError):
            self.api.deshacer_accion(token)
        with db.conectar() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM movimientos_stock WHERE venta_id=?",
                                          (venta,)).fetchone()[0], 6)

    def test_si_falta_stock_no_revierte_parcialmente(self):
        venta = self.vender()
        token = self.api.anular_venta(venta)["token"]
        self.api.ajustar_stock("B", -5, "Rotura")
        with self.assertRaisesRegex(ValueError, "Stock insuficiente"):
            self.api.deshacer_accion(token)
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 5)
        self.assertEqual(self.api.inicio()["hoy"], 0)

    def test_deshacer_ajuste_archivo_y_vencimiento(self):
        token = self.api.ajustar_stock("A", 3, "Reposición")["token"]
        self.vender()
        self.api.deshacer_accion(token)
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 3)
        token = self.api.archivar_producto("A", True)["token"]
        self.api.deshacer_accion(token)
        self.assertTrue(db.obtener_producto("A")["activo"])
        token = self.api.archivar_producto("B", True)["token"]
        with patch("backend.acciones.monotonic", return_value=float("inf")), self.assertRaises(ValueError):
            self.api.deshacer_accion(token)
        self.assertFalse(db.obtener_producto("B")["activo"])

    def test_fallo_respaldo_o_confirmacion_sin_borrado(self):
        venta = self.vender()
        p = self.api.preparar_vaciado()
        for token, palabra in [("otro", "BORRAR"), (p["token"], "borrar"), (p["token"], "")]:
            with self.assertRaises(ValueError):
                self.api.vaciar_inventario(token, palabra)
        with patch.object(db, "crear_backup", side_effect=OSError("Sin espacio")), self.assertRaises(OSError):
            self.api.vaciar_inventario(p["token"], "BORRAR")
        self.assertEqual(len(db.items_venta(venta)), 2)
        p = self.api.preparar_vaciado()
        self.api.ajustar_stock("A", 1, "Reposición")
        with self.assertRaisesRegex(ValueError, "cambiaron"):
            self.api.vaciar_inventario(p["token"], "BORRAR")
        self.assertEqual(len(db.buscar_productos()), 2)

    def test_respaldo_vaciado_reinicio_restauracion(self):
        self.api.guardar_diseno({"tema": "light", "pie": "Gracias", "acento": "#123456"})
        self.api.guardar_operador({"rol": "vendedor", "nombre": "Ana"})
        venta = self.vender()
        token = self.api.ajustar_stock("A", 4, "Reposición")["token"]
        p = self.api.preparar_vaciado()
        resultado = self.api.vaciar_inventario(p["token"], "BORRAR")
        with self.assertRaises(ValueError):
            self.api.deshacer_accion(token)
        nueva = EscritorioAPI()
        self.assertEqual(nueva.inicio()["ventas_mes"], 0)
        self.assertEqual(db.buscar_productos(incluir_archivados=True), [])
        self.assertEqual(nueva.informacion()["diseno"]["pie"], "Gracias")
        self.assertEqual(len(nueva.sesion()["operadores"]), 2)
        self.assertEqual(nueva.listar_respaldos()[0]["nombre"], resultado["respaldo"])
        with self.assertRaises(ValueError):
            nueva.restaurar_respaldo("../inventario.db")
        nueva.restaurar_respaldo(resultado["respaldo"])
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 7)
        self.assertEqual(len(db.items_venta(venta)), 2)
        self.assertEqual(nueva.inicio()["hoy"], 360)

    def test_vendedor_sin_acceso_a_respaldo_ni_tokens_ajenos(self):
        self.api.guardar_operador({"rol": "vendedor", "nombre": "Ana"})
        vendedor = next(p for p in self.api.sesion()["operadores"] if p["rol"] == "vendedor")
        token = self.api.anular_venta(self.vender())["token"]
        p = self.api.preparar_vaciado()
        self.api.cambiar_operador(vendedor["id"])
        with self.assertRaises((PermissionError, ValueError)):
            self.api.deshacer_accion(token)
        for fn, args in [(self.api.listar_respaldos, ()), (self.api.preparar_vaciado, ()),
                         (self.api.restaurar_respaldo, ("inventario.db",)),
                         (self.api.vaciar_inventario, (p["token"], "BORRAR"))]:
            with self.assertRaises(PermissionError):
                fn(*args)
        self.assertEqual(len(db.buscar_productos()), 2)

    def test_editar_pin_y_nombre_sin_dividir_ventas(self):
        api = self.api
        jefe = api.guardar_operador({"nombre": "Sara", "rol": "dueno", "pin": "0123"})["activo"]
        self.vender(1)
        editado = {"id": jefe["id"], "nombre": "S. Gómez", "rol": "dueno"}
        api.guardar_operador(editado)
        self.vender(1)
        hoy = api.informacion()["hoy"]
        datos = api.historial_ventas({"desde": hoy, "hasta": hoy, "orden": "operador_nombre"})
        self.assertEqual([v["operador_nombre"] for v in datos["ventas"]], ["S. Gómez", "Sara"])
        self.assertEqual(len(datos["resumen"]["por_operador"]), 1)
        self.assertEqual(datos["resumen"]["por_operador"][0]["confirmadas"], 2)
        otra = EscritorioAPI()
        with self.assertRaises(ValueError):
            otra.cambiar_operador(jefe["id"], "1234")
        otra.cambiar_operador(jefe["id"], "0123")
        otra.guardar_operador({**editado, "pin": ""})
        self.assertTrue(EscritorioAPI().cambiar_operador(jefe["id"])["admin"])

    def test_general_restringido_y_perfil_inactivo(self):
        api = self.api
        general = api.sesion()["activo"]["id"]
        jefe = api.guardar_operador({"nombre": "Sara", "rol": "dueno", "pin": "1234"})["activo"]
        datos = {"nombre": "Leo", "rol": "vendedor"}
        perfiles = api.guardar_operador(datos)["operadores"]
        leo = next(p for p in perfiles if p["nombre"] == "Leo")
        api.guardar_operador({**datos, "id": leo["id"], "activo": False})
        api.ocultar_costos_vendedor(True)
        venta = self.vender()
        with self.assertRaises(ValueError):
            api.cambiar_operador(leo["id"])
        api.cambiar_operador(general)
        self.assertFalse(api.sesion()["admin"])
        self.assertNotIn("costo_unitario", api.datos_comprobante(venta)["items"][0])
        self.assertNotIn("costo_unitario", api.detalle_venta(venta)[0])
        self.assertNotIn("costo_actual", api.listar_productos({})["productos"][0])
        for fn in (api.inicio, api.crear_copia, api.perfiles_precios):
            with self.assertRaises(PermissionError):
                fn()
        api.cambiar_operador(jefe["id"], "1234")
        api.guardar_operador({**datos, "id": leo["id"], "activo": True})
        self.assertEqual(api.cambiar_operador(leo["id"])["activo"]["id"], leo["id"])
