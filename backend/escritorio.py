"""Consultas de presentación y recepción de archivos de Windows."""
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4
import json

from .api import InventarioAPI
from .acciones import AccionesMixin
from . import database as db


class EscritorioAPI(AccionesMixin, InventarioAPI):
    _pendiente = None

    def inicio(self):
        with self._lock, db.conectar() as conn:
            datos = super().inicio()
            hoy = date.today()
            fin = (hoy + timedelta(days=1)).isoformat()
            datos["tickets"] = dict(conn.execute("""
                SELECT substr(fecha_hora,1,10), COUNT(*) FROM ventas
                WHERE anulada=0 AND fecha_hora>=? AND fecha_hora<? GROUP BY 1
            """, (datos["dias"][0][0], fin)))
            datos["ganancias"] = dict(conn.execute("""
                SELECT substr(v.fecha_hora,1,10), SUM(v.total-c.costo) FROM ventas v JOIN (
                    SELECT venta_id,SUM(costo_unitario*cantidad) costo FROM venta_items GROUP BY venta_id
                ) c ON c.venta_id=v.id WHERE v.anulada=0 AND v.fecha_hora>=? AND v.fecha_hora<? GROUP BY 1
            """, (datos["dias"][0][0], fin)))
            datos["capital"], datos["potencial"] = conn.execute("""
                SELECT COALESCE(SUM(stock_actual*costo_actual),0),
                       COALESCE(SUM(stock_actual*(precio_venta-costo_actual)),0)
                FROM productos WHERE activo=1""").fetchone()
            # Prorratear los descuentos sobre cada subtotal, incluidos tickets antiguos.
            ingresos = dict(conn.execute("""
                SELECT COALESCE(i.codigo,v.codigo_producto), SUM(
                    CASE WHEN i.codigo IS NULL THEN v.total
                    WHEN v.total=0 THEN 0 ELSE i.total*v.total/NULLIF(v.total+v.descuento-v.ajuste_pago,0) END)
                FROM ventas v LEFT JOIN venta_items i ON v.id=i.venta_id
                WHERE v.anulada=0 AND v.fecha_hora>=? AND v.fecha_hora<? GROUP BY 1
            """, (hoy.replace(day=1).isoformat(), fin)))
            for fila in datos["top"]:
                fila["facturado"] = ingresos.get(fila["codigo"], 0)
            return datos

    def _soltar(self, ventana, evento):
        archivos = evento.get("dataTransfer", {}).get("files", [])
        ruta = archivos[0].get("pywebviewFullPath") if len(archivos) == 1 else None
        token = None
        if ruta and Path(ruta).suffix.lower() in (".xlsx", ".csv", ".pdf"):
            token = uuid4().hex
            self._pendiente = (token, Path(ruta))
        ventana.evaluate_js("window.dispatchEvent(new CustomEvent('lista-local',{detail:" +
                            json.dumps(token) + "}))")

    def leer_archivo_soltado(self, token):
        with self._lock:
            if not self._pendiente or self._pendiente[0] != token:
                raise ValueError("Soltá un solo Excel, CSV o PDF o usá Elegir archivo.")
            _, archivo = self._pendiente
            self._pendiente = None
        return self._leer_lista(archivo)
