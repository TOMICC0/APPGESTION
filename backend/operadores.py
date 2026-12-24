"""Perfiles locales, PINs y permisos de los operadores de Gestor Pro."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime

ROLES = ("dueno", "vendedor", "general")
GENERAL_COLOR = "#64748b"


def hash_pin(pin):
    if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{4}", pin):
        raise ValueError("El PIN debe contener exactamente cuatro dígitos.")
    salt = secrets.token_bytes(16)
    hashed = hashlib.scrypt(pin.encode("ascii"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + salt.hex() + "$" + hashed.hex()


def comprobar_pin(pin, guardado):
    if not guardado:
        return pin in (None, "")
    try:
        algoritmo, sal, esperado = guardado.split("$", 2)
        if algoritmo != "scrypt" or not isinstance(pin, str) or not re.fullmatch(r"[0-9]{4}", pin):
            return False
        obtenido = hashlib.scrypt(pin.encode("ascii"), salt=bytes.fromhex(sal),
                                  n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(obtenido.hex(), esperado)
    except (ValueError, TypeError):
        return False


def migrar_operadores(conn):
    general = conn.execute("SELECT id FROM operadores WHERE rol='general' ORDER BY id LIMIT 1").fetchone()
    if general is None:
        general_id = conn.execute("""INSERT INTO operadores(nombre,rol,color_avatar,activo,fecha_creacion)
            VALUES('General','general',?,1,?)""", (GENERAL_COLOR, datetime.now().isoformat(timespec="seconds"))).lastrowid
    else:
        general_id = general["id"]
    general = conn.execute("SELECT nombre FROM operadores WHERE id=?", (general_id,)).fetchone()["nombre"]
    # Las ventas y movimientos v6 pertenecen al perfil General al actualizar.
    conn.execute("UPDATE ventas SET operador_id=?, operador_nombre=? WHERE operador_id IS NULL", (general_id, general))
    conn.execute("UPDATE movimientos_stock SET operador_id=?, operador_nombre=? WHERE operador_id IS NULL",
                 (general_id, general))
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ventas_operador ON ventas(operador_id, fecha_hora)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_movimientos_operador ON movimientos_stock(operador_id, fecha_hora)")


def lista_operadores(conn):
    return [dict(id=r["id"], nombre=r["nombre"], rol=r["rol"],
                 color_avatar=r["color_avatar"], activo=bool(r["activo"]),
                 tiene_pin=bool(r["pin_hash"]))
            for r in conn.execute("SELECT id,nombre,rol,color_avatar,activo,pin_hash FROM operadores ORDER BY CASE rol WHEN 'dueno' THEN 0 WHEN 'vendedor' THEN 1 ELSE 2 END,nombre COLLATE NOCASE,id")]


def propietario_activo(conn):
    return conn.execute("SELECT 1 FROM operadores WHERE rol='dueno' AND activo=1 LIMIT 1").fetchone() is not None
