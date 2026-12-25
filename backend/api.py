"""Puente de Gestor Pro. Los importes y las escrituras se delegan a los módulos de v3."""
from __future__ import annotations

import functools
import re
import threading
from datetime import date

if __package__:
    from . import database as db, dialogos
    from .gestion import GestionMixin
    from .caja import CajaMixin
    from .historial import HistorialMixin
    from .precios import PreciosMixin
    from .preferencias import PreferenciasMixin
    from .operadores import comprobar_pin, hash_pin, lista_operadores, propietario_activo
else:
    import database as db
    import dialogos
    from gestion import GestionMixin
    from caja import CajaMixin
    from historial import HistorialMixin
    from precios import PreciosMixin
    from preferencias import PreferenciasMixin
    from operadores import comprobar_pin, hash_pin, lista_operadores, propietario_activo


def _estado(producto):
    if not producto["activo"]:
        return "archivado"
    if producto["stock_actual"] == 0:
        return "agotado"
    if producto["stock_actual"] <= producto["stock_minimo"]:
        return "bajo"
    return "disponible"


def _resumen(productos):
    conteos = dict(disponible=0, bajo=0, agotado=0, archivado=0)
    categorias = set()
    for producto in productos:
        conteos[_estado(producto)] += 1
        if producto["categoria"]:
            categorias.add(producto["categoria"])
    return {
        **conteos,
        "total": len(productos) - conteos["archivado"],
        "categorias": sorted(categorias, key=str.casefold),
    }


def _filtrar(productos, filtros):
    estado = filtros.get("estado", "todos")
    categoria = filtros.get("categoria", "")
    if estado not in ("todos", "disponible", "bajo", "agotado", "archivado", "critico"):
        raise ValueError("Seleccioná un estado válido.")
    def coincide(p):
        if estado == "todos":
            return p["activo"] or filtros.get("activos") is False and not filtros.get("favoritos")
        if estado == "critico":
            return _estado(p) in ("bajo", "agotado")
        return _estado(p) == estado

    return [p for p in productos if (not categoria or p["categoria"] == categoria) and coincide(p)]


def _entero(valor, campo):
    if isinstance(valor, bool) or not isinstance(valor, (int, str)):
        raise ValueError(f"{campo} debe ser un número entero.")
    try:
        numero = int(valor)
    except ValueError:
        raise ValueError(f"{campo} debe ser un número entero.") from None
    if abs(numero) > 2**53 - 1:
        raise ValueError(f"{campo} supera el límite admitido.")
    return numero


def _existente(codigo):
    producto = db.obtener_producto(codigo)
    if not producto:
        raise ValueError("El producto ya no existe. Actualizá el inventario.")
    return producto


_SIN_SESION = {"informacion", "sesion", "cambiar_operador"}
_VENDEDOR = {"preferencias_inventario", "favorito_caja", "listar_clientes", "guardar_cliente", "ficha_cliente", "registrar_entrega",
             "guardar_presupuesto", "presupuestos", "estado_caja", "operar_caja",
             "catalogo_caja", "cotizar_venta", "confirmar_venta", "datos_comprobante",
             "guardar_comprobante", "historial_ventas", "detalle_venta", "anular_venta",
             "deshacer_accion", "listar_productos", "resumen"}


def _protegido(funcion):
    nombre = funcion.__name__

    @functools.wraps(funcion)
    def ejecutar(self, *args, **kwargs):
        # La sesión no puede cambiar entre la autorización y la escritura.
        with self._lock:
            if nombre in _SIN_SESION:
                return funcion(self, *args, **kwargs)
            with db.conectar() as conn:
                actual = self._ensure_session(conn)
                if actual is None:
                    raise ValueError("Elegí un perfil antes de continuar.")
                admin = self._admin(conn, actual)
                if not admin and nombre not in _VENDEDOR:
                    raise PermissionError("Esta acción está disponible para el perfil dueño.")
                ocultar = not admin and self._ocultar_costos(conn)
            token = db.asignar_operador(actual["id"], actual["nombre"])
            try:
                resultado = funcion(self, *args, **kwargs)
            finally:
                db.restaurar_operador(token)
            if ocultar and nombre in {"listar_productos", "datos_comprobante", "detalle_venta"}:
                filas = resultado if isinstance(resultado, list) else resultado.get("productos", resultado.get("items", []))
                for fila in filas:
                    fila.pop("costo_actual", None)
                    fila.pop("costo_unitario", None)
            return resultado
    ejecutar.__gestor_protected__ = True
    return ejecutar


def _proteger_puente(cls):
    # PyWebView publica también los métodos heredados de clases auxiliares.
    for nombre in dir(cls):
        if nombre.startswith("_"):
            continue
        metodo = getattr(cls, nombre)
        if callable(metodo) and not getattr(metodo, "__gestor_protected__", False):
            setattr(cls, nombre, _protegido(metodo))
    return cls


