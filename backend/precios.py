"""Puente de precios. Cada ventana mantiene su propia lista y su análisis pendiente."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from uuid import uuid4

if __package__:
    from . import database as db
    from .paths import REPORT_DIR
else:
    import database as db
    from paths import REPORT_DIR


def _procesador():
    # Cargar pandas recién al abrir una lista, sin demorar el inicio de la caja.
    if __package__:
        from . import processor
    else:
        import processor
    return processor


@dataclass
class _Lista:
    id: str
    nombre: str
    tabla: object


@dataclass
class _Analisis:
    id: str
    proveedor: str
    archivo: str
    filas: list[dict]
    iva: str | None


def _publicar_reporte(temporal, lote):
    """Si ya hay un informe de hoy o Excel lo bloqueó, preservar ambos informes."""
    destino = REPORT_DIR / f"Lista_Actualizada_{date.today().isoformat()}.xlsx"
    alternativo = destino.with_name(f"{destino.stem}_lote_{lote}.xlsx")
    for ruta in (destino, alternativo):
        try:
            if not ruta.exists():
                return temporal.rename(ruta)
        except OSError:
            continue
    # La transacción ya terminó y el temporal es un Excel completo.
    return temporal


class PreciosMixin:
    _lista: _Lista | None = None
    _analisis: _Analisis | None = None

    def _invalidar_precios(self):
        self._lista = None
        self._analisis = None

    def perfiles_precios(self):
        with self._lock:
            return db.perfiles()

    def elegir_lista_precios(self):
        import webview

        seleccion = webview.windows[0].create_file_dialog(
            webview.FileDialog.OPEN,
            file_types=("Listas de proveedor (*.xlsx;*.csv;*.pdf)",),
        )
        if not seleccion:
            return None
        ruta = Path(seleccion if isinstance(seleccion, str) else seleccion[0])
        return self._leer_lista(ruta)

    def _leer_lista(self, ruta):
        listas = _procesador()
        tabla = listas.leer_tabla(ruta)
        tabla.columns = [str(nombre) for nombre in tabla.columns]
        if tabla.columns.has_duplicates:
            raise ValueError("Hay columnas con el mismo nombre. Revisá el encabezado del archivo.")
        archivo = _Lista(uuid4().hex, ruta.name, tabla)
        with self._lock:
            self._lista = archivo
            self._analisis = None
        return {
            "id": archivo.id, "nombre": archivo.nombre, "cantidad": len(tabla),
            "columnas": list(tabla.columns), "automatico": listas.detectar_mapeo(tabla.columns),
            "campos": {clave: datos[0] for clave, datos in listas.CAMPOS.items()},
        }

    def _columnas(self, archivo_id, mapeo):
        if self._lista is None or self._lista.id != archivo_id:
            raise ValueError("Volvé a elegir el archivo del proveedor.")
        if not isinstance(mapeo, dict) or not all(isinstance(valor, str) for valor in mapeo.values()):
            raise ValueError("Revisá las columnas de la lista.")
        return {campo: mapeo.get(campo, "") for campo in _procesador().CAMPOS}

    def guardar_perfil_precios(self, archivo_id, proveedor, mapeo):
        with self._lock:
            columnas = self._columnas(archivo_id, mapeo)
            _procesador().normalizar_lista(self._lista.tabla, columnas)
            db.guardar_perfil(proveedor, columnas)
            return db.perfiles()

    def analizar_precios(self, archivo_id, proveedor, mapeo, con_iva, margen, modo="mantener", enlaces=None):
        with self._lock:
            columnas = self._columnas(archivo_id, mapeo)
            self._analisis = None
            if type(con_iva) is not bool or not isinstance(proveedor, str):
                raise ValueError("Revisá el proveedor y el IVA de la lista.")
            iva = db.configuracion()["iva"] if con_iva else None
            listas = _procesador()
            filas, invalidas, duplicadas = listas.analizar_precios(
                self._lista.tabla, columnas, db.buscar_productos(incluir_archivados=True),
                iva if con_iva else 0, margen, modo, enlaces,
            )
            analisis = _Analisis(uuid4().hex, proveedor.strip(), self._lista.nombre, filas, iva)
            self._analisis = analisis
            visibles = ("Codigo", "Producto", "Costo anterior", "Costo nuevo", "Precio de venta",
                        "Diferencia_%", "Estado", "Origen", "Sugerencia", "Relacionado", "Pendiente",
                        "Stock actual", "Stock nuevo", "Variación stock", "Mínimo", "Barras")
            return {
                "id": analisis.id, "invalidas": invalidas, "duplicadas": duplicadas,
                "filas": [{clave: fila[clave] for clave in visibles} for fila in filas],
                "resumen": listas.resumir_precios(filas),
            }

    def _seleccion(self, analisis_id, codigos):
        if self._analisis is None or self._analisis.id != analisis_id:
            raise ValueError("La vista previa venció. Volvé a analizar la lista.")
        if not isinstance(codigos, list) or not all(isinstance(c, str) for c in codigos):
            raise ValueError("La selección de productos no es válida.")
        incluir = set(codigos)
        filas = [f for f in self._analisis.filas if f["Origen"] in incluir]
        if len(filas) != len(codigos):
            raise ValueError("Hay códigos repetidos o ajenos a esta lista.")
        return filas

    def resumir_precios(self, analisis_id, codigos):
        with self._lock:
            return _procesador().resumir_precios(self._seleccion(analisis_id, codigos))

    def aplicar_precios(self, analisis_id, codigos):
        # Desde React sólo vuelven los códigos. Importes, proveedor y estado anterior
        # proceden del análisis de Python que vio el usuario.
        with self._lock:
            filas = self._seleccion(analisis_id, codigos)
            if not filas:
                raise ValueError("Seleccioná al menos un producto.")
            if any(f["Pendiente"] for f in filas):
                raise ValueError("Confirmá las coincidencias sugeridas o excluilas.")
            if len({f["Codigo"] for f in filas}) != len(filas):
                raise ValueError("Dos filas apuntan al mismo producto. Elegí solo una.")
            analisis = self._analisis
            if analisis.iva is not None and analisis.iva != db.configuracion()["iva"]:
                raise ValueError("El IVA cambió. Volvé a analizar la lista.")
            temporal = REPORT_DIR / f"Lista_Actualizada_{uuid4().hex}.xlsx"
            try:
                _procesador().exportar_reporte(filas, temporal)
                lote = db.aplicar_precios(filas, analisis.proveedor, analisis.archivo)
            except Exception:
                temporal.unlink(missing_ok=True)
                raise
            self._analisis = None
            reporte = _publicar_reporte(temporal, lote)
            return {"lote": lote, "cantidad": len(filas), "reporte": reporte.name}

    def deshacer_precios(self):
        with self._lock:
            lote = db.deshacer_actualizacion()
            self._analisis = None
            return lote

    def abrir_reportes(self):
        os.startfile(REPORT_DIR)
