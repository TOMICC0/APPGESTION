"""Rutas persistentes de Proyecto-App."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_DIR = Path(os.environ.get("GESTOR_PRO_DATA_DIR") or
               Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Proyecto-App")
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "inventario.db"
REPORT_DIR = APP_DIR / "Reportes"
REPORT_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR = APP_DIR / "Backups"
ASSET_DIR = Path(__file__).resolve().parent / "assets"
if not ASSET_DIR.is_dir():
    ASSET_DIR = ASSET_DIR.parent.parent / "assets"


def migrate_legacy_database() -> None:
    """Conserva la base antigua situada junto al programa."""
    if DB_PATH.exists() or os.environ.get("GESTOR_PRO_DATA_DIR"):
        return
    base = Path(__file__).resolve().parent
    carpetas = [Path(sys.executable).resolve().parent] if getattr(sys, "frozen", False) else [base, base.parent]
    for carpeta in carpetas:
        legacy = carpeta / "inventario.db"
        if legacy.is_file() and legacy != DB_PATH:
            shutil.copy2(legacy, DB_PATH)
            return
