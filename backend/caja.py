"""Caja Rápida. El cálculo y el registro transaccional pertenecen a database."""
from __future__ import annotations

from datetime import date
from uuid import uuid4

if __package__:
    from . import database as db
    from .dialogos import destino
else:
    import database as db
    from dialogos import destino


def _moneda(valor):
    if valor is None:
        return "—"
    importe = f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"$ {importe}"


def _venta_comprobante(venta_id):
    if type(venta_id) is not int or not 0 < venta_id <= 2**53 - 1:
        raise ValueError("Elegí un número de ticket válido.")
    with db.conectar() as conn:
        venta = conn.execute("SELECT * FROM ventas WHERE id=?", (venta_id,)).fetchone()
    if not venta:
        raise ValueError("El ticket ya no está en la base activa.")
    return dict(venta)


def _comprobante(venta_id):
    venta = _venta_comprobante(venta_id)
    lineas = [
        db.configuracion()["comercio"],
        f"Ticket #{venta_id} · {venta['fecha_hora'].replace('T', ' ')}",
        f"Medio de pago: {venta['medio_pago']}",
        "ANULADO" if venta["anulada"] else "Comprobante de venta", "",
    ]
    for item in db.items_venta(venta_id):
        lineas.append(f"{item['cantidad']} × {item['producto']} ({item['codigo']})  {_moneda(item['total'])}")
    lineas.extend(("", f"Descuento: {_moneda(venta['descuento'])}", f"TOTAL: {_moneda(venta['total'])}"))
    if venta["recibido"] is not None:
        lineas.extend((f"Recibido: {_moneda(venta['recibido'])}", f"Vuelto: {_moneda(venta['vuelto'])}"))
    return "\n".join(lineas) + "\n"


class CajaMixin:
    _cotizacion = None

    def _vaciar_caja(self):
        self._cotizacion = None

    def catalogo_caja(self):
        with self._lock:
            campos = ("codigo", "producto", "stock_actual", "stock_minimo", "precio_venta", "codigo_barras", "favorito")
            productos = [{c: p[c] for c in campos} for p in db.buscar_productos()]
            cantidad, total = db.resumen_ventas_hoy()
            with db.conectar() as conn:
                recientes = [dict(r) for r in conn.execute(
                    "SELECT id,total,fecha_hora FROM ventas WHERE anulada=0 ORDER BY id DESC LIMIT 3")]
        return {"productos": productos, "recientes": recientes, "hoy": {"cantidad": cantidad, "total": total}}

    def cotizar_venta(self, lineas, pago, tipo, descuento, recibido, opciones=None):
        """Calcula la vista previa con los precios en pantalla. SQLite los revalida al cobrar."""
        with self._lock:
            self._vaciar_caja()
            if not isinstance(lineas, list) or not lineas or pago not in (*db.PAGOS, db.com.MIXTO, db.com.FIADO):
                raise ValueError("Agregá productos y elegí un medio de pago.")
            carrito, precios, importes = {}, {}, []
            for linea in lineas:
                if not isinstance(linea, dict) or not isinstance(linea.get("codigo"), str):
                    raise ValueError("Revisá los códigos del ticket.")
                codigo = db._normalizar_codigo(linea.get("codigo"))
                cantidad = linea.get("cantidad")
                if not codigo or codigo in carrito:
                    raise ValueError("Revisá los códigos del ticket.")
                if type(cantidad) is not int or not 0 < cantidad <= 1_000_000:
                    raise ValueError("La cantidad debe ser un entero positivo de hasta 1.000.000.")
                carrito[codigo] = cantidad
                precios[codigo] = db.dinero(linea.get("precio_venta"))
                importes.append(db.dinero(precios[codigo] * cantidad))

            descuento = 0 if descuento == "" else descuento
            if recibido == "" or pago != "Efectivo":
                recibido = None
            opciones = opciones or {}
            cliente_id = opciones.get("cliente_id")
            mixto = opciones.get("mixto")
            with db.conectar() as conn:
                if cliente_id is not None or pago == db.com.FIADO:
                    db.com.cliente(conn, cliente_id)
                montos, pagos = db.com.calcular(conn, sum(importes), tipo, descuento, pago, recibido, mixto)
            faltante = 0
            if montos["recibido"] is not None:
                faltante = max(0, montos["total"] - montos["recibido"])
            token = None
            if not faltante:
                token = uuid4().hex
                self._cotizacion = (token, {
                    "cliente_id": cliente_id, "mixto": mixto, "pagos_esperados": pagos,
                    "presupuesto_id": opciones.get("presupuesto_id"),
                    "carrito": carrito, "pago": pago, "tipo": tipo,
                    "descuento": descuento, "recibido": recibido, "precios_esperados": precios,
                })
            return {
                **{k: float(v) if v is not None else None for k, v in montos.items()},
                "pagos": pagos, "importes": [float(i) for i in importes], "faltante": float(faltante), "token": token,
            }

    def confirmar_venta(self, token):
        with self._lock:
            if not self._cotizacion or token != self._cotizacion[0]:
                raise ValueError("El ticket cambió o ya se cobró. Revisá la venta antes de continuar.")
            # Consumir la vista previa una sola vez, incluso ante dos clics simultáneos.
            _, parametros = self._cotizacion
            self._vaciar_caja()
            return db.registrar_ticket(**parametros)

    def datos_comprobante(self, venta_id):
        with self._lock:
            return {"venta": _venta_comprobante(venta_id), "items": db.items_venta(venta_id)}

    def guardar_comprobante(self, venta_id, texto=None):
        with self._lock:
            if texto is None:
                texto = _comprobante(venta_id)
            else:
                venta = _venta_comprobante(venta_id)
                if not isinstance(texto, str) or not texto.strip() or "\0" in texto:
                    raise ValueError("Revisá el contenido del comprobante.")
                if venta["anulada"] and "ANULADO" not in texto.splitlines():
                    raise ValueError("La venta fue anulada. Volvé a abrir el ticket.")
        ruta = destino(f"Comprobante_{venta_id}_{date.today().isoformat()}.txt")
        if not ruta:
            return None
        ruta.write_text(texto, encoding="utf-8")
        return ruta.name
