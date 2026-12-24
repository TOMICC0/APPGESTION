"""Selección de archivos con los diálogos nativos de la ventana activa."""
from pathlib import Path

import webview

if __package__:
    from .paths import REPORT_DIR
else:
    from paths import REPORT_DIR


def destino(nombre: str) -> Path | None:
    extension = Path(nombre).suffix.lower()
    tipo = {".txt": "Texto (*.txt)", ".xlsx": "Excel (*.xlsx)"}[extension]
    opcion = webview.windows[0].create_file_dialog(
        webview.FileDialog.SAVE, directory=str(REPORT_DIR),
        save_filename=nombre, file_types=(tipo,),
    )
    if not opcion:
        return None
    ruta = Path(opcion if isinstance(opcion, str) else opcion[0])
    if ruta.suffix.lower() != extension:
        ruta = Path(str(ruta) + extension)
        if ruta.exists():
            raise ValueError("Ese archivo ya existe. Elegí su nombre completo para sobrescribirlo.")
    return ruta


def elegir(tipo: str, carpeta: Path | None = None) -> Path | None:
    opcion = webview.windows[0].create_file_dialog(
        webview.FileDialog.OPEN, directory=str(carpeta or ""), file_types=(tipo,),
    )
    if not opcion:
        return None
    return Path(opcion if isinstance(opcion, str) else opcion[0])
