"""Acciones de mostrador. El decorador de InventarioAPI protege también este mixin."""
import json
from decimal import Decimal, InvalidOperation

if __package__:
    from . import database as db, comercial as com, dialogos
else:
    import database as db
    import comercial as com
    import dialogos


def porcentaje(valor):
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError("Ingresá un porcentaje válido.") from None
    if not numero.is_finite():
        raise ValueError("Ingresá un porcentaje válido.")
    return numero


def validar_cantidad(valor):
    if type(valor) is not int or not 0 <= valor <= 2**53 - 1:
        raise ValueError("Ingresá un entero mayor o igual a cero.")
    return valor


class GestionMixin:
    def preferencias_inventario(self, tipo, valores=None):
        if tipo not in ("columnas", "vistas"):
            raise ValueError("Preferencia de inventario desconocida.")
        with db.conectar() as conn:
            clave = f"inventario.{db._operador_movimiento(conn)[0]}.{tipo}"
            if valores is None:
                fila = conn.execute("SELECT valor FROM configuracion WHERE clave=?", (clave,)).fetchone()
                return json.loads(fila[0]) if fila else None
            if not isinstance(valores, list) or len(json.dumps(valores)) > 100000:
                raise ValueError("Revisá las preferencias de inventario.")
            conn.execute("INSERT OR REPLACE INTO configuracion VALUES(?,?)", (clave, json.dumps(valores)))

    def guardar_opciones_caja(self, datos):
        chips = [float(db.decimal_positivo(v)) for v in datos["chips"]]
        ajustes = {m: float(porcentaje(datos["ajustes"][m])) for m in db.PAGOS}
        if len(chips) > 8 or any(not 0 < v <= 100 for v in chips) or any(not -100 < v <= 100 for v in ajustes.values()):
            raise ValueError("Usá hasta 8 descuentos de 0 a 100% y ajustes mayores a −100% y hasta 100%.")
        config = {"chips": sorted(set(chips)), "ajustes": ajustes, "sonido": datos.get("sonido") is True}
        with db.conectar() as conn:
            conn.execute("INSERT OR REPLACE INTO configuracion VALUES('caja',?)", (json.dumps(config),))
        self._vaciar_caja()
        return config

    def favorito_caja(self, codigo, favorito):
        if type(favorito) is not bool:
            raise ValueError("Revisá la selección.")
        with db.conectar() as conn:
            if not conn.execute("UPDATE productos SET favorito=? WHERE codigo=? AND activo=1", (favorito, codigo)).rowcount:
                raise ValueError("Producto no disponible.")
        return favorito

    def editar_celda(self, codigo, campo, anterior, valor):
        if campo not in ("stock_actual", "stock_minimo", "precio_venta"):
            raise ValueError("No se puede editar este campo.")
        nuevo = float(db.dinero(valor)) if campo == "precio_venta" else validar_cantidad(valor)
        with db.conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            fila = conn.execute("SELECT * FROM productos WHERE codigo=? AND activo=1", (codigo,)).fetchone()
            if not fila or fila[campo] != anterior:
                raise ValueError("El producto cambió. Revisá el valor actualizado.")
            if campo == "stock_actual":
                if nuevo != anterior:
                    db._movimiento(conn, codigo, nuevo - fila[campo], "Edición rápida inline")
            else:
                conn.execute(f"UPDATE productos SET {campo}=? WHERE codigo=?", (nuevo, codigo))
        return nuevo

    def lote_productos(self, codigos, accion, valor=None):
        if not codigos or not isinstance(codigos, list) or len(set(codigos)) != len(codigos):
            raise ValueError("Revisá la selección.")
        if accion == "precio":
            cambio = porcentaje(valor)
            if not -100 <= cambio <= 10000:
                raise ValueError("Usá un porcentaje entre −100 y 10.000.")
        with db.conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            filas = []
            for codigo in codigos:
                p = conn.execute("SELECT * FROM productos WHERE codigo=? AND activo=1", (codigo,)).fetchone()
                if not p:
                    raise ValueError("La selección contiene productos inactivos o inexistentes.")
                if accion == "etiquetas":
                    filas.append({k: p[k] for k in ("codigo", "producto", "precio_venta")})
                elif accion == "precio":
                    precio = db.dinero(db.dinero(p["precio_venta"]) * (1 + cambio / 100))
                    conn.execute("UPDATE productos SET precio_venta=? WHERE codigo=?", (float(precio), codigo))
                elif accion in ("categoria", "proveedor") and isinstance(valor, str):
                    conn.execute(f"UPDATE productos SET {accion}=? WHERE codigo=?", (valor.strip(), codigo))
                elif accion == "favorito" and type(valor) is bool:
                    conn.execute("UPDATE productos SET favorito=? WHERE codigo=?", (valor, codigo))
                elif accion == "archivar":
                    conn.execute("UPDATE productos SET activo=0 WHERE codigo=?", (codigo,))
                else:
                    raise ValueError("Acción no válida.")
            return filas if accion == "etiquetas" else len(codigos)

    def listar_clientes(self):
        with db.conectar() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM clientes WHERE activo=1 ORDER BY nombre,id")]

    def guardar_cliente(self, datos):
        campos = ("nombre", "telefono", "documento", "direccion", "notas")
        valores = [datos.get(k, "").strip() for k in campos]
        if not valores[0] or any(len(v) > 500 for v in valores):
            raise ValueError("Ingresá el nombre y usá hasta 500 caracteres por campo.")
        with db.conectar() as conn:
            identificador = datos.get("id")
            if identificador is None:
                return conn.execute("INSERT INTO clientes(nombre,telefono,documento,direccion,notas) VALUES(?,?,?,?,?)",
                                    valores).lastrowid
            com.cliente(conn, identificador)
            conn.execute("UPDATE clientes SET nombre=?,telefono=?,documento=?,direccion=?,notas=? WHERE id=?",
                         (*valores, identificador))
            return identificador

    def ficha_cliente(self, identificador):
        with db.conectar() as conn:
            return {"cliente": com.cliente(conn, identificador),
                    "movimientos": [dict(r) for r in conn.execute(
                        "SELECT * FROM movimientos_cliente WHERE cliente_id=? ORDER BY id DESC", (identificador,))],
                    "ventas": [dict(r) for r in conn.execute(
                        "SELECT id,fecha_hora,medio_pago,anulada,total FROM ventas WHERE cliente_id=? ORDER BY id DESC",
                        (identificador,))]}

    def registrar_entrega(self, identificador, importe, medio="Efectivo"):
        monto = float(db.dinero(importe))
        if not monto or medio not in db.PAGOS:
            raise ValueError("Indicá un monto positivo y un medio de pago.")
        with db.conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            nombre = com.cliente(conn, identificador)["nombre"]
            com.cuenta(conn, identificador, -monto, "Entrega · " + medio)
            com.movimiento(conn, monto, "Entrega · " + nombre, medio)
            return com.cliente(conn, identificador)["saldo_deudor"]

    def guardar_presupuesto(self, lineas, tipo, descuento, cliente_id=None):
        with db.conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            nombre = com.cliente(conn, cliente_id)["nombre"] if cliente_id is not None else ""
            items = []
            for linea in lineas:
                p = conn.execute("SELECT * FROM productos WHERE codigo=? AND activo=1", (linea["codigo"],)).fetchone()
                cantidad = validar_cantidad(linea["cantidad"])
                if not p or not 0 < cantidad <= 1000000 or db.dinero(p["precio_venta"]) != db.dinero(linea["precio_venta"]):
                    raise ValueError("Revisá los productos, cantidades y precios actuales.")
                items.append(dict(codigo=p["codigo"], producto=p["producto"], cantidad=cantidad,
                                  precio_unitario=p["precio_venta"], total=float(db.dinero(p["precio_venta"]) * cantidad)))
            if not items:
                raise ValueError("Agregá productos al presupuesto.")
            montos = db.calcular_ticket(sum(db.dinero(i["total"]) for i in items), tipo, descuento or 0, "")
            detalle = {"items": items, "cliente_nombre": nombre, "descuento": float(montos["descuento"])}
            return conn.execute("""INSERT INTO presupuestos(fecha_hora,operador_id,cliente_id,detalle,total)
                VALUES(?,?,?,?,?)""", (db.ahora(), db._operador_movimiento(conn)[0], cliente_id,
                                      json.dumps(detalle, ensure_ascii=False), float(montos["total"]))).lastrowid

    def presupuestos(self):
        with db.conectar() as conn:
            return [{**dict(r), **json.loads(r["detalle"])} for r in conn.execute(
                "SELECT * FROM presupuestos ORDER BY id DESC")]

    def estado_caja(self, turno_id=None):
        with db.conectar() as conn:
            conn.execute("BEGIN")
            turno = conn.execute("SELECT * FROM sesiones_caja WHERE id=?", (turno_id,)).fetchone() if turno_id else com.abierta(conn)
            return {"turno": com.detalle_turno(conn, turno) if turno else None,
                    "cierres": [dict(r) for r in conn.execute(
                        "SELECT * FROM sesiones_caja WHERE estado='cerrada' ORDER BY id DESC")],
                    "entregas": conn.execute("""SELECT COALESCE(SUM(monto),0) FROM movimientos_caja
                        WHERE motivo LIKE 'Entrega · %' AND date(fecha_hora)=date(?)
                        AND venta_id IS NULL""", (db.ahora(),)).fetchone()[0]}

    def exportar_arqueo(self, turno_id):
        turno = self.estado_caja(turno_id)["turno"]
        if not turno:
            raise ValueError("Ese turno ya no existe.")
        ruta = dialogos.destino(f"Arqueo_{turno_id}.xlsx")
        if not ruta:
            return None
        if __package__:
            from .processor import exportar_arqueo
        else:
            from processor import exportar_arqueo
        exportar_arqueo(ruta, turno)
        return ruta.name

    def operar_caja(self, accion, importe, notas="", turno_id=None):
        monto = db.dinero(importe)
        with db.conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            turno = com.abierta(conn)
            if accion == "abrir" and not turno:
                return conn.execute("""INSERT INTO sesiones_caja(operador_id,fecha_apertura,monto_inicial,estado)
                    VALUES(?,?,?,'abierta')""", (db._operador_movimiento(conn)[0], db.ahora(), float(monto))).lastrowid
            if not turno or turno["id"] != turno_id:
                raise ValueError("La caja cambió. Volvé a revisar el turno.")
            if accion == "cerrar":
                esperado = com.detalle_turno(conn, turno)["efectivo_esperado"]
                conn.execute("""UPDATE sesiones_caja SET estado='cerrada',fecha_cierre=?,efectivo_esperado=?,
                    efectivo_real=?,diferencia=?,notas=? WHERE id=?""",
                    (db.ahora(), esperado, float(monto), float(monto - Decimal(str(esperado))), notas, turno_id))
            elif accion in ("ingreso", "egreso") and monto and notas.strip():
                com.movimiento(conn, float(monto) * (1 if accion == "ingreso" else -1), accion.title() + " · " + notas.strip())
            else:
                raise ValueError("Ingresá el importe y un motivo para el movimiento.")
            return turno_id
