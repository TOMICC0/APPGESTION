import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pandas as pd
from backend import database as db, precios, processor
from backend.escritorio import EscritorioAPI


class ComercialTest(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(db, "DB_PATH", self.base / "inventario.db"))
        self.enterContext(patch.object(db, "BACKUP_DIR", self.base / "Backups"))
        self.enterContext(patch.object(precios, "REPORT_DIR", self.base))
        db.inicializar_db(db.DB_PATH)
        db.importar_maestro([dict(codigo="A", producto="Martillo carpintero", stock_actual=10,
                                  stock_minimo=2, costo_actual=50, precio_venta=100)])
        self.api = EscritorioAPI()
        self.lineas = [dict(codigo="A", cantidad=2, precio_venta=100)]
        self.cliente = self.api.guardar_cliente({"nombre": "Juan"})

    def cobrar(self, pago, **opciones):
        previo = self.api.cotizar_venta(self.lineas, pago, "%", "", "", opciones)
        ticket = self.api.confirmar_venta(previo["token"])
        self.assertEqual(previo["total"], ticket["total"])
        return ticket["id"]

    def lista(self, modo, codigo=" a ", enlaces=None):
        archivo = self.base / "lista.xlsx"
        pd.DataFrame([
            ["Lista 1", "", "", "", "", ""], [""] * 6, [" cóD. ", "Descripción", " p_costo ", " cant. ", "Punto_Pedido", "EAN"],
            [codigo, "Martillo carpintero", "$ 1.450,50", 6, 3, "000123"],
            [" b ", "Pala", "1,450.50", 4, 2, "00222"], ["Total", "", "2901", "", "", ""],
        ]).to_excel(archivo, header=False, index=False)
        info = self.api._leer_lista(archivo)
        self.assertEqual(info["cantidad"], 2)
        self.api.guardar_perfil_precios(info["id"], "Proveedor", info["automatico"])
        return self.api.analizar_precios(info["id"], "Proveedor", info["automatico"], False, "10", modo, enlaces)

    def test_stock_tres_modos_y_deshacer(self):
        for modo, total in [("mantener", 10), ("sumar", 16), ("reemplazar", 6)]:
            with self.subTest(modo=modo):
                datos = self.lista(modo)
                self.assertEqual(datos["filas"][0]["Stock nuevo"], total)
                self.api.aplicar_precios(datos["id"], ["A"])
                p = db.obtener_producto("A")
                self.assertEqual((p["stock_actual"], p["costo_actual"], p["codigo_barras"]), (total, 1450.5, "000123"))
                self.assertEqual(p["stock_minimo"], 2 if modo == "mantener" else 3)
                self.api.deshacer_precios()
                p = db.obtener_producto("A")
                self.assertEqual((p["stock_actual"], p["stock_minimo"], p["codigo_barras"]), (10, 2, ""))
        with db.conectar() as c:
            cambios = c.execute("SELECT * FROM movimientos_stock WHERE motivo LIKE 'Importación%'").fetchall()
            self.assertEqual([m["cantidad"] for m in cambios], [6, -4])
            self.assertTrue(all(m["operador_id"] == self.api.sesion()["activo"]["id"] for m in cambios))

    def test_vinculacion_y_alta_con_stock(self):
        datos = self.lista("sumar", "X")
        self.assertEqual(datos["filas"][0]["Sugerencia"], "A")
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(datos["id"], ["X"])
        datos = self.lista("sumar", "X", {"X": "A"})
        self.api.aplicar_precios(datos["id"], ["X", "B"])
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 16)
        self.assertEqual(db.obtener_producto("B")["stock_actual"], 4)
        self.assertIsNone(db.obtener_producto("X"))
        self.assertEqual(self.api.listar_productos({"buscar":"00222"})["cantidad"], 1)
        self.api.deshacer_precios()
        self.assertFalse(db.obtener_producto("B")["activo"])
        self.assertEqual(db.obtener_producto("B")["stock_actual"], 0)

    def test_encabezado_csv_y_pdf(self):
        archivo = self.base / "lista.csv"
        archivo.write_text("Título\n" * 14 + "ref;Producto;Precio Unitario;Disp\nabc;Pala;1450.50;5\n")
        self.assertEqual(processor.leer_lista(archivo).iloc[0]["stock"], 5)
        with patch("pdfplumber.open") as pdf:
            hoja = pdf.return_value.__enter__.return_value
            hoja.pages = [hoja]
            hoja.extract_tables.return_value = [[["Lista"], ["Art.", "ITEM", "Neto", "Qty"], ["ABC", "Pala", "5", "2"]]]
            self.assertEqual(processor.leer_lista("lista.pdf").iloc[0]["stock"], 2)

    def test_deshacer_no_pisa_ventas(self):
        datos = self.lista("sumar")
        self.api.aplicar_precios(datos["id"], ["A"])
        db.registrar_venta("A", 2)
        self.api.deshacer_precios()
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 8)
        datos = self.lista("reemplazar")
        db.ajustar_stock("A", 1, "Reposición")
        with self.assertRaises(ValueError):
            self.api.aplicar_precios(datos["id"], ["A"])

    def test_inline_y_lote_atomico(self):
        self.api.editar_celda("A", "stock_actual", 10, 7)
        with self.assertRaises(ValueError):
            self.api.editar_celda("A", "stock_actual", 10, 5)
        self.api.editar_celda("A", "stock_minimo", 2, 6)
        self.api.editar_celda("A", "precio_venta", 100, 50)
        with db.conectar() as c:
            self.assertEqual(c.execute("SELECT motivo FROM movimientos_stock").fetchone()[0], "Edición rápida inline")
        with self.assertRaises(ValueError):
            self.api.lote_productos(["A","X"], "precio", "10")
        self.api.lote_productos(["A"], "precio", "-5")
        self.api.lote_productos(["A"], "favorito", True)
        self.assertEqual(self.api.listar_productos({"favoritos":True, "solo_codigos":True})["codigos"], ["A"])
        self.assertEqual(self.api.lote_productos(["A"], "etiquetas")[0]["precio_venta"], 47.5)
        self.api.lote_productos(["A"], "archivar")
        self.assertFalse(self.api.catalogo_caja()["productos"])

    def test_mixto_con_ajustes_y_arqueo(self):
        config = self.api.informacion()["caja"]
        config["ajustes"].update({"Efectivo": -10, "Crédito": 10})
        self.api.guardar_opciones_caja(config)
        turno = self.api.operar_caja("abrir", 50)
        with self.assertRaises(ValueError):
            self.api.operar_caja("abrir", 50)
        self.api.operar_caja("egreso", 15, "Flete", turno)
        self.api.operar_caja("ingreso", 10, "Cambio", turno)
        venta = self.cobrar("Pago mixto", mixto=dict(primero="Efectivo", segundo="Crédito", monto=45))
        detalle = self.api.datos_comprobante(venta)["venta"]
        self.assertEqual(json.loads(detalle["pagos"]), {"Efectivo": 45, "Crédito": 165})
        self.assertEqual(detalle["total"], 210)
        self.assertEqual(self.api.inicio()["top"][0]["facturado"], 210)
        token = self.api.anular_venta(venta)["token"]
        self.assertEqual(self.api.estado_caja()["turno"]["efectivo_esperado"], 45)
        self.api.deshacer_accion(token)
        self.api.operar_caja("cerrar", 89.75, "", turno)
        self.assertEqual(self.api.estado_caja(turno)["turno"]["diferencia"], -.25)

    def test_fiado_entrega_y_anulacion(self):
        self.api.operar_caja("abrir", 0)
        with self.assertRaises(ValueError):
            self.cobrar("Cuenta corriente")
        venta = self.cobrar("Cuenta corriente", cliente_id=self.cliente)
        token = self.api.anular_venta(venta)["token"]
        self.assertEqual(self.api.listar_clientes()[0]["saldo_deudor"], 0)
        self.api.deshacer_accion(token)
        self.assertEqual(self.api.registrar_entrega(self.cliente, 90), 110)
        self.assertEqual(self.api.estado_caja()["turno"]["efectivo_esperado"], 90)
        with self.assertRaises(ValueError):
            self.api.registrar_entrega(self.cliente, 120)
        with self.assertRaises(ValueError):
            self.api.anular_venta(venta)
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 8)
        self.assertEqual(db.resumen_ventas_hoy(), (1, 200))

    def test_presupuesto_convertible_una_vez(self):
        numero = self.api.guardar_presupuesto(self.lineas, "%", 0, self.cliente)
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 10)
        venta = self.cobrar("Efectivo", presupuesto_id=numero)
        self.assertEqual(self.api.presupuestos()[0]["venta_id"], venta)
        with self.assertRaises(ValueError):
            self.cobrar("Efectivo", presupuesto_id=numero)
        self.assertEqual(db.obtener_producto("A")["stock_actual"], 8)

    def test_respaldo_y_migracion_repetida(self):
        self.api.operar_caja("abrir", 100)
        self.cobrar("Cuenta corriente", cliente_id=self.cliente)
        self.api.guardar_presupuesto(self.lineas, "%", 0, self.cliente)
        self.api.registrar_entrega(self.cliente, 150)
        copia = self.api.vaciar_inventario(self.api.preparar_vaciado()["token"],"BORRAR")
        self.assertEqual(self.api.listar_clientes()[0]["saldo_deudor"], 0)
        self.api.restaurar_respaldo(copia["respaldo"])
        db.inicializar_db()
        db.inicializar_db()
        self.assertEqual(self.api.estado_caja()["turno"]["efectivo_esperado"], 250)
        self.assertEqual(self.api.listar_clientes()[0]["saldo_deudor"], 50)
        self.assertEqual(len(self.api.presupuestos()), 1)

    def test_guardar_vistas_por_operador(self):
        self.api.preferencias_inventario("columnas", ["marca", "unidad"])
        self.assertEqual(EscritorioAPI().preferencias_inventario("columnas"), ["marca", "unidad"])
        self.api.guardar_operador({"rol": "vendedor", "nombre": "Lea"})
        self.api.cambiar_operador(2)
        self.assertIsNone(self.api.preferencias_inventario("columnas"))

    def test_ajuste_medio_de_pago_y_cierre_excel(self):
        from openpyxl import load_workbook
        opciones = self.api.informacion()["caja"]
        opciones["ajustes"]["Efectivo"] = "-10"
        self.api.guardar_opciones_caja(opciones)
        turno = self.api.operar_caja("abrir", 0)
        previo = self.api.cotizar_venta(self.lineas, "Efectivo", "%", "5", "200")
        self.assertEqual((previo["total"], previo["vuelto"], previo["ajuste_pago"]), (171, 29, -19))
        self.api.confirmar_venta(previo["token"])
        self.api.operar_caja("cerrar", 171, "OK", turno)
        ruta = self.base / "arqueo.xlsx"
        with patch("backend.gestion.dialogos.destino", return_value=ruta):
            self.api.exportar_arqueo(turno)
        libro = load_workbook(ruta, read_only=True)
        try:
            self.assertEqual(libro["Arqueo"]["F2"].value, 171)
            self.assertEqual(libro["Movimientos"]["F2"].value, 171)
            self.assertEqual(libro["Por medio"]["B2"].value, 171)
        finally:
            libro.close()

    def test_vendedor(self):
        self.api.guardar_operador({"rol":"vendedor","nombre":"Leo"})
        self.api.ocultar_costos_vendedor(True)
        self.api.cambiar_operador(2)
        for accion,args in [(self.api.inicio,()), (self.api.editar_celda,("A","precio_venta",100,50)),
                            (self.api.lote_productos,(["A"],"precio",20)), (self.api.guardar_opciones_caja,({},))]:
            with self.assertRaises(PermissionError):
                accion(*args)
        self.api.favorito_caja("A", True)
        self.assertNotIn("costo_actual", self.api.listar_productos({})["productos"][0])
        self.assertNotIn("costo_unitario", self.api.datos_comprobante(self.cobrar("Débito"))["items"][0])
