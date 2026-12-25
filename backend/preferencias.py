"""Apariencia, comprobantes y mantenimiento del comercio."""
from __future__ import annotations

import base64
import io
import os
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

if __package__:
    from . import VERSION, database as db, dialogos
    from .paths import ASSET_DIR
else:
    from __init__ import VERSION
    import database as db
    import dialogos
    from paths import ASSET_DIR


_PNG = "data:image/png;base64,"
_OPCIONES = {
    "tema": ("light", "dark", "system"),
    "densidad": ("comoda", "compacta"),
    "formato": ("58", "80", "texto"),
}
_LIMITES = {"comercio": 100, "subtitulo": 100, "direccion": 180, "telefono": 60, "cuit": 32, "pie": 500}
_DISENO = {
    "tema": "dark", "acento": "#6366f1", "densidad": "comoda",
    "comercio": "Mi comercio", "subtitulo": "Precios y Stock", "logo": None,
    "direccion": "", "telefono": "", "cuit": "", "pie": "¡Gracias por su compra!",
    "formato": "80", "mostrar_logo": True, "mostrar_direccion": True,
    "mostrar_telefono": True, "mostrar_cuit": True, "mostrar_fecha": True,
    "mostrar_numero": True, "mostrar_pago": True, "mostrar_descuento": True, "mostrar_pie": True,
}


