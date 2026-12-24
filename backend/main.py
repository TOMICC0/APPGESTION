"""Ventana de escritorio de Gestor Pro v7."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import webview

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
if not __package__ and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(ROOT))

from backend import database
from backend.escritorio import EscritorioAPI
from webview.dom import DOMEventHandler


def crear_ventana(dev=False):
    pagina = ROOT / "frontend" / "dist" / "index.html"
    if not dev and not pagina.is_file():
        raise SystemExit("Compilá la interfaz con npm --prefix frontend run build.")
    database.inicializar_db()
    pantallas = webview.screens
    principal = next((p for p in pantallas if p.x == 0 and p.y == 0), pantallas[0])
    ancho = min(1360, max(960, principal.width - 48))
    alto = min(840, max(620, principal.height - 80))
    api = EscritorioAPI()
    ventana = webview.create_window(
        "Gestor Pro | Precios y Stock",
        url="http://localhost:5173" if dev else str(pagina),
        js_api=api,
        width=ancho, height=alto, min_size=(960, 620),
        background_color="#0b0f17",
    )
    def conectar_arrastre():
        elemento = ventana.dom.document
        elemento.on("drop", DOMEventHandler(lambda e: api._soltar(ventana, e), prevent_default=True))

    ventana.events.loaded += conectar_arrastre
    ventana.events.closing += api._respaldo_cierre
    return ventana


def main():
    parser = argparse.ArgumentParser(description="Gestor Pro v7")
    parser.add_argument("--dev", action="store_true", help="Usar Vite en localhost:5173")
    args = parser.parse_args()
    dev = args.dev and not getattr(sys, "frozen", False)
    crear_ventana(dev)
    webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False
    webview.start(gui="edgechromium" if sys.platform == "win32" else None, debug=dev)


if __name__ == "__main__":
    main()
