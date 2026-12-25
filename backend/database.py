"""Persistencia local para Gestor de Precios y Stock Pro."""
from __future__ import annotations

import sqlite3
import json
from contextvars import ContextVar
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4
from typing import Iterable

_operador_actual: ContextVar[tuple[int | None, str | None]] = ContextVar(
    "gestor_pro_operador_actual", default=(None, None))


def asignar_operador(operador_id, operador_nombre):
    """Asocia operaciones SQLite de esta petición de PyWebView con su operador."""
    return _operador_actual.set((operador_id, operador_nombre))


def restaurar_operador(token):
    _operador_actual.reset(token)

if __package__:
    from . import comercial as com
    from .paths import DB_PATH, BACKUP_DIR, migrate_legacy_database
else:
    import comercial as com
    from paths import DB_PATH, BACKUP_DIR, migrate_legacy_database



class _Connection(sqlite3.Connection):
    """Cierra también la conexión al salir de un bloque ``with``."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def _normalizar_codigo(codigo: object) -> str:
    return " ".join(str(codigo or "").strip().upper().split())


def conectar(ruta=None) -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH if ruta is None else ruta, factory=_Connection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def inicializar_db(ruta=None) -> None:
    if ruta is None:
        migrate_legacy_database()
    with conectar(ruta) as conn:
        conn.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS productos (
                codigo TEXT PRIMARY KEY,
                producto TEXT NOT NULL,
                costo_actual REAL NOT NULL DEFAULT 0 CHECK(costo_actual >= 0),
                precio_venta REAL NOT NULL DEFAULT 0 CHECK(precio_venta >= 0),
                stock_actual INTEGER NOT NULL DEFAULT 0 CHECK(stock_actual >= 0),
                stock_minimo INTEGER NOT NULL DEFAULT 5 CHECK(stock_minimo >= 0)
            );
            CREATE TABLE IF NOT EXISTS ventas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_hora TEXT NOT NULL,
                codigo_producto TEXT NOT NULL,
                cantidad INTEGER NOT NULL CHECK(cantidad > 0),
                precio_unitario REAL NOT NULL,
                total REAL NOT NULL,
                FOREIGN KEY(codigo_producto) REFERENCES productos(codigo)
            );
            CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas(fecha_hora);
            CREATE TABLE IF NOT EXISTS venta_items (
                venta_id INTEGER NOT NULL REFERENCES ventas(id),
                codigo TEXT NOT NULL REFERENCES productos(codigo),
                producto TEXT NOT NULL, cantidad INTEGER NOT NULL CHECK(cantidad > 0),
                precio_unitario REAL NOT NULL, costo_unitario REAL NOT NULL,
                total REAL NOT NULL, PRIMARY KEY (venta_id, codigo)
            );
            CREATE TABLE IF NOT EXISTS movimientos_stock (
                id INTEGER PRIMARY KEY, fecha_hora TEXT NOT NULL,
                codigo TEXT NOT NULL REFERENCES productos(codigo),
                cantidad INTEGER NOT NULL, anterior INTEGER NOT NULL, nuevo INTEGER NOT NULL,
                motivo TEXT NOT NULL, venta_id INTEGER REFERENCES ventas(id)
            );
            CREATE TABLE IF NOT EXISTS proveedores (
                nombre TEXT PRIMARY KEY COLLATE NOCASE, mapeo TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS historial_actualizaciones (
                id INTEGER PRIMARY KEY, fecha_hora TEXT NOT NULL, proveedor TEXT NOT NULL,
                archivo TEXT NOT NULL, cambios TEXT NOT NULL, respaldo TEXT NOT NULL,
                deshecho_en TEXT
            );
            CREATE TABLE IF NOT EXISTS configuracion (
                clave TEXT PRIMARY KEY, valor TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS operadores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL COLLATE NOCASE UNIQUE,
                rol TEXT NOT NULL CHECK(rol IN ('dueno','vendedor','general')),
                pin_hash TEXT,
                color_avatar TEXT NOT NULL DEFAULT '#64748b',
                activo INTEGER NOT NULL DEFAULT 1 CHECK(activo IN (0,1)),
                fecha_creacion TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL COLLATE NOCASE,
                telefono TEXT NOT NULL, documento TEXT NOT NULL, direccion TEXT NOT NULL, notas TEXT NOT NULL,
                saldo_deudor REAL NOT NULL DEFAULT 0 CHECK(saldo_deudor>=0), activo INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS sesiones_caja (
                id INTEGER PRIMARY KEY AUTOINCREMENT, operador_id INTEGER NOT NULL REFERENCES operadores(id),
                fecha_apertura TEXT NOT NULL, monto_inicial REAL NOT NULL, fecha_cierre TEXT,
                efectivo_esperado REAL, efectivo_real REAL, diferencia REAL, notas TEXT, estado TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS caja_abierta ON sesiones_caja(estado) WHERE estado='abierta';
            CREATE TABLE IF NOT EXISTS movimientos_caja (
                id INTEGER PRIMARY KEY, sesion_id INTEGER REFERENCES sesiones_caja(id),
                fecha_hora TEXT NOT NULL, operador_id INTEGER NOT NULL, monto REAL NOT NULL,
                motivo TEXT NOT NULL, venta_id INTEGER REFERENCES ventas(id), medio TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_caja_sesion ON movimientos_caja(sesion_id,id);
            CREATE TABLE IF NOT EXISTS movimientos_cliente (
                id INTEGER PRIMARY KEY, cliente_id INTEGER NOT NULL REFERENCES clientes(id),
                fecha_hora TEXT NOT NULL, operador_id INTEGER NOT NULL, monto REAL NOT NULL,
                motivo TEXT NOT NULL, venta_id INTEGER REFERENCES ventas(id)
            );
            CREATE INDEX IF NOT EXISTS idx_cliente_mov ON movimientos_cliente(cliente_id,id);
            CREATE TABLE IF NOT EXISTS presupuestos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fecha_hora TEXT NOT NULL, operador_id INTEGER NOT NULL,
                cliente_id INTEGER REFERENCES clientes(id), detalle TEXT NOT NULL, total REAL NOT NULL,
                venta_id INTEGER REFERENCES ventas(id)
            );
        """)
        for tabla, columnas in MIGRACIONES.items():
            presentes = {r["name"] for r in conn.execute(f"PRAGMA table_info({tabla})")}
            for columna, definicion in columnas.items():
                if columna not in presentes:
                    conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion}")
        if __package__:
            from .operadores import migrar_operadores
        else:
            from operadores import migrar_operadores
        migrar_operadores(conn)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ventas_cliente ON ventas(cliente_id,id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_barras ON productos(codigo_barras)")


def limpiar_operaciones(conn):
    for tabla in ("movimientos_cliente", "movimientos_caja", "sesiones_caja", "presupuestos"):
        conn.execute(f"DELETE FROM {tabla}")
    conn.execute("UPDATE clientes SET saldo_deudor=0")


def importar_maestro(filas: Iterable[dict], reemplazar: bool = False) -> int:
    """Importa un maestro. Si el código ya existe, conserva el stock salvo al reemplazar."""
    inicializar_db()
    n = 0
    with conectar() as conn:
        if reemplazar:
            limpiar_operaciones(conn)
            conn.execute("DELETE FROM movimientos_stock")
            conn.execute("DELETE FROM venta_items")
            conn.execute("DELETE FROM historial_actualizaciones")
            conn.execute("DELETE FROM ventas")
            conn.execute("DELETE FROM productos")
        for f in filas:
            codigo = _normalizar_codigo(f.get("codigo", f.get("Codigo")))
            producto = str(f.get("producto", f.get("Producto", ""))).strip()
            if not codigo or not producto:
                continue
            costo = max(0.0, float(f.get("costo_actual", f.get("Costo", 0)) or 0))
            precio = max(0.0, float(f.get("precio_venta", f.get("Precio de Venta", costo)) or 0))
            stock = max(0, int(float(f.get("stock_actual", f.get("Stock Actual", 0)) or 0)))
            minimo = max(0, int(float(f.get("stock_minimo", f.get("Stock Minimo", 5)) or 0)))
            conn.execute("""INSERT INTO productos(codigo,producto,costo_actual,precio_venta,stock_actual,stock_minimo)
                VALUES(?,?,?,?,?,?) ON CONFLICT(codigo) DO UPDATE SET producto=excluded.producto,
                costo_actual=excluded.costo_actual, precio_venta=excluded.precio_venta,
                stock_actual=CASE WHEN ? THEN excluded.stock_actual ELSE productos.stock_actual END,
                stock_minimo=excluded.stock_minimo""", (codigo, producto, costo, precio, stock, minimo, int(reemplazar)))
            n += 1
    return n


def buscar_productos(consulta: str = "", *, incluir_archivados: bool = False) -> list[dict]:
    q = "%" + consulta.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
    with conectar() as conn:
        rows = conn.execute("""SELECT * FROM productos
            WHERE (? OR activo=1) AND (codigo LIKE ? ESCAPE '!' OR producto LIKE ? ESCAPE '!'
            OR codigo_barras LIKE ? ESCAPE '!')
            ORDER BY producto COLLATE NOCASE""", (incluir_archivados, q, q, q)).fetchall()
    return [dict(r) for r in rows]


def obtener_producto(codigo: str) -> dict | None:
    with conectar() as conn:
        row = conn.execute("SELECT * FROM productos WHERE codigo=?", (_normalizar_codigo(codigo),)).fetchone()
    return dict(row) if row else None


def actualizar_precio(codigo: str, producto: str, costo: float, precio: float) -> None:
    codigo = _normalizar_codigo(codigo)
    with conectar() as conn:
        conn.execute("""INSERT INTO productos(codigo,producto,costo_actual,precio_venta,stock_actual,stock_minimo)
            VALUES(?,?,?,?,0,5) ON CONFLICT(codigo) DO UPDATE SET producto=excluded.producto,
            costo_actual=excluded.costo_actual, precio_venta=excluded.precio_venta""",
            (codigo, producto.strip() or codigo, float(costo), float(precio)))


def agregar_producto(codigo: str, producto: str, costo: float = 0, precio: float = 0, stock_minimo: int = 5) -> None:
    codigo = _normalizar_codigo(codigo)
    with conectar() as conn:
        conn.execute("INSERT INTO productos(codigo,producto,costo_actual,precio_venta,stock_actual,stock_minimo) VALUES(?,?,?,?,0,?)",
                     (codigo, producto.strip(), costo, precio, stock_minimo))


def reponer_stock(codigo: str, cantidad: int) -> int:
    if cantidad <= 0:
        raise ValueError("La cantidad de reposición debe ser mayor que cero.")
    return ajustar_stock(codigo, cantidad, "Reposición")


def actualizar_stock_minimo(codigo: str, minimo: int) -> None:
    if minimo < 0:
        raise ValueError("El stock mínimo no puede ser negativo.")
    with conectar() as conn:
        cur = conn.execute("UPDATE productos SET stock_minimo=? WHERE codigo=?", (minimo, _normalizar_codigo(codigo)))
        if not cur.rowcount:
            raise ValueError("No se encontró el producto.")


def registrar_venta(codigo: str, cantidad: int) -> float:
    return registrar_ticket({codigo: cantidad}, "Sin especificar")["total"]


def resumen_ventas_hoy() -> tuple[int, float]:
    with conectar() as conn:
        row = conn.execute("""SELECT COUNT(*), COALESCE(SUM(total),0) FROM ventas
            WHERE date(fecha_hora)=? AND anulada=0""", (date.today().isoformat(),)).fetchone()
    return int(row[0]), float(row[1])


MIGRACIONES = {
    "productos": {
        **{campo: "TEXT NOT NULL DEFAULT ''" for campo in ("categoria", "marca", "unidad", "proveedor")},
        "codigo_barras": "TEXT NOT NULL DEFAULT ''",
        "favorito": "INTEGER NOT NULL DEFAULT 0 CHECK(favorito IN (0,1))",
        "activo": "INTEGER NOT NULL DEFAULT 1 CHECK(activo IN (0,1))",
    },
    "movimientos_stock": {"operador_id": "INTEGER", "operador_nombre": "TEXT"},
    "ventas": {
        "operador_id": "INTEGER", "operador_nombre": "TEXT",
        "cliente_id": "INTEGER REFERENCES clientes(id)", "cliente_nombre": "TEXT",
        "ajuste_pago": "REAL NOT NULL DEFAULT 0", "pagos": "TEXT",
        "medio_pago": "TEXT NOT NULL DEFAULT 'Sin especificar'",
        "descuento": "REAL NOT NULL DEFAULT 0",
        "recibido": "REAL",
        "vuelto": "REAL NOT NULL DEFAULT 0",
        "anulada": "INTEGER NOT NULL DEFAULT 0 CHECK(anulada IN (0,1))",
        "anulada_en": "TEXT",
    },
}
AJUSTES = ("Reposición", "Rotura", "Conteo físico", "Devolución")
PAGOS = ("Efectivo", "Transferencia", "Débito", "Crédito")
CONFIG_INICIAL = {"comercio": "Gestor Pro", "logo": "", "iva": "21", "margen": "35", "tema": "dark",
                  "ocultar_costos_vendedor": "0"}
CAMPOS_PRECIO = ("codigo_barras", "producto", "costo_actual", "precio_venta", "categoria", "marca", "unidad", "proveedor")


def ahora():
    return datetime.now().isoformat(timespec="seconds")


def decimal_positivo(valor):
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
        if not numero.is_finite() or not 0 <= numero <= Decimal("999999999999999"):
            raise ValueError
        return numero
    except (InvalidOperation, ValueError):
        raise ValueError("Ingresa un número válido y mayor o igual a cero.") from None


def dinero(valor):
    return decimal_positivo(valor).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def guardar_producto(datos, *, nuevo):
    codigo = _normalizar_codigo(datos["codigo"])
    nombre = datos["producto"].strip()
    minimo = int(datos.get("stock_minimo", 5))
    if not codigo or not nombre or minimo < 0:
        raise ValueError("Completa código, nombre y un mínimo mayor o igual a cero.")
    valores = (nombre, float(dinero(datos["costo_actual"])), float(dinero(datos["precio_venta"])), minimo,
               *(datos.get(campo, "").strip() for campo in ("categoria", "marca", "unidad", "proveedor", "codigo_barras")),
               int(bool(datos.get("favorito"))))
    with conectar() as conn:
        if nuevo:
            if conn.execute("SELECT 1 FROM productos WHERE codigo=?", (codigo,)).fetchone():
                raise ValueError("El código ya existe. Si está archivado, puedes reactivarlo.")
            conn.execute("""INSERT INTO productos(producto,costo_actual,precio_venta,stock_minimo,
                categoria,marca,unidad,proveedor,codigo_barras,favorito,codigo,stock_actual) VALUES(?,?,?,?,?,?,?,?,?,?,?,0)""", (*valores, codigo))
        elif not conn.execute("""UPDATE productos SET producto=?,costo_actual=?,precio_venta=?,
                stock_minimo=?,categoria=?,marca=?,unidad=?,proveedor=?,codigo_barras=?,favorito=? WHERE codigo=?""", (*valores, codigo)).rowcount:
            raise ValueError("El producto ya no existe.")


def archivar_producto(codigo, archivar=True):
    with conectar() as conn:
        conn.execute("UPDATE productos SET activo=? WHERE codigo=?", (not archivar, codigo))


def _operador_movimiento(conn):
    identificador, nombre = _operador_actual.get()
    if identificador is not None:
        return identificador, nombre
    return tuple(conn.execute("SELECT id,nombre FROM operadores WHERE rol='general' LIMIT 1").fetchone())


def _movimiento(conn, codigo, cantidad, motivo, venta_id=None):
    fila = conn.execute("SELECT stock_actual FROM productos WHERE codigo=?", (codigo,)).fetchone()
    if not fila:
        raise ValueError(f"No existe el producto {codigo}.")
    anterior = fila["stock_actual"]
    nuevo = anterior + cantidad
    if nuevo < 0:
        raise ValueError(f"Stock insuficiente para {codigo}. Disponible: {anterior}.")
    conn.execute("UPDATE productos SET stock_actual=? WHERE codigo=?", (nuevo, codigo))
    operador = _operador_movimiento(conn)
    conn.execute("""INSERT INTO movimientos_stock(fecha_hora,codigo,cantidad,anterior,nuevo,motivo,venta_id,operador_id,operador_nombre)
        VALUES(?,?,?,?,?,?,?,?,?)""", (ahora(), codigo, cantidad, anterior, nuevo, motivo, venta_id, *operador))
    return nuevo


def ajustar_stock(codigo, cantidad, motivo):
    if motivo not in AJUSTES or type(cantidad) is not int or cantidad == 0:
        raise ValueError("Elige un motivo e ingresa un ajuste entero distinto de cero.")
    if (motivo == "Reposición" and cantidad < 0) or (motivo == "Rotura" and cantidad > 0):
        raise ValueError("La reposición suma unidades y la rotura las descuenta.")
    with conectar() as conn:
        conn.execute("BEGIN IMMEDIATE")
        return _movimiento(conn, _normalizar_codigo(codigo), cantidad, motivo)


def calcular_ticket(subtotal, tipo, descuento, pago, recibido=None):
    subtotal = dinero(subtotal)
    valor = decimal_positivo(descuento)
    if tipo not in ("%", "$") or (tipo == "%" and valor > 100):
        raise ValueError("El descuento porcentual debe estar entre 0 y 100.")
    rebaja = dinero(subtotal * valor / 100 if tipo == "%" else valor)
    if rebaja > subtotal:
        raise ValueError("El descuento supera el subtotal.")
    total = subtotal - rebaja
    abono = (total if recibido is None else dinero(recibido)) if pago == "Efectivo" else None
    return {"subtotal": subtotal, "descuento": rebaja, "total": total, "recibido": abono,
            "vuelto": max(Decimal(0), abono - total) if abono is not None else Decimal(0)}


def registrar_ticket(carrito, pago, tipo="%", descuento=0, recibido=None, *, precios_esperados=None,
                     cliente_id=None, mixto=None, presupuesto_id=None, pagos_esperados=None):
    if not carrito or pago not in (*PAGOS, "Sin especificar", com.FIADO, com.MIXTO):
        raise ValueError("Agrega productos y selecciona un medio de pago.")
    cantidades = {}
    for clave, cantidad in carrito.items():
        if type(cantidad) is not int or not 0 < cantidad <= 1_000_000:
            raise ValueError("La cantidad debe ser un entero positivo de hasta 1.000.000.")
        codigo = _normalizar_codigo(clave)
        cantidades[codigo] = cantidades.get(codigo, 0) + cantidad
    with conectar() as conn:
        conn.execute("BEGIN IMMEDIATE")
        items = []
        for codigo, cantidad in cantidades.items():
            p = conn.execute("SELECT * FROM productos WHERE codigo=? AND activo=1", (codigo,)).fetchone()
            if not p or p["stock_actual"] < cantidad:
                raise ValueError(f"{codigo} tiene {p['stock_actual'] if p else 0} unidades disponibles.")
            precio = dinero(p["precio_venta"])
            if precios_esperados is not None and dinero(precios_esperados[codigo]) != precio:
                raise ValueError(f"El precio de {codigo} cambió. Revisa el nuevo total antes de confirmar.")
            items.append((codigo, p["producto"], cantidad, float(precio), p["costo_actual"], dinero(precio * cantidad)))
        nombre_cliente = com.cliente(conn, cliente_id)["nombre"] if cliente_id is not None or pago == com.FIADO else None
        montos, pagos = com.calcular(conn, sum(i[5] for i in items), tipo, descuento, pago, recibido, mixto)
        if pagos_esperados is not None and pagos != pagos_esperados:
            raise ValueError("Los importes cambiaron. Revisá el ticket.")
        if montos["recibido"] is not None and montos["recibido"] < montos["total"]:
            raise ValueError("El efectivo recibido no alcanza para completar la venta.")
        m = {k: float(v) if v is not None else None for k, v in montos.items()}
        operador = _operador_movimiento(conn)
        identificador = conn.execute("""INSERT INTO ventas(fecha_hora,codigo_producto,cantidad,precio_unitario,
            total,medio_pago,descuento,recibido,vuelto,operador_id,operador_nombre,
            cliente_id,cliente_nombre,ajuste_pago,pagos) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ahora(), items[0][0], sum(cantidades.values()), items[0][3], m["total"], pago,
             m["descuento"], m["recibido"], m["vuelto"], *operador, cliente_id, nombre_cliente,
             m["ajuste_pago"], json.dumps(pagos, ensure_ascii=False))).lastrowid
        if presupuesto_id is not None and not conn.execute(
                "UPDATE presupuestos SET venta_id=? WHERE id=? AND venta_id IS NULL",
                (identificador, presupuesto_id)).rowcount:
            raise ValueError("El presupuesto ya se convirtió o no existe.")
        com.contabilizar(conn, identificador, "Venta")
        for codigo, nombre, cantidad, precio, costo, total in items:
            conn.execute("INSERT INTO venta_items VALUES(?,?,?,?,?,?,?)",
                         (identificador, codigo, nombre, cantidad, precio, costo, float(total)))
            _movimiento(conn, codigo, -cantidad, "Venta", identificador)
    return {"id": identificador, **m}


def _items_venta(conn, venta_id):
    filas = conn.execute("SELECT * FROM venta_items WHERE venta_id=? ORDER BY rowid", (venta_id,)).fetchall()
    if not filas:
        filas = conn.execute("""SELECT v.codigo_producto AS codigo, COALESCE(p.producto, v.codigo_producto) producto,
            v.cantidad, v.precio_unitario, v.total FROM ventas v LEFT JOIN productos p ON p.codigo=v.codigo_producto
            WHERE v.id=?""", (venta_id,)).fetchall()
    return [dict(r) for r in filas]


def items_venta(venta_id):
    with conectar() as conn:
        return _items_venta(conn, venta_id)


def buscar_ventas(desde, hasta, pago="Todos", consulta=""):
    inicio, fin = date.fromisoformat(desde), date.fromisoformat(hasta)
    if inicio > fin:
        raise ValueError("La fecha inicial debe ser anterior o igual a la final.")
    if consulta.strip() and not consulta.strip().isdigit():
        raise ValueError("Busca el ticket por su número.")
    with conectar() as conn:
        return [dict(r) for r in conn.execute("""SELECT * FROM ventas WHERE
            fecha_hora>=? AND fecha_hora<? AND (?='Todos' OR medio_pago=?)
            AND (?='' OR CAST(id AS TEXT)=?) ORDER BY fecha_hora DESC, id DESC""",
            (inicio.isoformat(), (fin + timedelta(days=1)).isoformat(), pago, pago,
             consulta.strip(), consulta.strip()))]


def anular_venta(venta_id):
    with conectar() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("UPDATE ventas SET anulada=1,anulada_en=? WHERE id=? AND anulada=0",
                            (ahora(), venta_id)).rowcount:
            raise ValueError("La venta no existe o ya fue anulada.")
        com.contabilizar(conn, venta_id, "Anulación")
        for item in _items_venta(conn, venta_id):
            _movimiento(conn, item["codigo"], item["cantidad"], "Anulación", venta_id)


def dashboard():
    hoy = date.today()
    dias = [(hoy - timedelta(days=n)).isoformat() for n in range(6, -1, -1)]
    mes = hoy.replace(day=1).isoformat()
    fin = (hoy + timedelta(days=1)).isoformat()
    with conectar() as conn:
        por_dia = dict(conn.execute("""SELECT substr(fecha_hora,1,10), SUM(total) FROM ventas
            WHERE fecha_hora>=? AND fecha_hora<? AND anulada=0 GROUP BY 1""", (dias[0], fin)).fetchall())
        ventas_mes = conn.execute("SELECT COUNT(*) FROM ventas WHERE fecha_hora>=? AND fecha_hora<? AND anulada=0",
                                  (mes, fin)).fetchone()[0]
        ganancia = conn.execute("""SELECT COALESCE(SUM(v.total - c.costo),0) FROM ventas v
            JOIN (SELECT venta_id, SUM(costo_unitario*cantidad) costo FROM venta_items GROUP BY venta_id) c
              ON c.venta_id=v.id WHERE v.anulada=0 AND v.fecha_hora>=? AND v.fecha_hora<?""", (mes, fin)).fetchone()[0]
        top = conn.execute("""WITH unidades AS (
              SELECT i.codigo, i.cantidad FROM venta_items i JOIN ventas v ON v.id=i.venta_id
              WHERE v.anulada=0 AND v.fecha_hora>=? AND v.fecha_hora<?
              UNION ALL SELECT v.codigo_producto, v.cantidad FROM ventas v WHERE v.anulada=0
              AND v.fecha_hora>=? AND v.fecha_hora<? AND NOT EXISTS
                (SELECT 1 FROM venta_items i WHERE i.venta_id=v.id))
            SELECT u.codigo, COALESCE(p.producto,u.codigo) producto, SUM(u.cantidad) cantidad
            FROM unidades u LEFT JOIN productos p ON p.codigo=u.codigo GROUP BY u.codigo
            ORDER BY cantidad DESC, u.codigo LIMIT 5""", (mes, fin, mes, fin)).fetchall()
        criticos = conn.execute("""SELECT * FROM productos WHERE activo=1 AND stock_actual<=stock_minimo
            ORDER BY stock_actual, producto""").fetchall()
    return {"hoy": por_dia.get(dias[-1], 0), "ventas_mes": ventas_mes, "ganancia": ganancia,
            "dias": [(d, por_dia.get(d, 0)) for d in dias], "top": [dict(r) for r in top],
            "criticos": [dict(r) for r in criticos]}


def configuracion():
    with conectar() as conn:
        return CONFIG_INICIAL | dict(conn.execute("SELECT clave,valor FROM configuracion").fetchall())


def guardar_configuracion(datos):
    with conectar() as conn:
        conn.executemany("INSERT OR REPLACE INTO configuracion VALUES(?,?)",
                         [(k, str(v)) for k, v in datos.items() if k in CONFIG_INICIAL])


def perfiles():
    with conectar() as conn:
        return {r["nombre"]: json.loads(r["mapeo"]) for r in conn.execute(
            "SELECT nombre, mapeo FROM proveedores ORDER BY nombre COLLATE NOCASE")}


def guardar_perfil(nombre, mapeo):
    nombre = nombre.strip()
    if not nombre:
        raise ValueError("Escribe el nombre del proveedor.")
    with conectar() as conn:
        conn.execute("INSERT OR REPLACE INTO proveedores VALUES(?,?)",
                     (nombre, json.dumps(mapeo, ensure_ascii=False)))


def crear_backup(motivo="manual"):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    destino = BACKUP_DIR / f"inventario_{datetime.now():%Y%m%d_%H%M%S}_{motivo}_{uuid4().hex[:6]}.db"
    provisional = destino.with_suffix(".tmp")
    try:
        with conectar() as origen, sqlite3.connect(provisional, factory=_Connection) as copia:
            origen.backup(copia)
        provisional.replace(destino)
    finally:
        provisional.unlink(missing_ok=True)
    return destino


def restaurar_backup(ruta):
    ruta = Path(ruta).resolve(strict=True)
    if ruta == DB_PATH.resolve():
        raise ValueError("Selecciona una copia de seguridad.")
    temporal = DB_PATH.with_name(f".restauracion_{uuid4().hex}.db")
    try:
        # Migra y valida una copia de trabajo antes de reemplazar datos en uso.
        with sqlite3.connect(ruta.as_uri() + "?mode=ro", uri=True, factory=_Connection) as copia:
            if copia.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("La copia está dañada.")
            for tabla, requeridos in {
                "productos": {"codigo", "producto", "stock_actual", "stock_minimo", "costo_actual", "precio_venta"},
                "ventas": {"id", "fecha_hora", "codigo_producto", "cantidad", "precio_unitario", "total"},
            }.items():
                if not requeridos.issubset({r[1] for r in copia.execute(f"PRAGMA table_info({tabla})")}):
                    raise ValueError("El archivo no es una base compatible de Gestor Pro.")
            with sqlite3.connect(temporal, factory=_Connection) as intermedia:
                copia.backup(intermedia)
        inicializar_db(temporal)
        with sqlite3.connect(temporal, factory=_Connection) as copia:
            if copia.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("La copia contiene referencias de inventario inválidas.")
            seguridad = crear_backup("antes_de_restaurar")
            with conectar() as activa:
                copia.backup(activa)
        return seguridad
    finally:
        temporal.unlink(missing_ok=True)


def _imagen_precio(fila):
    if fila is None:
        return None
    datos = dict(fila)
    return {campo: datos.get(campo, 1 if campo == "activo" else "") for campo in (*CAMPOS_PRECIO, "activo")}


def aplicar_precios(filas, proveedor, archivo):
    if not filas:
        raise ValueError("Incluye al menos una fila para aplicar.")
    with conectar() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cambios = []
        for fila in filas:
            codigo = fila["Codigo"]
            actual = conn.execute("SELECT * FROM productos WHERE codigo=?", (codigo,)).fetchone()
            anterior = _imagen_precio(actual)
            if anterior != fila["_anterior"]:
                raise ValueError(f"{codigo} cambió después del análisis. Analiza la lista nuevamente.")
            nuevo = {
                "codigo_barras": fila.get("Barras", ""),
                "producto": fila["Producto"], "costo_actual": fila["Costo nuevo"], "precio_venta": fila["Precio de venta"],
                "categoria": fila["Categoría"], "marca": fila["Marca"], "unidad": fila["Unidad"],
                "proveedor": proveedor or (anterior["proveedor"] if anterior else ""),
                "activo": anterior["activo"] if anterior else 1,
            }
            modo = fila.get("_modo", "mantener")
            if actual and modo != "mantener" and (
                    actual["stock_actual"] != fila["Stock actual"] or actual["stock_minimo"] != fila["_minimo"]):
                raise ValueError(f"El stock de {codigo} cambió. Volvé a analizar la lista.")
            cambios.append({"codigo": codigo, "anterior": anterior, "nuevo": nuevo, "modo": modo,
                            "delta": fila.get("Variación stock", 0), "minimo": fila.get("_minimo", 5),
                            "nuevo_minimo": fila.get("Mínimo", 5)})
        respaldo = crear_backup("precios")
        for cambio in cambios:
            n = cambio["nuevo"]
            conn.execute("""INSERT INTO productos(codigo,codigo_barras,producto,costo_actual,precio_venta,categoria,marca,unidad,
                proveedor,activo,stock_actual,stock_minimo) VALUES(?,?,?,?,?,?,?,?,?,?,0,5) ON CONFLICT(codigo) DO UPDATE SET
                codigo_barras=excluded.codigo_barras,
                producto=excluded.producto,costo_actual=excluded.costo_actual,precio_venta=excluded.precio_venta,
                categoria=excluded.categoria,marca=excluded.marca,unidad=excluded.unidad,proveedor=excluded.proveedor""",
                (cambio["codigo"], *(n[c] for c in (*CAMPOS_PRECIO, "activo"))))
            if cambio["modo"] != "mantener":
                if cambio["delta"]:
                    _movimiento(conn, cambio["codigo"], cambio["delta"],
                                f"Importación de lista ({cambio['modo'].capitalize()})")
                conn.execute("UPDATE productos SET stock_minimo=? WHERE codigo=?",
                             (cambio["nuevo_minimo"], cambio["codigo"]))
        return conn.execute("""INSERT INTO historial_actualizaciones(fecha_hora,proveedor,archivo,cambios,respaldo)
            VALUES(?,?,?,?,?)""", (ahora(), proveedor, archivo, json.dumps(cambios, ensure_ascii=False), str(respaldo))).lastrowid


def deshacer_actualizacion():
    with conectar() as conn:
        conn.execute("BEGIN IMMEDIATE")
        lote = conn.execute("""SELECT * FROM historial_actualizaciones WHERE deshecho_en IS NULL
            ORDER BY id DESC LIMIT 1""").fetchone()
        if not lote:
            raise ValueError("No hay ninguna actualización por deshacer.")
        cambios = json.loads(lote["cambios"])
        for cambio in cambios:
            codigo = cambio["codigo"]
            anterior = cambio["anterior"]
            actual = conn.execute("SELECT * FROM productos WHERE codigo=?", (codigo,)).fetchone()
            # Los lotes de v7 no guardaban el código de barras.
            cambio["nuevo"].setdefault("codigo_barras", actual["codigo_barras"] if actual else "")
            if _imagen_precio(actual) != cambio["nuevo"]:
                raise ValueError(f"{codigo} fue editado después del lote. No se modificó el inventario.")
            if cambio.get("delta"):
                _movimiento(conn, codigo, -cambio["delta"], "Deshacer importación de lista")
            if cambio.get("minimo") != cambio.get("nuevo_minimo"):
                if actual["stock_minimo"] != cambio["nuevo_minimo"]:
                    raise ValueError(f"El mínimo de {codigo} cambió después del lote.")
                conn.execute("UPDATE productos SET stock_minimo=? WHERE codigo=?", (cambio["minimo"], codigo))
            if anterior:
                anterior.setdefault("codigo_barras", actual["codigo_barras"])
                conn.execute("""UPDATE productos SET codigo_barras=?,producto=?,costo_actual=?,precio_venta=?,categoria=?,
                    marca=?,unidad=?,proveedor=? WHERE codigo=?""", (*(anterior[c] for c in CAMPOS_PRECIO), codigo))
            elif actual["stock_actual"] - cambio.get("delta", 0) or any(conn.execute(sql, (codigo,)).fetchone() for sql in (
                "SELECT 1 FROM movimientos_stock WHERE codigo=?", "SELECT 1 FROM venta_items WHERE codigo=?",
                "SELECT 1 FROM ventas WHERE codigo_producto=?",
            )):
                conn.execute("UPDATE productos SET activo=0 WHERE codigo=?", (codigo,))
            else:
                conn.execute("DELETE FROM productos WHERE codigo=?", (codigo,))
        conn.execute("UPDATE historial_actualizaciones SET deshecho_en=? WHERE id=?", (ahora(), lote["id"]))
        return lote["id"]
