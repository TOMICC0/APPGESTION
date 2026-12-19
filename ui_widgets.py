"""Controles compartidos por las vistas de Gestor Pro."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

BG = ("#eef2f8", "#0f172a")
CARD = ("#ffffff", "#1e293b")
SIDE = ("#e0e7f3", "#111827")
BORDER = ("#ccd6e5", "#334155")
TEXT = ("#17243c", "#f1f5f9")
MUTED = ("#465870", "#a8b6cb")
PRIMARY = ("#4338ca", "#5046db")
HOVER = ("#3730a3", "#4338ca")
SECONDARY = ("#e4e9f6", "#334155")
SECOND_HOVER = ("#d0d9ef", "#475569")
OK = ("#047857", "#6ee7b7")
WARN = ("#92400e", "#fcd34d")
ERROR = ("#b91c1c", "#fca5a5")
INDIGO = ("#4338ca", "#c4b5fd")


def color(paleta):
    return paleta[ctk.get_appearance_mode() == "Dark"]


def moneda(valor):
    if valor is None:
        return "—"
    numero = f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"$ {numero}"


def porcentaje(valor):
    return "—" if valor is None else f"{valor:+.2f} %".replace(".", ",")


def tarjeta(parent):
    return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER)


def grupo(parent):
    return ctk.CTkFrame(parent, fg_color="transparent")


def texto(parent, value, *, size=13, bold=False, tone=TEXT, **kwargs):
    return ctk.CTkLabel(parent, text=value, font=ctk.CTkFont(size=size, weight="bold" if bold else "normal"),
                        text_color=tone, anchor="w", **kwargs)


def boton(parent, label, command, *, kind="secondary", width=90):
    colores = {
        "secondary": (SECONDARY, SECOND_HOVER, TEXT),
        "primary": (PRIMARY, HOVER, "#ffffff"),
        "success": ("#047857", "#065f46", "#ffffff"),
    }[kind]
    return ctk.CTkButton(parent, text=label, command=command, width=width, height=32,
                         fg_color=colores[0], hover_color=colores[1], text_color=colores[2],
                         corner_radius=7, font=ctk.CTkFont(size=12, weight="bold"))


def campo(parent, variable, *, width=120):
    return ctk.CTkEntry(parent, textvariable=variable, width=width, height=32, border_width=1, border_color=BORDER)


def menu(parent, variable, opciones, callback=None, *, width=120):
    return ctk.CTkOptionMenu(parent, variable=variable, values=list(opciones), command=callback,
                             width=width, height=30, fg_color=SECONDARY, button_color=SECONDARY,
                             button_hover_color=SECOND_HOVER, text_color=TEXT, dynamic_resizing=False)


def encabezado(parent, title, detail=None):
    texto(parent, title, size=16, bold=True).pack(fill="x", padx=14, pady=(10, 0))
    if detail:
        texto(parent, detail, size=12, tone=MUTED).pack(fill="x", padx=14, pady=(0, 4))


def kpis(parent, titulos):
    panel = grupo(parent)
    valores = {}
    for i, (nombre, simbolo, ayuda, tono) in enumerate(titulos):
        panel.grid_columnconfigure(i, weight=1, uniform="kpi")
        tarjeta_kpi = tarjeta(panel)
        tarjeta_kpi.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 5, 0 if i == 3 else 5))
        tarjeta_kpi.grid_columnconfigure(0, weight=1)
        texto(tarjeta_kpi, nombre, size=12, bold=True, tone=MUTED).grid(row=0, column=0, sticky="ew", padx=12, pady=(7, 0))
        valores[nombre] = texto(tarjeta_kpi, "—", size=25, bold=True)
        valores[nombre].grid(row=1, column=0, sticky="ew", padx=12)
        texto(tarjeta_kpi, simbolo, size=18, bold=True, tone=tono).grid(row=1, column=1, sticky="e", padx=(0, 11))
        texto(tarjeta_kpi, ayuda, size=10, tone=MUTED).grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6))
    return panel, valores


class Tabla(ctk.CTkFrame):
    """Tabla con claves estables, orden por encabezado y scroll bajo demanda."""

    def __init__(self, parent, columnas, *, height=6):
        super().__init__(parent, fg_color="transparent")
        self.columnas = columnas
        self.filas = []
        self.orden = None
        self.inverso = False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columnas], show="headings",
                                 selectmode="browse", height=height, style="Gestor.Treeview")
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview, style="Gestor.Vertical.TScrollbar")
        self.scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=self._scroll)
        for clave, etiqueta, ancho, expandir, alinear in columnas:
            self.tree.heading(clave, text=etiqueta, anchor=alinear, command=lambda c=clave: self._ordenar(c))
            self.tree.column(clave, width=ancho, minwidth=min(ancho, 44), stretch=expandir, anchor=alinear)
        self.actualizar_tema()

    @staticmethod
    def estilo(root):
        style = ttk.Style(root)
        style.theme_use("clam")
        escala = root._get_window_scaling()
        style.configure("Gestor.Treeview", background=color(CARD), fieldbackground=color(CARD),
                        foreground=color(TEXT), borderwidth=0, rowheight=int(28 * escala),
                        font=("Segoe UI", max(9, int(10 * escala))))
        style.map("Gestor.Treeview", background=[("selected", color(PRIMARY))],
                  foreground=[("selected", "#ffffff")])
        style.configure("Gestor.Treeview.Heading", background=color(SECONDARY), foreground=color(TEXT),
                        font=("Segoe UI", max(9, int(9 * escala)), "bold"), padding=(5, max(3, int(5 * escala))))
        style.map("Gestor.Treeview.Heading", background=[("active", color(SECOND_HOVER))])
        style.configure("Gestor.Vertical.TScrollbar", background=color(SECONDARY),
                        troughcolor=color(CARD), bordercolor=color(CARD), arrowcolor=color(MUTED))

    def actualizar_tema(self):
        self.tree.tag_configure("par", background=color(CARD))
        self.tree.tag_configure("impar", background=color(("#eff3fa", "#253248")))
        for nombre, tono in (("ok", OK), ("alerta", WARN), ("error", ERROR), ("nuevo", INDIGO), ("suave", MUTED)):
            self.tree.tag_configure(nombre, foreground=color(tono))

    def _scroll(self, inicio, fin):
        self.scroll.set(inicio, fin)
        if float(inicio) <= 0 and float(fin) >= 1:
            self.scroll.grid_remove()
        else:
            self.scroll.grid()

    def seleccionado(self):
        ids = self.tree.selection()
        return ids[0] if ids else None

    def cargar(self, filas):
        self.filas = list(filas)
        self._dibujar()

    def _ordenar(self, campo):
        self.inverso = self.orden == campo and not self.inverso
        self.orden = campo
        self._dibujar()

    def _dibujar(self):
        elegido = self.seleccionado()
        posicion = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        filas = self.filas
        for clave, etiqueta, *_ in self.columnas:
            sufijo = (" ▼" if self.inverso else " ▲") if clave == self.orden else ""
            self.tree.heading(clave, text=etiqueta + sufijo)
        if self.orden is not None:
            indice = next(i for i, c in enumerate(self.columnas) if c[0] == self.orden)
            filas = sorted(filas, key=lambda f: self._clave(f[3][indice]), reverse=self.inverso)
        for i, (iid, valores, tono, _) in enumerate(filas):
            self.tree.insert("", "end", iid=str(iid), values=valores, tags=("impar" if i % 2 else "par", tono))
        if elegido and self.tree.exists(elegido):
            self.tree.selection_set(elegido)
        self.tree.yview_moveto(posicion if elegido else 0)

    @staticmethod
    def _clave(valor):
        if valor is None:
            return (0, "")
        if isinstance(valor, (float, int)):
            return (1, valor)
        return (2, str(valor).casefold())


def fila(iid, valores, tono="", orden=None):
    return (iid, valores, tono, valores if orden is None else orden)