def _miniatura(archivo: Path) -> str:
    try:
        with Image.open(archivo, formats=("PNG", "JPEG", "WEBP")) as imagen:
            imagen.thumbnail((128, 128), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            ImageOps.exif_transpose(imagen).convert("RGBA").save(buffer, format="PNG")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("Elegí un logo PNG, JPG o WebP válido y accesible.") from exc
    return _PNG + base64.b64encode(buffer.getvalue()).decode("ascii")


def _logo(ruta):
    for archivo in ([Path(ruta)] if ruta else []) + [ASSET_DIR / "logo.png"]:
        try:
            if archivo.is_file():
                return _miniatura(archivo)
        except (OSError, ValueError):
            continue
    return None


def _validar_logo(valor):
    # La interfaz rasteriza incluso los SVG. Solo se guarda el PNG, nunca código ni enlaces.
    if valor is None:
        return None
    try:
        if not isinstance(valor, str) or not valor.startswith(_PNG) or len(valor) > 2_500_000:
            raise ValueError
        contenido = base64.b64decode(valor[len(_PNG):], validate=True)
        with Image.open(io.BytesIO(contenido), formats=("PNG",)) as imagen:
            if max(imagen.size) > 640 or imagen.is_animated:
                raise ValueError
            imagen.verify()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Elegí un logo válido de hasta 640 × 640 px.") from exc
    return valor


def _validar(campo, valor):
    if campo == "logo":
        return _validar_logo(valor)
    if campo in _LIMITES:
        if not isinstance(valor, str) or len(valor) > _LIMITES[campo] or "\0" in valor:
            raise ValueError(f"Revisá el campo {campo}. Admite hasta {_LIMITES[campo]} caracteres.")
        if campo == "comercio":
            valor = valor.strip()
            if not valor:
                raise ValueError("Escribí el nombre del comercio.")
        return valor
    if campo == "acento" and isinstance(valor, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", valor):
        return valor.lower()
    if campo in _OPCIONES and valor in _OPCIONES[campo]:
        return valor
    if campo in _DISENO and campo.startswith("mostrar_") and isinstance(valor, bool):
        return valor
    raise ValueError("Revisá las opciones de apariencia y comprobante.")


def _clave(campo):
    # Compartir nombre y tema con las versiones anteriores sin duplicar sus valores.
    return campo if campo in ("comercio", "tema") else "diseno." + campo


def _leer_diseno(cfg):
    diseno = _DISENO.copy()
    for campo in diseno:
        valor = cfg.get(_clave(campo))
        if valor is None:
            continue
        if campo.startswith("mostrar_"):
            valor = {"1": True, "0": False}.get(valor)
        if campo == "logo" and not valor:
            continue
        try:
            diseno[campo] = _validar(campo, valor)
        except ValueError:
            # Una copia antigua o dañada no debe impedir abrir la caja.
            continue
    if "diseno.logo" not in cfg:
        diseno["logo"] = _logo(cfg.get("logo"))
    return diseno


def _guardar(conn, valores):
    conn.executemany("INSERT OR REPLACE INTO configuracion(clave, valor) VALUES(?, ?)", valores.items())


def _preferencia_actualizaciones():
    # Opt-in propio de esta PC. Restaurar una base ajena no activa consultas externas.
    return db.DB_PATH.parent / "buscar_actualizaciones_v8"


class PreferenciasMixin:
    _restauracion = None
    _actualizacion = None

    def informacion(self):
        with self._lock, db.conectar() as conn:
            filas = dict(conn.execute("SELECT clave, valor FROM configuracion"))
            caja = db.com.opciones(conn)
        diseno = _leer_diseno(filas)
        cfg = {k: filas.get(k, v) for k, v in db.CONFIG_INICIAL.items()}
        return {
            **cfg, "caja": caja, "ruta_logo": cfg["logo"], "logo": diseno["logo"], "diseno": diseno,
            "motivos": list(db.AJUSTES), "pagos": list(db.PAGOS), "hoy": date.today().isoformat(),
            "version": VERSION, "empaquetada": bool(getattr(sys, "frozen", False)),
            "actualizaciones": _preferencia_actualizaciones().is_file(),
            "carpeta_copias": str(db.BACKUP_DIR),
        }

    def guardar_diseno(self, datos, devolver=True):
        """Combina un cambio parcial con el diseño guardado, incluido en las copias SQLite."""
        if not isinstance(datos, dict):
            raise ValueError("Revisá las preferencias de diseño.")
        valores = {}
        for campo, dato in datos.items():
            valor = _validar(campo, dato)
            if isinstance(valor, bool):
                valor = str(int(valor))
            valores[_clave(campo)] = valor or ""
        with self._lock, db.conectar() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if "logo" in datos:
                valores["logo"] = ""
            elif not conn.execute("SELECT 1 FROM configuracion WHERE clave='diseno.logo'").fetchone():
                # Convertir el antiguo vínculo a un PNG portátil con la primera edición.
                ruta = conn.execute("SELECT valor FROM configuracion WHERE clave='logo'").fetchone()
                valores["diseno.logo"] = _logo(ruta[0] if ruta else None) or ""
            _guardar(conn, valores)
            # Al escribir en un campo, evitar leer y reenviar todo el logo por cada tecla.
            if devolver:
                return _leer_diseno(dict(conn.execute("SELECT clave, valor FROM configuracion")))

    def guardar_precios_predeterminados(self, iva, margen):
        valores = {"iva": str(db.decimal_positivo(iva)), "margen": str(db.decimal_positivo(margen))}
        with self._lock:
            db.guardar_configuracion(valores)
            return self.informacion()

    def inicio(self):
        with self._lock:
            return db.dashboard()

    def elegir_logo(self):
        archivo = dialogos.elegir("Imágenes (*.png;*.jpg;*.jpeg;*.webp)")
        if archivo:
            return {"ruta": str(archivo), "imagen": _miniatura(archivo)}

    def guardar_configuracion(self, datos):
        comercio = datos.get("comercio", "").strip()
        if not comercio:
            raise ValueError("Escribí el nombre del comercio.")
        logo = datos.get("ruta_logo", "").strip()
        valores = {"comercio": comercio, "logo": logo, "diseno.logo": _miniatura(Path(logo)) if logo else ""}
        for campo in ("iva", "margen"):
            valores[campo] = str(db.decimal_positivo(datos.get(campo, "")))
        with self._lock:
            with db.conectar() as conn:
                _guardar(conn, valores)
            return self.informacion()

    def cambiar_tema(self, tema):
        _validar("tema", tema)
        with self._lock:
            db.guardar_configuracion({"tema": tema})
        return tema

    def crear_copia(self):
        with self._lock:
            return db.crear_backup().name

    def ultima_copia(self):
        archivos = db.BACKUP_DIR.glob("*.db")
        ultima = max(archivos, key=lambda archivo: archivo.stat().st_mtime, default=None)
        if ultima:
            return datetime.fromtimestamp(ultima.stat().st_mtime).strftime("%d/%m/%Y · %H:%M")

    def abrir_copias(self):
        db.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(db.BACKUP_DIR)

    def elegir_copia(self):
        archivo = dialogos.elegir("Bases SQLite (*.db)", db.BACKUP_DIR)
        with self._lock:
            self._restauracion = None
            if archivo:
                if archivo.suffix.lower() != ".db" or not archivo.is_file():
                    raise ValueError("Elegí una copia de Gestor Pro con extensión .db.")
                token = uuid4().hex
                self._restauracion = (token, archivo)
                return {"id": token, "nombre": archivo.name}

    def restaurar_copia(self, token):
        with self._lock:
            if not self._restauracion or self._restauracion[0] != token:
                raise ValueError("Volvé a elegir la copia para restaurarla.")
            archivo = self._restauracion[1]
            self._restauracion = None
            try:
                respaldo = db.restaurar_backup(archivo)
            except sqlite3.DatabaseError as exc:
                raise ValueError("No se pudo restaurar la copia. Revisá que sea una base válida de Gestor Pro.") from exc
            self._reiniciar_sesion()
            return {"respaldo": respaldo.name, "info": self.informacion(), "sesion": self.sesion()}

    def _respaldo_cierre(self, window):
        try:
            with self._lock:
                db.crear_backup("cierre")
        except (OSError, sqlite3.Error) as exc:
            return window.create_confirmation_dialog(
                "Copia de seguridad", f"No se pudo guardar el respaldo.\n{exc}\n\n¿Cerrar de todos modos?"
            )
        return True

    def actualizar_al_iniciar(self, habilitado):
        preferencia = _preferencia_actualizaciones()
        if habilitado:
            preferencia.touch()
        else:
            preferencia.unlink(missing_ok=True)
        return preferencia.is_file()

    def buscar_actualizacion(self):
        from updates import check_for_update
        try:
            release = check_for_update(VERSION, "Gestor-Pro-v8.exe")
        except (OSError, ValueError, KeyError) as exc:
            raise ValueError("No se pudieron consultar las actualizaciones. Intentá más tarde.") from exc
        self._actualizacion = release
        return release["version"] if release else None

    def instalar_actualizacion(self, version):
        import webview
        from updates import install_update
        with self._lock:
            if not self._actualizacion or self._actualizacion["version"] != version:
                raise ValueError("Volvé a buscar actualizaciones antes de instalar.")
            release, self._actualizacion = self._actualizacion, None
        install_update(release)
        webview.windows[0].destroy()
