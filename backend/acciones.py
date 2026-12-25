"""Acciones reversibles de la sesión y mantenimiento de la base local."""
from datetime import datetime
from time import monotonic
from uuid import uuid4

from . import database as db


def _conteos(conn):
    return {tabla: conn.execute(f"SELECT count(*) FROM {tabla}").fetchone()[0]
            for tabla in ("productos", "ventas", "movimientos_stock", "historial_actualizaciones",
                          "presupuestos", "movimientos_cliente", "movimientos_caja", "sesiones_caja")}


def _copias():
    return sorted((p for p in db.BACKUP_DIR.glob("inventario_*.db")
                   if p.is_file() and p.resolve().parent == db.BACKUP_DIR.resolve()),
                  key=lambda p: p.stat().st_mtime_ns, reverse=True)


def _describe(archivo):
    info = archivo.stat()
    return {"nombre": archivo.name, "fecha": datetime.fromtimestamp(info.st_mtime).strftime("%d/%m/%Y · %H:%M:%S"),
            "motivo": "_".join(archivo.stem.split("_")[3:-1]), "bytes": info.st_size}


class AccionesMixin:
    _vaciado = None

    def _limpiar_acciones(self):
        self._acciones = {}
        self._vaciado = self._pendiente = self._restauracion = None

    def _token(self, tipo, clave, valor):
        ahora = monotonic()
        # Los ajustes son deltas independientes. Archivar y anular cambian un estado.
        self._acciones = {k: a for k, a in getattr(self, "_acciones", {}).items()
                          if a[0] > ahora and (tipo == "stock" or a[2:4] != (tipo, clave))}
        token = uuid4().hex
        self._acciones[token] = (ahora + 8, self.sesion()["activo"]["id"], tipo, clave, valor)
        return token

    def anular_venta(self, venta_id):
        with self._lock:
            resultado = super().anular_venta(venta_id)
            with db.conectar() as conn:
                ultimo = conn.execute("SELECT max(id) FROM movimientos_stock WHERE venta_id=?", (venta_id,)).fetchone()[0]
            return {**resultado, "token": self._token("venta", venta_id, ultimo)}

    def ajustar_stock(self, codigo, cantidad, motivo):
        with self._lock:
            producto = super().ajustar_stock(codigo, cantidad, motivo)
            return {**producto, "token": self._token("stock", producto["codigo"], int(cantidad))}

    def archivar_producto(self, codigo, archivar):
        with self._lock:
            previo = db.obtener_producto(codigo)
            producto = super().archivar_producto(codigo, archivar)
            if previo["activo"] != producto["activo"]:
                producto["token"] = self._token("archivo", producto["codigo"], producto["activo"])
            return producto

    def deshacer_accion(self, token):
        with self._lock:
            accion = getattr(self, "_acciones", {}).get(token)
            sesion = self.sesion()
            if not accion or accion[0] < monotonic() or sesion["activo"]["id"] != accion[1]:
                raise ValueError("Ya no se puede deshacer esta acción.")
            _, _, tipo, clave, valor = accion
            if tipo != "venta" and not sesion["admin"]:
                raise ValueError("El perfil actual no puede modificar el inventario.")
            with db.conectar() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if tipo == "venta":
                    cur = conn.execute("""UPDATE ventas SET anulada=0, anulada_en=NULL
                        WHERE id=? AND anulada=1 AND
                        (SELECT max(id) FROM movimientos_stock WHERE venta_id=?)=?""", (clave, clave, valor))
                    if not cur.rowcount:
                        raise ValueError("El ticket ya cambió. Actualizá el historial.")
                    db.com.contabilizar(conn, clave, "Deshacer anulación")
                    for item in db._items_venta(conn, clave):
                        db._movimiento(conn, item["codigo"], -item["cantidad"], "Deshacer anulación", clave)
                elif tipo == "stock":
                    db._movimiento(conn, clave, -valor, "Deshacer ajuste")
                else:
                    cur = conn.execute("UPDATE productos SET activo=? WHERE codigo=? AND activo=?",
                                       (1 - valor, clave, valor))
                    if not cur.rowcount:
                        raise ValueError("El producto ya cambió. Actualizá el inventario.")
            self._acciones.pop(token)
            return tipo

    def listar_respaldos(self):
        with self._lock:
            archivos = _copias()
            recientes = archivos[:6]
            anterior = next((p for p in archivos if "_antes_de_vaciar_" in p.name), None)
            if anterior and anterior not in recientes:
                recientes.append(anterior)
            return [_describe(p) for p in recientes]

    def restaurar_respaldo(self, nombre):
        with self._lock:
            ruta = next((p for p in _copias() if p.name == nombre), None)
            if not ruta:
                raise ValueError("No se encontró la copia seleccionada.")
            token = uuid4().hex
            self._restauracion = (token, ruta)
            return self.restaurar_copia(token)

    def preparar_vaciado(self):
        with self._lock, db.conectar() as conn:
            datos = _conteos(conn)
            if not any(datos.values()):
                raise ValueError("El inventario ya está vacío.")
            token = uuid4().hex
            self._vaciado = (token, self.sesion()["activo"]["id"], monotonic() + 180, datos)
            return {**datos, "token": token}

    def vaciar_inventario(self, token, confirmacion):
        with self._lock:
            previo = self._vaciado
            if (not previo or previo[0] != token or previo[1] != self.sesion()["activo"]["id"]
                    or previo[2] < monotonic() or confirmacion != "BORRAR"):
                raise ValueError("Revisá el inventario y escribí BORRAR para confirmar.")
            self._vaciado = None
            # El bloqueo de escritura cubre tanto la instantánea como el vaciado.
            with db.conectar() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if _conteos(conn) != previo[3]:
                    raise ValueError("Los datos cambiaron. Revisá las cantidades antes de continuar.")
                archivo = db.crear_backup("antes_de_vaciar")
                with db.conectar(archivo) as respaldo:
                    if (respaldo.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                            or respaldo.execute("PRAGMA foreign_key_check").fetchone()
                            or _conteos(respaldo) != previo[3]):
                        raise ValueError("No se pudo verificar la copia. El inventario se conserva.")
                db.limpiar_operaciones(conn)
                for tabla in ("movimientos_stock", "venta_items", "ventas", "historial_actualizaciones", "productos"):
                    conn.execute(f"DELETE FROM {tabla}")
                conn.execute("DELETE FROM sqlite_sequence WHERE name='ventas'")
            self._limpiar_acciones()
            self._invalidar_precios()
            self._vaciar_caja()
            return {"respaldo": archivo.name, "info": self.informacion(), "sesion": self.sesion()}