@_proteger_puente
class InventarioAPI(GestionMixin, PreferenciasMixin, PreciosMixin, CajaMixin, HistorialMixin):
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        _proteger_puente(cls)

    def __init__(self):
        # PyWebView ejecuta cada llamada en su propio hilo.
        self._lock = threading.RLock()
        self._active_operator_id = None
        with db.conectar() as conn:
            self._ensure_session(conn)

    def resumen(self):
        with self._lock:
            return _resumen(db.buscar_productos(incluir_archivados=True))

    def listar_productos(self, filtros):
        with self._lock:
            productos = db.buscar_productos(incluir_archivados=True)
            consulta = filtros.get("buscar", "").strip()
            coincidencias = db.buscar_productos(consulta, incluir_archivados=True) if consulta else productos
        filas = _filtrar(coincidencias, filtros)
        if filtros.get("favoritos"):
            filas = [p for p in filas if p["favorito"]]
        campo = filtros.get("orden", "producto")
        if campo not in ("codigo_barras", "marca", "unidad", "proveedor", "producto", "codigo", "categoria", "stock_actual", "stock_minimo", "costo_actual", "precio_venta", "estado"):
            raise ValueError("Columna de orden inválida.")

        def clave(p):
            valor = _estado(p) if campo == "estado" else p[campo]
            return (valor.casefold() if isinstance(valor, str) else valor, p["codigo"])

        filas.sort(key=clave, reverse=bool(filtros.get("descendente")))
        if filtros.get("solo_codigos"):
            return {"codigos": [p["codigo"] for p in filas if p["activo"]]}
        limite = max(1, min(100, int(filtros.get("limite", 25))))
        paginas = max(1, (len(filas) + limite - 1) // limite)
        pagina = max(1, min(paginas, int(filtros.get("pagina", 1))))
        inicio = (pagina - 1) * limite
        return {
            "productos": [dict(p, estado=_estado(p)) for p in filas[inicio:inicio + limite]],
            "seleccionables": sum(p["activo"] for p in filas),
            "resumen": _resumen(productos), "cantidad": len(filas), "pagina": pagina, "paginas": paginas,
        }

    def crear_producto(self, datos):
        with self._lock:
            return self._guardar(datos, nuevo=True)

    def editar_producto(self, codigo, datos):
        with self._lock:
            anterior = _existente(codigo)
            if not anterior["activo"]:
                raise ValueError("Reactivá el producto antes de editarlo.")
            return self._guardar({**anterior, **datos, "codigo": anterior["codigo"]}, nuevo=False)

    def _guardar(self, datos, nuevo):
        valores = {}
        for nombre in ("codigo", "producto", "categoria", "marca", "unidad", "proveedor", "codigo_barras"):
            valor = datos.get(nombre, "")
            if not isinstance(valor, str):
                raise ValueError(f"Revisá el campo {nombre}.")
            valores[nombre] = valor.strip()
        for campo in ("costo_actual", "precio_venta"):
            valores[campo] = datos.get(campo, 0)
        valores["favorito"] = datos.get("favorito", False) in (True, 1, "on")
        valores["stock_minimo"] = _entero(datos.get("stock_minimo", 5), "El mínimo")
        db.guardar_producto(valores, nuevo=nuevo)
        return _existente(valores["codigo"])

    def archivar_producto(self, codigo, archivar):
        if type(archivar) is not bool:
            raise ValueError("Indicá si querés archivar o reactivar el producto.")
        with self._lock:
            producto = _existente(codigo)
            db.archivar_producto(producto["codigo"], archivar)
            return _existente(codigo)

    def ajustar_stock(self, codigo, cantidad, motivo):
        with self._lock:
            p = _existente(codigo)
            if not p["activo"]:
                raise ValueError("Reactivá el producto antes de ajustar el stock.")
            db.ajustar_stock(codigo, _entero(cantidad, "La cantidad"), motivo)
            return _existente(codigo)

    def exportar_pedido(self):
        with self._lock:
            productos = db.buscar_productos()
        if not any(p["stock_actual"] <= p["stock_minimo"] for p in productos):
            raise ValueError("No hay productos para reponer.")
        archivo = dialogos.destino(f"Pedido_Reposicion_{date.today().isoformat()}.xlsx")
        if not archivo:
            return None
        if __package__:
            from .processor import exportar_reposicion
        else:
            from processor import exportar_reposicion
        exportar_reposicion(archivo, productos)
        return archivo.name

    def _ensure_session(self, conn):
        if self._active_operator_id is not None:
            row = conn.execute("SELECT id,nombre,rol FROM operadores WHERE id=? AND activo=1",
                               (self._active_operator_id,)).fetchone()
            if row:
                return row
        self._active_operator_id = None
        if not propietario_activo(conn):
            general = conn.execute("SELECT id,nombre,rol FROM operadores WHERE rol='general' AND activo=1 AND pin_hash IS NULL").fetchone()
            if general:
                self._active_operator_id = general["id"]
                return general
        return None

    @staticmethod
    def _admin(conn, actual):
        return bool(actual and (actual["rol"] == "dueno" or
                                actual["rol"] == "general" and not propietario_activo(conn)))

    @staticmethod
    def _ocultar_costos(conn):
        fila = conn.execute("SELECT valor FROM configuracion WHERE clave='ocultar_costos_vendedor'").fetchone()
        return bool(fila and fila[0] == "1")

    def _reiniciar_sesion(self):
        self._active_operator_id = None
        self._invalidar_precios()
        self._vaciar_caja()
        if hasattr(self, "_limpiar_acciones"):
            self._limpiar_acciones()

    def sesion(self):
        with self._lock, db.conectar() as conn:
            active = self._ensure_session(conn)
            operators = lista_operadores(conn)
            admin = self._admin(conn, active)
            ocultar = self._ocultar_costos(conn)
            return {"activo": next((item for item in operators if active and item["id"] == active["id"]), None),
                    "operadores": operators, "admin": admin,
                    "ver_costos": admin or not ocultar, "ocultar_costos": ocultar}

    def cambiar_operador(self, operador_id, pin=""):
        if type(operador_id) is not int or operador_id <= 0:
            raise ValueError("Seleccioná un perfil válido.")
        with self._lock, db.conectar() as conn:
            row = conn.execute("SELECT * FROM operadores WHERE id=? AND activo=1", (operador_id,)).fetchone()
            if not row:
                raise ValueError("Ese perfil no existe o está desactivado.")
            if not comprobar_pin(pin, row["pin_hash"]):
                raise ValueError("El PIN no es correcto.")
            self._reiniciar_sesion()
            self._active_operator_id = row["id"]
            return self.sesion()

    def guardar_operador(self, datos):
        if not isinstance(datos, dict):
            raise ValueError("Revisá los datos del perfil.")
        nombre = datos.get("nombre")
        rol = datos.get("rol")
        color = datos.get("color_avatar", "#64748b")
        activo = datos.get("activo", True)
        operador_id = datos.get("id")
        if not isinstance(nombre, str) or not nombre.strip() or len(nombre.strip()) > 80:
            raise ValueError("Escribí un nombre de hasta 80 caracteres.")
        if rol not in ("dueno", "vendedor"):
            raise ValueError("Seleccioná un rol válido.")
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Elegí un color válido para el avatar.")
        if type(activo) is not bool:
            raise ValueError("Indicá si el perfil está activo.")
        if operador_id is not None and (type(operador_id) is not int or operador_id <= 0):
            raise ValueError("Seleccioná un perfil válido.")
        pin_supplied = "pin" in datos
        pin = datos.get("pin")
        pin_hash = hash_pin(pin) if pin_supplied and pin != "" else None
        with self._lock, db.conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = self._ensure_session(conn)
            owners = propietario_activo(conn)
            if conn.execute("SELECT 1 FROM operadores WHERE nombre=? AND id!=?", (nombre.strip(), operador_id or 0)).fetchone():
                raise ValueError("Ese nombre de operador ya está en uso.")
            if operador_id is None:
                conn.execute("INSERT INTO operadores(nombre,rol,pin_hash,color_avatar,activo,fecha_creacion) VALUES(?,?,?,?,?,?)",
                             (nombre.strip(), rol, pin_hash, color.lower(), int(activo), db.ahora()))
                new_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            else:
                existing = conn.execute("SELECT * FROM operadores WHERE id=?", (operador_id,)).fetchone()
                if not existing or existing["rol"] == "general":
                    raise ValueError("No se puede editar el perfil General.")
                if operador_id == current["id"] and not activo:
                    raise ValueError("No podés desactivar el perfil que está en uso.")
                if existing["rol"] == "dueno" and existing["activo"] and (not activo or rol != "dueno"):
                    count = conn.execute("SELECT COUNT(*) FROM operadores WHERE rol='dueno' AND activo=1").fetchone()[0]
                    if count <= 1:
                        raise ValueError("Tiene que quedar al menos un perfil dueño activo.")
                assignments = ["nombre=?", "rol=?", "color_avatar=?", "activo=?"]
                values = [nombre.strip(), rol, color.lower(), int(activo)]
                if pin_supplied:
                    assignments.append("pin_hash=?")
                    values.append(pin_hash)
                values.append(operador_id)
                conn.execute("UPDATE operadores SET " + ",".join(assignments) + " WHERE id=?", values)
                new_id = operador_id
        if rol == "dueno" and not owners and activo:
            self._reiniciar_sesion()
            self._active_operator_id = new_id
        return self.sesion()

    def ocultar_costos_vendedor(self, ocultar):
        if type(ocultar) is not bool:
            raise ValueError("Elegí si ocultar los costos a vendedores.")
        if not self.sesion()["admin"]:
            raise PermissionError("Esta acción está disponible para el perfil dueño.")
        db.guardar_configuracion({"ocultar_costos_vendedor": int(ocultar)})
        return self.sesion()
