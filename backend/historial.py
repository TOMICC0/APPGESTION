"""Consultas, anulación y cierre de caja del historial de ventas."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

if __package__:
    from . import database as db
    from .dialogos import destino
else:
    import database as db
    from dialogos import destino


def _consultar(filtros):
    pago = filtros.get("pago", "Todos")
    if pago not in ("Todos", *db.PAGOS, db.com.MIXTO, db.com.FIADO, "Sin especificar"):
        raise ValueError("Seleccioná un medio de pago válido.")
    ticket = str(filtros.get("consulta", "")).strip().removeprefix("#")
    try:
        desde = date.fromisoformat(filtros["desde"])
        hasta = date.fromisoformat(filtros["hasta"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Completá ambas fechas con valores válidos.") from None
    if hasta == date.max:
        raise ValueError("La fecha final debe ser anterior al 31/12/9999.")
    ventas = db.buscar_ventas(desde.isoformat(), hasta.isoformat(), pago, ticket)
    operador_id = filtros.get("operador_id", "Todos")
    if operador_id != "Todos":
        if type(operador_id) is not int or not 0 < operador_id <= 2**53 - 1:
            raise ValueError("Seleccioná un operador válido.")
        ventas = [v for v in ventas if v.get("operador_id") == operador_id]
    return ventas


def _validar_id(venta_id):
    if type(venta_id) is not int or not 0 < venta_id <= 2**53 - 1:
        raise ValueError("Seleccioná un ticket válido.")


class HistorialMixin:
    def historial_ventas(self, filtros):
        with self._lock:
            ventas = _consultar(filtros)
        orden = filtros.get("orden", "fecha_hora")
        if orden not in ("id", "fecha_hora", "medio_pago", "operador_nombre", "cantidad", "total", "anulada"):
            raise ValueError("Columna de orden inválida.")
        descendente = filtros.get("descendente", orden == "fecha_hora")
        # La consulta de v3 ya devuelve los tickets más recientes primero.
        if orden != "fecha_hora" or not descendente:
            def clave(venta):
                valor = venta[orden]
                if orden == "anulada":
                    return "Anulada" if valor else "Confirmada"
                return valor.casefold() if isinstance(valor, str) else valor
            ventas.sort(key=clave, reverse=bool(descendente))

        limite = max(1, min(100, int(filtros.get("limite", 25))))
        paginas = max(1, (len(ventas) + limite - 1) // limite)
        pagina = max(1, min(paginas, int(filtros.get("pagina", 1))))
        inicio = (pagina - 1) * limite
        confirmadas = [v for v in ventas if not v["anulada"]]
        total = sum(Decimal(str(v["total"])) for v in confirmadas)
        por_operador = {}
        for venta in ventas:
            operador_id = venta.get("operador_id")
            operador_nombre = venta.get("operador_nombre") or "General"
            grupo = por_operador.setdefault(operador_id, {"operador_id": operador_id,
                "operador_nombre": operador_nombre, "cantidad": 0, "confirmadas": 0,
                "anuladas": 0, "facturado": Decimal(0)})
            grupo["cantidad"] += 1
            if venta["anulada"]:
                grupo["anuladas"] += 1
            else:
                grupo["confirmadas"] += 1
                grupo["facturado"] += Decimal(str(venta["total"]))
        resumen_operadores = sorted((dict(g, facturado=float(g["facturado"]))
            for g in por_operador.values()), key=lambda g: (g["operador_nombre"].casefold(), g["operador_id"] or 0))
        return {
            "ventas": ventas[inicio:inicio + limite],
            "cantidad": len(ventas), "pagina": pagina, "paginas": paginas,
            "resumen": {
                "confirmadas": len(confirmadas), "anuladas": len(ventas) - len(confirmadas),
                "facturado": float(total), "por_operador": resumen_operadores,
            },
        }

    def detalle_venta(self, venta_id):
        _validar_id(venta_id)
        with self._lock:
            items = db.items_venta(venta_id)
        if not items:
            raise ValueError("No se encontró ese ticket. Actualizá el historial.")
        return items

    def anular_venta(self, venta_id):
        _validar_id(venta_id)
        with self._lock:
            db.anular_venta(venta_id)
        return {"id": venta_id, "anulada": True}

    def exportar_cierre(self, filtros):
        # El cierre comprende todas las coincidencias, incluso las de otras páginas.
        with self._lock:
            ventas = _consultar(filtros)
        if not ventas:
            raise ValueError("No hay ventas para los filtros seleccionados.")
        ruta = destino(f"Cierre_de_Caja_{date.today().isoformat()}.xlsx")
        if not ruta:
            return None
        if __package__:
            from .processor import exportar_cierre
        else:
            from processor import exportar_cierre
        exportar_cierre(ruta, ventas)
        return ruta.name
