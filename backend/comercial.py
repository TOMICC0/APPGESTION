"""Liquidación de cobros, cuenta corriente y libro de caja, en la transacción del ticket."""
import json
from decimal import Decimal

if __package__:
    from . import database as db
else:
    import database as db

FIADO = "Cuenta corriente"
MIXTO = "Pago mixto"


def opciones(conn):
    row = conn.execute("SELECT valor FROM configuracion WHERE clave='caja'").fetchone()
    return json.loads(row[0]) if row else {
        "chips": [5, 10, 15, 20], "ajustes": dict.fromkeys(db.PAGOS, 0), "sonido": False}


def distribuir(base, pago, ajustes, mixto=None):
    """El primer importe mixto es lo que efectivamente se recibe, ya ajustado."""
    def factor(medio):
        return 1 + Decimal(str(ajustes.get(medio, 0))) / 100

    if pago != MIXTO:
        return {pago: db.dinero(base * factor(pago))}
    primero, segundo, monto = (mixto or {}).get("primero"), (mixto or {}).get("segundo"), (mixto or {}).get("monto")
    if primero not in db.PAGOS or segundo not in db.PAGOS or primero == segundo:
        raise ValueError("Elegí dos medios de pago distintos.")
    monto = db.dinero(monto)
    resto = base - db.dinero(monto / factor(primero))
    if monto <= 0 or resto <= 0 or not db.dinero(resto * factor(segundo)):
        raise ValueError("El primer pago debe dejar saldo para el segundo medio.")
    return {primero: monto, segundo: db.dinero(resto * factor(segundo))}


def calcular(conn, subtotal, tipo, descuento, pago, recibido, mixto):
    importes = db.calcular_ticket(subtotal, tipo, descuento, pago)
    pagos = distribuir(importes["total"], pago, opciones(conn)["ajustes"], mixto)
    total = sum(pagos.values())
    importes["ajuste_pago"] = total - importes["total"]
    importes["total"] = total
    if pago == "Efectivo":
        importes["recibido"] = total if recibido is None else db.dinero(recibido)
        importes["vuelto"] = max(Decimal(0), importes["recibido"] - total)
    return importes, {k: float(v) for k, v in pagos.items()}


def cliente(conn, identificador):
    if type(identificador) is not int or identificador <= 0:
        raise ValueError("Seleccioná un cliente para registrar la operación.")
    row = conn.execute("SELECT * FROM clientes WHERE id=? AND activo=1", (identificador,)).fetchone()
    if not row:
        raise ValueError("El cliente ya no está activo.")
    return dict(row)


def cuenta(conn, identificador, monto, motivo, venta_id=None):
    saldo = db.dinero(cliente(conn, identificador)["saldo_deudor"]) + Decimal(str(monto))
    if saldo < 0:
        raise ValueError("El importe supera la deuda pendiente. Revisá los pagos del cliente.")
    conn.execute("UPDATE clientes SET saldo_deudor=? WHERE id=?", (float(saldo), identificador))
    conn.execute("""INSERT INTO movimientos_cliente(cliente_id,fecha_hora,operador_id,monto,motivo,venta_id)
        VALUES(?,?,?,?,?,?)""", (identificador, db.ahora(), db._operador_movimiento(conn)[0], monto, motivo, venta_id))


def abierta(conn):
    return conn.execute("SELECT * FROM sesiones_caja WHERE estado='abierta'").fetchone()


def movimiento(conn, monto, motivo, medio="Efectivo", venta_id=None):
    turno = abierta(conn)
    conn.execute("""INSERT INTO movimientos_caja(sesion_id,fecha_hora,operador_id,monto,motivo,venta_id,medio)
        VALUES(?,?,?,?,?,?,?)""", (turno["id"] if turno else None, db.ahora(), db._operador_movimiento(conn)[0],
                                    monto, motivo, venta_id, medio))


def contabilizar(conn, venta_id, motivo):
    venta = conn.execute("SELECT * FROM ventas WHERE id=?", (venta_id,)).fetchone()
    signo = -1 if venta["anulada"] else 1
    pagos = json.loads(venta["pagos"]) if venta["pagos"] else {venta["medio_pago"]: venta["total"]}
    for medio, monto in pagos.items():
        if medio == FIADO:
            cuenta(conn, venta["cliente_id"], signo * monto, motivo, venta_id)
        else:
            movimiento(conn, signo * monto, motivo, medio, venta_id)


def detalle_turno(conn, turno):
    filas = [dict(r) for r in conn.execute("""SELECT m.*, o.nombre operador FROM movimientos_caja m
        JOIN operadores o ON m.operador_id=o.id WHERE sesion_id=? ORDER BY m.id DESC""", (turno["id"],))]
    totales = {}
    for fila in filas:
        medio = fila["medio"]
        totales[medio] = totales.get(medio, Decimal(0)) + Decimal(str(fila["monto"]))
    esperado = db.dinero(turno["monto_inicial"]) + totales.get("Efectivo", 0)
    return {**turno, "movimientos": filas, "efectivo_esperado": float(esperado),
            "totales": {k: float(v) for k, v in totales.items()}}
