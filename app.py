"""Gestor Pro de precios, inventario y caja."""
from __future__ import annotations

import os
import sqlite3
import sys
import threading
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox
from uuid import uuid4

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
from PIL import Image

import database as db
import processor as listas
from paths import ASSET_DIR, BACKUP_DIR, REPORT_DIR
from ui_widgets import (
    BG, BORDER, CARD, ERROR, HOVER, INDIGO, MUTED, OK, PRIMARY, SIDE, TEXT, WARN,
    Tabla, boton, campo, color, encabezado, fila, grupo, kpis, menu, moneda,
    porcentaje, tarjeta, texto,
)
from updates import check_for_update, install_update

VISTAS = {
    "Inicio": ("⌂", "Ventas y alertas de inventario de tu comercio."),
    "Actualizar Precios": ("↻", "Revisa la lista del proveedor antes de aplicar los cambios."),
    "Inventario y Stock": ("▦", "Administra el catálogo y registra entradas y salidas."),
    "Caja Rápida": ("$", "Escanea un código o busca un producto para cobrar."),
    "Historial de Ventas": ("≡", "Consulta tickets, anulaciones y cierres de caja."),
    "Configuración": ("⚙", "Personaliza el comercio y administra tus copias de seguridad."),
}
SIN_COLUMNA = "—"
FILTROS_PRECIOS = ("Todos", "Subió", "Bajó", "Sin cambios", "Nuevo")


class GestorApp(ctk.CTk):
    def __init__(self):
        db.inicializar_db()
        self.configuracion = db.configuracion()
        ctk.set_appearance_mode(self.configuracion["tema"])
        ctk.set_default_color_theme("blue")
        super().__init__()
        self.title("Gestor Pro | Precios y Stock")
        ancho, alto = min(1280, self.winfo_screenwidth()), min(720, self.winfo_screenheight())
        self.geometry(f"{ancho}x{alto}+{(self.winfo_screenwidth()-ancho)//2}+{max(0,(self.winfo_screenheight()-alto)//2-20)}")
        self.minsize(1100, 680)
        self.configure(fg_color=BG)
        try:
            if (ASSET_DIR / "icon.ico").is_file():
                self.iconbitmap(str(ASSET_DIR / "icon.ico"))
        except (tk.TclError, OSError):
            pass
        self.vistas = {}
        self.buscadores = {}
        self.tablas = []
        self.activa = ""
        self.toast_widget = None
        self.toast_timer = None
        Tabla.estilo(self)
        self._shell()
        for nombre, crear in zip(VISTAS, (self._inicio, self._precios, self._inventario, self._caja,
                                         self._historial, self._preferencias), strict=True):
            vista = grupo(self.contenido)
            vista.grid_columnconfigure(0, weight=1)
            self.vistas[nombre] = vista
            crear(vista)
        self.mostrar("Inicio")
        self.bind("<Control-f>", self._enfocar_busqueda)
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        if getattr(sys, "frozen", False):
            self.after(800, self._buscar_actualizacion)

    def _shell(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=SIDE)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(8, weight=1)
        brand = grupo(sidebar)
        brand.grid(row=0, column=0, sticky="ew", padx=14, pady=(22, 22))
        self.logo = ctk.CTkLabel(brand, text="G", width=40, height=40, fg_color=PRIMARY, corner_radius=10,
                                 text_color="white", font=ctk.CTkFont(size=22, weight="bold"))
        self.logo.grid(row=0, column=0, rowspan=2, padx=(0, 9))
        self.marca = texto(brand, "Gestor Pro", size=17, bold=True)
        self.marca.grid(row=0, column=1, sticky="w")
        texto(brand, "Precios y Stock", tone=MUTED, size=11).grid(row=1, column=1, sticky="w")
        self._poner_logo()
        texto(sidebar, "MENÚ PRINCIPAL", size=10, bold=True, tone=MUTED).grid(row=1, column=0, padx=18, sticky="w")
        self.nav = {}
        for i, (nombre, (simbolo, _)) in enumerate(VISTAS.items(), 2):
            nav = ctk.CTkButton(sidebar, text=f"{simbolo}    {nombre}", anchor="w", height=39,
                                corner_radius=8, fg_color="transparent", hover_color=BORDER,
                                text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold"),
                                command=lambda n=nombre: self.mostrar(n))
            nav.grid(row=i, column=0, sticky="ew", padx=11, pady=3)
            self.nav[nombre] = nav
        pie = tarjeta(sidebar)
        pie.grid(row=9, column=0, sticky="ew", padx=11, pady=14)
        texto(pie, "ESTADO DEL INVENTARIO", size=10, tone=MUTED, bold=True).pack(anchor="w", padx=11, pady=(9, 0))
        self.total_sidebar = texto(pie, "", bold=True)
        self.total_sidebar.pack(anchor="w", padx=11)
        self.alertas_sidebar = texto(pie, "", size=12)
        self.alertas_sidebar.pack(anchor="w", padx=11, pady=(0, 9))
        principal = grupo(self)
        principal.grid(row=0, column=1, sticky="nsew", padx=18, pady=(10, 14))
        principal.grid_columnconfigure(0, weight=1)
        principal.grid_rowconfigure(1, weight=1)
        cabecera = grupo(principal)
        cabecera.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        self.titulo = texto(cabecera, "", size=24, bold=True)
        self.titulo.pack(fill="x")
        self.subtitulo = texto(cabecera, "", size=13, tone=MUTED)
        self.subtitulo.pack(fill="x")
        self.contenido = grupo(principal)
        self.contenido.grid(row=1, column=0, sticky="nsew")
        self.contenido.grid_rowconfigure(0, weight=1)
        self.contenido.grid_columnconfigure(0, weight=1)

    def _poner_logo(self):
        self.marca.configure(text=self._recortar(self.configuracion["comercio"], 17))
        ruta = self.configuracion["logo"]
        for archivo in ([Path(ruta)] if ruta else []) + [ASSET_DIR / "logo.png"]:
            try:
                with Image.open(archivo) as imagen:
                    imagen = imagen.convert("RGBA")
                    imagen.thumbnail((36, 36), Image.Resampling.LANCZOS)
                logo = ctk.CTkImage(light_image=imagen, dark_image=imagen, size=imagen.size)
                self.logo.configure(image=logo, text="")
                return
            except (OSError, ValueError):
                continue
        self.logo.configure(image=None, text="G")

    @staticmethod
    def _recortar(value, limite):
        return value if len(value) <= limite else value[:limite-1] + "…"

    def mostrar(self, nombre):
        if self.activa:
            self.vistas[self.activa].grid_remove()
            self.nav[self.activa].configure(fg_color="transparent", hover_color=BORDER, text_color=TEXT)
        self.activa = nombre
        self.vistas[nombre].grid(row=0, column=0, sticky="nsew")
        self.nav[nombre].configure(fg_color=PRIMARY, hover_color=HOVER, text_color="white")
        self.titulo.configure(text=nombre)
        self.subtitulo.configure(text=VISTAS[nombre][1])
        if nombre == "Inicio":
            self.refrescar_inicio()
        elif nombre == "Inventario y Stock":
            self.refrescar_inventario()
        elif nombre == "Caja Rápida":
            self.refrescar_caja()
        elif nombre == "Historial de Ventas":
            self.seguro(self.refrescar_historial)
        self._pie()

    def _pie(self):
        activos = db.buscar_productos()
        alertas = sum(p["stock_actual"] <= p["stock_minimo"] for p in activos)
        self.total_sidebar.configure(text=f"{len(activos)} productos")
        self.alertas_sidebar.configure(text=f"{alertas} en stock bajo", text_color=WARN if alertas else OK)

    def _enfocar_busqueda(self, _event=None):
        buscador = self.buscadores.get(self.activa)
        if buscador:
            buscador.focus_set()
            buscador.select_range(0, "end")
        return "break"

    def toast(self, mensaje, error=False):
        self._quitar_toast()
        self.toast_widget = tarjeta(self)
        tono = ERROR if error else OK
        self.toast_widget.configure(border_color=tono)
        texto(self.toast_widget, mensaje, tone=tono, wraplength=360, justify="left").pack(padx=14, pady=10)
        self.toast_widget.place(relx=1, rely=1, x=-18, y=-17, anchor="se")
        self.toast_widget.lift()
        self.toast_timer = self.after(6500 if error else 4000, self._quitar_toast)

    def _quitar_toast(self):
        if self.toast_timer:
            self.after_cancel(self.toast_timer)
            self.toast_timer = None
        if self.toast_widget:
            self.toast_widget.destroy()
            self.toast_widget = None

    def seguro(self, accion):
        try:
            return accion()
        except (ValueError, OSError, sqlite3.Error, OverflowError) as exc:
            self.toast(str(exc), error=True)
            return None

    def accion(self, parent, label, callback, **kwargs):
        return boton(parent, label, lambda: self.seguro(callback), **kwargs)

    def tabla(self, parent, columnas, **kwargs):
        widget = Tabla(parent, columnas, **kwargs)
        self.tablas.append(widget)
        return widget

    def _inicio(self, vista):
        panel, self.kpi_inicio = kpis(vista, [
            ("Facturado Hoy", "$", "Ventas confirmadas de hoy", OK),
            ("Ventas del Mes", "≡", "Tickets confirmados", INDIGO),
            ("Ganancia Estimada", "↗", "Del mes · solo tickets con costo", OK),
            ("Stock Bajo", "!", "Productos activos en alerta", WARN),
        ])
        panel.grid(row=0, sticky="ew", pady=(0, 10))
        vista.grid_rowconfigure(1, weight=1)
        dos = grupo(vista)
        dos.grid(row=1, sticky="nsew")
        dos.grid_columnconfigure(0, weight=5)
        dos.grid_columnconfigure(1, weight=4, minsize=285)
        dos.grid_rowconfigure((0, 1), weight=1, uniform="inicio")
        grafico = tarjeta(dos)
        grafico.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 10))
        encabezado(grafico, "Ventas de los últimos 7 días", "Importes diarios de ventas confirmadas")
        self.figura = Figure(figsize=(4, 2.3), dpi=100)
        self.eje = self.figura.add_subplot(111)
        self.figura.subplots_adjust(left=.20, right=.96, bottom=.13, top=.92)
        self.grafico = FigureCanvasTkAgg(self.figura, master=grafico)
        self.grafico.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=(6, 12))
        top = tarjeta(dos)
        top.grid(row=0, column=1, sticky="nsew", pady=(0, 5))
        encabezado(top, "Top 5 más vendidos", "Unidades vendidas este mes")
        self.top = self.tabla(top, [("producto", "Producto", 155, True, "w"), ("cantidad", "Unidades", 68, False, "e")], height=5)
        self.top.pack(fill="both", expand=True, padx=10, pady=(3, 10))
        criticos = tarjeta(dos)
        criticos.grid(row=1, column=1, sticky="nsew", pady=(5, 0))
        encabezado(criticos, "Productos críticos")
        self.criticos = self.tabla(criticos, [("producto", "Producto", 155, True, "w"),
                                            ("stock", "Stock", 54, False, "e"),
                                            ("minimo", "Mínimo", 61, False, "e")], height=4)
        self.criticos.pack(fill="both", expand=True, padx=10, pady=(4, 2))
        self.criticos.tree.bind("<Double-1>", lambda _e: self.seguro(self._abrir_criticos))
        self.accion(criticos, "Ver en inventario", self._abrir_criticos).pack(anchor="e", padx=10, pady=(2, 9))

    def _abrir_criticos(self):
        self.inv_busqueda.set(self.criticos.seleccionado() or "")
        self.inv_categoria.set("Todas")
        self.inv_estado.set("Stock Bajo")
        self.mostrar("Inventario y Stock")

    def refrescar_inicio(self):
        datos = db.dashboard()
        valores = (moneda(datos["hoy"]), datos["ventas_mes"], moneda(datos["ganancia"]), len(datos["criticos"]))
        for etiqueta, valor in zip(self.kpi_inicio.values(), valores, strict=True):
            etiqueta.configure(text=str(valor))
        self.kpi_inicio["Stock Bajo"].configure(text_color=WARN if datos["criticos"] else OK)
        self.top.cargar(fila(p["codigo"], (p["producto"], p["cantidad"])) for p in datos["top"])
        self.criticos.cargar(fila(p["codigo"], (p["producto"], p["stock_actual"], p["stock_minimo"]),
                                 "error" if p["stock_actual"] == 0 else "alerta") for p in datos["criticos"])
        dias, totales = zip(*datos["dias"])
        eje = self.eje
        eje.clear()
        self.figura.set_facecolor(color(CARD))
        eje.set_facecolor(color(CARD))
        barras = eje.bar(range(7), totales, width=.56, color=[color(PRIMARY)] * 6 + ["#0d9488"], zorder=3)
        eje.bar_label(barras, labels=[moneda(n).split(",")[0] if n else "" for n in totales],
                      padding=4, color=color(TEXT), fontsize=8)
        eje.set_ylim(0, max(1, max(totales) * 1.25))
        eje.set_xticks(range(7), [d[8:10] + "/" + d[5:7] for d in dias])
        eje.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"$ {y/1000:.0f} mil" if y >= 1000 else f"$ {y:g}"))
        eje.tick_params(axis="both", colors=color(MUTED), labelsize=9, length=0, pad=5)
        eje.grid(axis="y", color=color(BORDER), linewidth=.7)
        for spine in eje.spines.values():
            spine.set_visible(False)
        self.grafico.draw_idle()

    def _buscar_actualizacion(self):
        def consultar():
            try:
                release = check_for_update()
                if release:
                    self.after(0, lambda: self._ofrecer_actualizacion(release))
            except (OSError, ValueError, RuntimeError):
                return
        threading.Thread(target=consultar, daemon=True).start()

    def _ofrecer_actualizacion(self, release):
        if messagebox.askyesno("Actualización disponible", f"¿Quieres instalar la versión {release['version']}?",
                              parent=self):
            def instalar():
                try:
                    install_update(release)
                except Exception as exc:
                    self.after(0, lambda msg=str(exc): self.toast(msg, error=True))
                else:
                    self.after(0, self.cerrar)
            threading.Thread(target=instalar, daemon=True).start()
    def _precios(self, vista):
        self.archivo = None
        self.tabla_proveedor = None
        self.resultados = []
        self.incluidas = set()
        self.analisis_vigente = False
        panel, self.kpi_precios = kpis(vista, [
            ("Total Productos", "≡", "Filas incluidas", INDIGO),
            ("Actualizados", "↻", "Códigos existentes incluidos", INDIGO),
            ("Aumento Prom.", "%", "Variación media del costo", WARN),
            ("Productos Nuevos", "+", "Códigos nuevos incluidos", OK),
        ])
        panel.grid(row=0, sticky="ew", pady=(0, 9))
        vista.grid_rowconfigure(2, weight=1)
        config = tarjeta(vista)
        config.grid(row=1, sticky="ew", pady=(0, 9))
        encabezado(config, "Proceso de actualización", "Sigue los pasos para cargar y aplicar la lista del proveedor.")
        entrada = grupo(config)
        entrada.pack(fill="x", padx=13, pady=(1, 3))
        entrada.grid_columnconfigure((0, 1), weight=1, uniform="precio")
        archivo = grupo(entrada)
        archivo.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        texto(archivo, "1 · Lista del proveedor", size=12, bold=True).pack(anchor="w")
        elegir = grupo(archivo)
        elegir.pack(fill="x")
        self.accion(elegir, "Elegir archivo (.xlsx, .csv, .pdf)", self._seleccionar_archivo).pack(side="left")
        self.nombre_archivo = texto(elegir, "Sin archivo", tone=MUTED, size=11)
        self.nombre_archivo.pack(side="left", padx=7)
        reglas = grupo(entrada)
        reglas.grid(row=0, column=1, sticky="ew")
        texto(reglas, "Reglas de precio", size=12, bold=True).pack(anchor="w")
        margen = grupo(reglas)
        margen.pack(fill="x")
        self.con_iva = tk.BooleanVar(value=False)
        self.iva_check = ctk.CTkCheckBox(margen, text="", width=22, checkbox_width=18, checkbox_height=18,
                                        variable=self.con_iva, fg_color=PRIMARY)
        self.iva_check.pack(side="left")
        self.iva_etiqueta = texto(margen, "", size=11)
        self.iva_etiqueta.pack(side="left", padx=(0, 11))
        self.iva_etiqueta.bind("<Button-1>", lambda _e: self.con_iva.set(not self.con_iva.get()))
        texto(margen, "Margen de ganancia", size=11).pack(side="left", padx=(0, 6))
        self.margen = tk.StringVar(value=self.configuracion["margen"])
        campo(margen, self.margen, width=54).pack(side="left")
        texto(margen, "%", size=11).pack(side="left", padx=(5, 0))
        perfil = grupo(config)
        perfil.pack(fill="x", padx=13, pady=(3, 0))
        texto(perfil, "Proveedor", size=12, bold=True).pack(side="left", padx=(0, 7))
        self.proveedor = tk.StringVar()
        self.cb_perfil = ctk.CTkComboBox(perfil, values=list(db.perfiles()), variable=self.proveedor, width=184,
                                         height=30, command=self._cargar_mapeo)
        self.cb_perfil.pack(side="left", padx=(0, 6))
        self.cb_perfil.bind("<Return>", lambda _e: self.seguro(self._cargar_mapeo))
        self.accion(perfil, "Guardar mapeo", self._guardar_mapeo).pack(side="left")
        mapa = grupo(config)
        mapa.pack(fill="x", padx=13, pady=(2, 5))
        self.mapeo, self.menus_mapeo = {}, {}
        for indice, (clave, (etiqueta, *_)) in enumerate(listas.CAMPOS.items()):
            mapa.grid_columnconfigure(indice, weight=1, uniform="mapeo")
            celda = grupo(mapa)
            celda.grid(row=0, column=indice, sticky="ew", padx=(0, 5) if indice < 5 else 0)
            texto(celda, etiqueta, size=11, tone=MUTED).pack(fill="x")
            self.mapeo[clave] = tk.StringVar(value=SIN_COLUMNA)
            selector = menu(celda, self.mapeo[clave], [SIN_COLUMNA], width=90)
            selector.pack(fill="x")
            self.menus_mapeo[clave] = selector
        acciones = grupo(config)
        acciones.pack(fill="x", padx=13, pady=(2, 10))
        self.accion(acciones, "Analizar y ver vista previa", self.analizar).pack(side="left", padx=(0, 6))
        self.aplicar_boton = self.accion(acciones, "2 · Aplicar Cambios", self.aplicar, kind="primary")
        self.aplicar_boton.pack(side="left", padx=(0, 6))
        self.aplicar_boton.configure(state="disabled")
        self.accion(acciones, "Abrir carpeta del reporte", self._abrir_reportes).pack(side="left", padx=(0, 6))
        self.accion(acciones, "Deshacer última actualización", self.deshacer).pack(side="right")
        self._etiqueta_iva()
        for var in (self.con_iva, self.margen, self.proveedor, *self.mapeo.values()):
            var.trace_add("write", self._invalidar_analisis)

        resultados = tarjeta(vista)
        resultados.grid(row=2, sticky="nsew")
        herramientas = grupo(resultados)
        herramientas.pack(fill="x", padx=12, pady=(8, 3))
        texto(herramientas, "Vista previa de resultados", size=15, bold=True).pack(side="left")
        self.filtro_precios = tk.StringVar(value="Todos")
        menu(herramientas, self.filtro_precios, FILTROS_PRECIOS, lambda _: self._dibujar_precios(), width=112).pack(side="right")
        self.excluir_boton = self.accion(herramientas, "Incluir / excluir fila", self._alternar_fila)
        self.excluir_boton.pack(side="right", padx=6)
        self.excluir_boton.configure(state="disabled")
        self.tabla_precios = self.tabla(resultados, [
            ("incluir", "Incluir", 60, False, "center"), ("codigo", "Código", 94, False, "w"),
            ("producto", "Producto", 185, True, "w"), ("ant", "Costo anterior", 110, False, "e"),
            ("nuevo", "Costo nuevo", 105, False, "e"), ("dif", "Diferencia %", 99, False, "e"),
            ("estado", "Estado", 117, False, "w"),
        ], height=4)
        self.tabla_precios.pack(fill="both", expand=True, padx=11, pady=(3, 0))
        self.tabla_precios.tree.bind("<Double-1>", self._doble_precio)
        self.tabla_precios.tree.bind("<space>", lambda _e: self.seguro(self._alternar_fila))
        self.estado_precios = texto(resultados, "Elige una lista y analiza sus precios.", tone=MUTED, size=11)
        self.estado_precios.pack(fill="x", padx=12, pady=(1, 4))

    def _etiqueta_iva(self):
        self.iva_etiqueta.configure(text=f"Sumar IVA ({self.configuracion['iva']} %)")

    def _invalidar_analisis(self, *_args):
        if self.analisis_vigente:
            self.analisis_vigente = False
            self.aplicar_boton.configure(state="disabled")
            self.excluir_boton.configure(state="disabled")
            self.estado_precios.configure(text="La configuración cambió. Analiza la lista nuevamente.")

    def _seleccionar_archivo(self):
        ruta = filedialog.askopenfilename(parent=self, filetypes=[("Listas de proveedor", "*.xlsx *.csv *.pdf")])
        if ruta:
            tabla = listas.leer_tabla(ruta)
            self._invalidar_analisis()
            self.archivo, self.tabla_proveedor = Path(ruta), tabla
            self.nombre_archivo.configure(text=self._recortar(self.archivo.name, 22))
            self._cargar_mapeo()
            self.estado_precios.configure(text=f"{len(tabla):,} filas leídas · analiza la lista para ver los cambios.")

    def _cargar_mapeo(self, _seleccion=None):
        if self.tabla_proveedor is None:
            return
        columnas = list(self.tabla_proveedor.columns)
        automatico = listas.detectar_mapeo(columnas)
        nombre = self.proveedor.get().strip().casefold()
        perfil = next((p for k, p in db.perfiles().items() if k.casefold() == nombre), {})
        for clave, selector in self.menus_mapeo.items():
            guardado = perfil.get(clave, automatico[clave])
            if guardado and guardado not in columnas:
                guardado = automatico[clave]
            self.mapeo[clave].set(guardado or SIN_COLUMNA)
            selector.configure(values=[SIN_COLUMNA, *columnas])

    def _mapeo_actual(self):
        return {clave: "" if v.get() == SIN_COLUMNA else v.get() for clave, v in self.mapeo.items()}

    def _guardar_mapeo(self):
        if self.tabla_proveedor is None:
            raise ValueError("Elige una lista antes de guardar su mapeo.")
        mapeo = self._mapeo_actual()
        listas.normalizar_lista(self.tabla_proveedor, mapeo)
        db.guardar_perfil(self.proveedor.get(), mapeo)
        self.cb_perfil.configure(values=list(db.perfiles()))
        self.toast("Perfil del proveedor guardado.")

    def analizar(self):
        if self.tabla_proveedor is None:
            raise ValueError("Elige una lista para analizar.")
        self._invalidar_analisis()
        resultados, descartadas, duplicadas = listas.analizar_precios(
            self.tabla_proveedor, self._mapeo_actual(), db.buscar_productos(incluir_archivados=True),
            self.configuracion["iva"] if self.con_iva.get() else 0, self.margen.get(),
        )
        self.resultados = resultados
        self.incluidas = {r["Codigo"] for r in resultados}
        self.analisis_vigente = True
        self.filtro_precios.set("Todos")
        self.excluir_boton.configure(state="normal")
        self._dibujar_precios()
        self.estado_precios.configure(text=f"{len(resultados)} códigos listos · {descartadas} filas inválidas · "
                                            f"{duplicadas} duplicadas (se usa la última válida).")

    def _dibujar_precios(self):
        filtro = self.filtro_precios.get()
        if filtro == "Nuevo":
            filtro = "Producto Nuevo"
        filas = []
        tonos = {"Subió": "alerta", "Bajó": "ok", "Producto Nuevo": "nuevo", "Sin cambios": "suave"}
        for r in self.resultados:
            if filtro not in ("Todos", r["Estado"]):
                continue
            incluido = "Sí" if r["Codigo"] in self.incluidas else "No"
            base = (incluido, r["Codigo"], r["Producto"])
            filas.append(fila(r["Codigo"], (*base, moneda(r["Costo anterior"]), moneda(r["Costo nuevo"]),
                                          porcentaje(r["Diferencia_%"]), r["Estado"]),
                              tonos[r["Estado"]] if incluido == "Sí" else "suave",
                              (*base, r["Costo anterior"], r["Costo nuevo"], r["Diferencia_%"], r["Estado"])))
        self.tabla_precios.cargar(filas)
        resumen = listas.resumir_precios([r for r in self.resultados if r["Codigo"] in self.incluidas])
        for etiqueta, valor in zip(self.kpi_precios.values(),
                                   (len(self.incluidas), resumen["actualizados"], porcentaje(resumen["aumento_promedio"]),
                                    resumen["nuevos"]), strict=True):
            etiqueta.configure(text=str(valor))
        self.aplicar_boton.configure(state="normal" if self.analisis_vigente and self.incluidas else "disabled")

    def _doble_precio(self, evento):
        if self.tabla_precios.tree.identify_row(evento.y):
            self.seguro(self._alternar_fila)

    def _alternar_fila(self):
        codigo = self.tabla_precios.seleccionado()
        if codigo and self.analisis_vigente:
            self.incluidas.symmetric_difference_update({codigo})
            self._dibujar_precios()

    def aplicar(self):
        if not self.analisis_vigente or not self.incluidas:
            raise ValueError("Analiza la lista e incluye las filas que quieras aplicar.")
        filas = [r for r in self.resultados if r["Codigo"] in self.incluidas]
        reporte = REPORT_DIR / f"Lista_Actualizada_{date.today().isoformat()}.xlsx"
        provisional = reporte.with_name(f".precios_{uuid4().hex}.xlsx")
        try:
            listas.exportar_reporte(filas, provisional)
            lote = db.aplicar_precios(filas, self.proveedor.get().strip(), self.archivo.name)
        except Exception:
            provisional.unlink(missing_ok=True)
            raise
        self.analisis_vigente = False
        self.excluir_boton.configure(state="disabled")
        self._dibujar_precios()
        self._pie()
        try:
            provisional.replace(reporte)
        except OSError:
            alternativo = REPORT_DIR / f"{reporte.stem}_lote_{lote}.xlsx"
            try:
                provisional.replace(alternativo)
            except OSError:
                alternativo = provisional
            reporte = alternativo
        self.estado_precios.configure(text=f"Lote {lote} aplicado · {reporte.name}")
        self.toast(f"Se aplicaron {len(filas)} filas y se generó el reporte.")

    def deshacer(self):
        if messagebox.askyesno("Deshacer actualización", "¿Quieres revertir los precios del último lote aplicado?",
                               parent=self):
            lote = db.deshacer_actualizacion()
            self._invalidar_analisis()
            self._pie()
            self.estado_precios.configure(text=f"Lote {lote} revertido. Analiza una lista para continuar.")
            self.toast(f"Se revirtió el lote {lote}.")

    @staticmethod
    def _abrir_reportes():
        os.startfile(REPORT_DIR)

    def _inventario(self, vista):
        vista.grid_rowconfigure(1, weight=1)
        filtros = tarjeta(vista)
        filtros.grid(row=0, sticky="ew", pady=(0, 9))
        linea = grupo(filtros)
        linea.pack(fill="x", padx=12, pady=10)
        self.inv_busqueda = tk.StringVar()
        self.inv_categoria = tk.StringVar(value="Todas")
        self.inv_estado = tk.StringVar(value="Todos")
        texto(linea, "Buscar", bold=True).pack(side="left", padx=(0, 7))
        buscador = campo(linea, self.inv_busqueda, width=155)
        buscador.pack(side="left", fill="x", expand=True, padx=(0, 13))
        self.buscadores["Inventario y Stock"] = buscador
        texto(linea, "Categoría", tone=MUTED).pack(side="left", padx=(0, 5))
        self.menu_categorias = menu(linea, self.inv_categoria, ["Todas"], lambda _: self.refrescar_inventario())
        self.menu_categorias.pack(side="left", padx=(0, 12))
        texto(linea, "Estado", tone=MUTED).pack(side="left", padx=(0, 5))
        menu(linea, self.inv_estado, ["Todos", "Stock Bajo", "Sin Stock", "Archivados"],
             lambda _: self.refrescar_inventario()).pack(side="left")
        panel = tarjeta(vista)
        panel.grid(row=1, sticky="nsew", pady=(0, 9))
        encabezado(panel, "Productos")
        self.inv_tabla = self.tabla(panel, [
            ("codigo", "Código", 87, False, "w"), ("producto", "Producto", 145, True, "w"),
            ("categoria", "Categoría", 94, False, "w"), ("costo", "Costo", 100, False, "e"),
            ("precio", "Precio venta", 106, False, "e"), ("stock", "Stock", 54, False, "e"),
            ("minimo", "Mín.", 47, False, "e"), ("estado", "Estado", 94, False, "w"),
        ])
        self.inv_tabla.pack(fill="both", expand=True, padx=11, pady=(5, 2))
        self.inv_info = texto(panel, "", tone=MUTED, size=11)
        self.inv_info.pack(fill="x", padx=12, pady=(0, 6))
        self.inv_tabla.tree.bind("<Double-1>", lambda _e: self.seguro(self.editar_producto))
        self.inv_busqueda.trace_add("write", lambda *_: self.refrescar_inventario())
        acciones = tarjeta(vista)
        acciones.grid(row=2, sticky="ew")
        linea = grupo(acciones)
        linea.pack(fill="x", padx=11, pady=10)
        self.accion(linea, "Nuevo", lambda: self.editar_producto(nuevo=True), kind="primary").pack(side="left", padx=(0, 6))
        self.accion(linea, "Editar", self.editar_producto).pack(side="left", padx=(0, 6))
        self.archivar_boton = self.accion(linea, "Archivar", self._archivar_producto)
        self.archivar_boton.pack(side="left", padx=(0, 6))
        self.accion(linea, "Ajustar Stock", self._ajustar_stock).pack(side="left")
        self.accion(linea, "Exportar Pedido de Reposición (.xlsx)", self._exportar_reposicion).pack(side="right")

    def refrescar_inventario(self):
        todos = db.buscar_productos(incluir_archivados=True)
        categorias = sorted({p["categoria"] for p in todos if p["categoria"]}, key=str.casefold)
        self.menu_categorias.configure(values=["Todas", *categorias])
        categoria = self.inv_categoria.get()
        if categoria not in ("Todas", *categorias):
            categoria = "Todas"
            self.inv_categoria.set(categoria)
        estado = self.inv_estado.get()
        productos = db.buscar_productos(self.inv_busqueda.get(), incluir_archivados=(estado == "Archivados"))
        filas = []
        for p in productos:
            if categoria != "Todas" and p["categoria"] != categoria:
                continue
            stock, minimo = p["stock_actual"], p["stock_minimo"]
            bajo = stock <= minimo
            if (estado == "Archivados" and p["activo"]) or (estado == "Stock Bajo" and not bajo):
                continue
            if estado == "Sin Stock" and stock != 0:
                continue
            etiqueta = "Archivado" if not p["activo"] else "Sin stock" if stock == 0 else "Stock Bajo" if bajo else "OK"
            tono = "suave" if not p["activo"] else "error" if bajo else "ok"
            base = (p["codigo"], p["producto"], p["categoria"] or "—")
            filas.append(fila(p["codigo"], (*base, moneda(p["costo_actual"]), moneda(p["precio_venta"]), stock, minimo, etiqueta),
                              tono, (*base, p["costo_actual"], p["precio_venta"], stock, minimo, etiqueta)))
        self.inv_tabla.cargar(filas)
        self.inv_info.configure(text=f"{len(filas)} productos" if filas else "No hay productos que coincidan con los filtros.")
        self.archivar_boton.configure(text="Reactivar" if estado == "Archivados" else "Archivar")

    def _producto_elegido(self):
        codigo = self.inv_tabla.seleccionado()
        producto = db.obtener_producto(codigo) if codigo else None
        if not producto:
            raise ValueError("Selecciona un producto de la tabla.")
        return producto

    def _dialogo(self, titulo, ancho, alto):
        ventana = ctk.CTkToplevel(self)
        ventana.title(titulo)
        ventana.configure(fg_color=BG)
        ventana.geometry(f"{ancho}x{alto}+{max(0,self.winfo_rootx()+45)}+{max(0,self.winfo_rooty()+65)}")
        ventana.transient(self)
        ventana.grab_set()
        ventana.focus_set()
        ventana.bind("<Escape>", lambda _e: ventana.destroy())
        return ventana

    def editar_producto(self, nuevo=False):
        producto = {} if nuevo else self._producto_elegido()
        ventana = self._dialogo("Nuevo producto" if nuevo else "Editar producto", 510, 382)
        panel = tarjeta(ventana)
        panel.pack(fill="both", expand=True, padx=12, pady=12)
        panel.grid_columnconfigure((0, 1), weight=1, uniform="edicion")
        variables = {}
        for i, (clave, etiqueta, defecto) in enumerate([
            ("codigo", "Código", ""), ("producto", "Nombre", ""), ("categoria", "Categoría", ""),
            ("marca", "Marca", ""), ("unidad", "Unidad", ""), ("proveedor", "Proveedor", ""),
            ("costo_actual", "Costo", "0"), ("precio_venta", "Precio de venta", "0"), ("stock_minimo", "Stock mínimo", "5"),
        ]):
            variable = tk.StringVar(value=str(producto.get(clave, defecto)))
            variables[clave] = variable
            celda = grupo(panel)
            celda.grid(row=i // 2, column=i % 2, sticky="ew", padx=10, pady=(3, 0))
            texto(celda, etiqueta, size=12).pack(fill="x")
            entrada = campo(celda, variable)
            entrada.pack(fill="x")
            if clave == "codigo" and not nuevo:
                entrada.configure(state="disabled")
        error = texto(panel, "", size=11, tone=ERROR, wraplength=445)
        error.grid(row=5, column=0, columnspan=2, sticky="ew", padx=10)

        def guardar():
            try:
                db.guardar_producto({k: v.get() for k, v in variables.items()}, nuevo=nuevo)
            except (ValueError, sqlite3.Error, OverflowError) as exc:
                error.configure(text=str(exc))
                return
            ventana.destroy()
            self._invalidar_analisis()
            self.refrescar_inventario()
            self._pie()
            self.toast("Producto guardado.")
        boton(panel, "Guardar producto", guardar, kind="primary").grid(row=6, column=1, sticky="e", padx=10, pady=5)

    def _archivar_producto(self):
        p = self._producto_elegido()
        archivar = bool(p["activo"])
        verbo = "archivar" if archivar else "reactivar"
        if messagebox.askyesno("Inventario", f"¿Quieres {verbo} {p['producto']}?", parent=self):
            db.archivar_producto(p["codigo"], archivar)
            self._invalidar_analisis()
            self.refrescar_inventario()
            self._pie()
            self.toast("Producto archivado." if archivar else "Producto reactivado.")

    def _ajustar_stock(self):
        p = self._producto_elegido()
        ventana = self._dialogo("Ajustar stock", 365, 280)
        panel = tarjeta(ventana)
        panel.pack(fill="both", expand=True, padx=12, pady=12)
        encabezado(panel, self._recortar(p["producto"], 35), f"Stock actual {p['stock_actual']} unidades")
        motivo = tk.StringVar(value=db.AJUSTES[0])
        cantidad = tk.StringVar()
        menu(panel, motivo, db.AJUSTES, width=185).pack(anchor="w", padx=14, pady=4)
        texto(panel, "Variación en unidades (+ suma, − resta)", size=11).pack(anchor="w", padx=14)
        campo(panel, cantidad).pack(anchor="w", padx=14)
        error = texto(panel, "", size=11, tone=ERROR, wraplength=298)
        error.pack(fill="x", padx=14)

        def guardar():
            try:
                stock = db.ajustar_stock(p["codigo"], int(cantidad.get()), motivo.get())
            except (ValueError, sqlite3.Error, OverflowError) as exc:
                error.configure(text=str(exc))
                return
            ventana.destroy()
            self.refrescar_inventario()
            self._pie()
            self.toast(f"Stock ajustado a {stock} unidades.")
        boton(panel, "Registrar ajuste", guardar, kind="primary").pack(anchor="e", padx=14, pady=5)

    def _exportar_reposicion(self):
        productos = db.buscar_productos()
        if not any(p["stock_actual"] <= p["stock_minimo"] for p in productos):
            raise ValueError("No hay productos activos que requieran reposición.")
        ruta = self._elegir_destino("Pedido_Reposicion", ".xlsx")
        if ruta:
            listas.exportar_reposicion(ruta, productos)
            self.toast("Pedido de reposición exportado.")

    def _elegir_destino(self, nombre, extension):
        return filedialog.asksaveasfilename(parent=self, initialdir=REPORT_DIR, defaultextension=extension,
                                           initialfile=f"{nombre}_{date.today().isoformat()}{extension}",
                                           filetypes=[(extension.upper()[1:], "*" + extension)])
    def _caja(self, vista):
        vista.grid_rowconfigure(0, weight=1)
        vista.grid_columnconfigure(0, weight=4, uniform="caja")
        vista.grid_columnconfigure(1, weight=6, uniform="caja")
        selector = tarjeta(vista)
        selector.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        encabezado(selector, "Agregar productos", "Escanea o busca por código y pulsa Enter.")
        self.pos_busqueda = tk.StringVar()
        entrada = campo(selector, self.pos_busqueda)
        entrada.pack(fill="x", padx=12, pady=(4, 8))
        self.buscadores["Caja Rápida"] = entrada
        entrada.bind("<Return>", self._agregar_desde_busqueda)
        self.pos_busqueda.trace_add("write", lambda *_: self._refrescar_lista_pos())
        self.lista_pos = self.tabla(selector, [
            ("codigo", "Código", 82, False, "w"), ("producto", "Producto", 100, True, "w"),
            ("precio", "Precio", 95, False, "e"), ("stock", "Stock", 51, False, "e"),
        ])
        self.lista_pos.pack(fill="both", expand=True, padx=11, pady=(0, 4))
        self.lista_pos.tree.bind("<Double-1>", self._agregar_seleccion_pos)
        self.lista_pos.tree.bind("<Return>", self._agregar_seleccion_pos)
        self.accion(selector, "Agregar seleccionado", self._agregar_seleccion_pos).pack(anchor="e", padx=11, pady=(4, 10))
        ticket = tarjeta(vista)
        ticket.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        encabezado(ticket, "Carrito / Ticket")
        self.carrito = {}
        self.facturado_pos = texto(ticket, "", tone=MUTED, size=11)
        self.facturado_pos.pack(fill="x", padx=12)
        self.ticket_tabla = self.tabla(ticket, [
            ("producto", "Producto", 160, True, "w"), ("cantidad", "Cant.", 50, False, "e"),
            ("precio", "Precio unitario", 100, False, "e"), ("total", "Subtotal", 105, False, "e"),
        ], height=4)
        self.ticket_tabla.pack(fill="both", expand=True, padx=12, pady=(5, 2))
        controles = grupo(ticket)
        controles.pack(fill="x", padx=12, pady=(2, 4))
        for etiqueta, cambio in (("−", -1), ("+", 1), ("Quitar", None)):
            self.accion(controles, etiqueta, lambda n=cambio: self._cambiar_ticket(n),
                        width=64 if cambio is None else 36).pack(side="left", padx=(0, 5))
        self.comprobante_boton = self.accion(controles, "Guardar último comprobante", self._guardar_comprobante)
        self.comprobante_boton.pack(side="right")
        self.comprobante_boton.configure(state="disabled")
        self.ultimo_comprobante = None
        cobro = grupo(ticket)
        cobro.pack(fill="x", padx=12, pady=(1, 2))
        cobro.grid_columnconfigure((0, 1), weight=1, uniform="cobro")
        grupo_descuento = grupo(cobro)
        grupo_descuento.grid(row=0, column=0, sticky="ew", padx=(0, 7))
        texto(grupo_descuento, "Descuento opcional", size=11, tone=MUTED).pack(fill="x")
        self.tipo_descuento = tk.StringVar(value="%")
        self.descuento = tk.StringVar(value="0")
        campo(grupo_descuento, self.descuento, width=75).pack(side="left", padx=(0, 5))
        menu(grupo_descuento, self.tipo_descuento, ("%", "$"), width=59).pack(side="left")
        grupo_pago = grupo(cobro)
        grupo_pago.grid(row=0, column=1, sticky="ew")
        texto(grupo_pago, "Medio de pago", size=11, tone=MUTED).pack(fill="x")
        self.pago = tk.StringVar(value="Efectivo")
        menu(grupo_pago, self.pago, db.PAGOS, width=142).pack(anchor="w")
        grupo_recibido = grupo(cobro)
        grupo_recibido.grid(row=1, column=0, sticky="ew", padx=(0, 7), pady=(2, 0))
        texto(grupo_recibido, "Efectivo recibido", size=11, tone=MUTED).pack(fill="x")
        self.recibido = tk.StringVar()
        self.recibido_entrada = campo(grupo_recibido, self.recibido, width=130)
        self.recibido_entrada.pack(anchor="w")
        self.recibido_entrada.configure(placeholder_text="Importe exacto")
        self.vuelto = texto(cobro, "", size=12, tone=OK)
        self.vuelto.grid(row=1, column=1, sticky="sw")
        totales = grupo(ticket)
        totales.pack(fill="x", padx=12, pady=(1, 5))
        self.subtotal_ticket = texto(totales, "", size=11, tone=MUTED)
        self.subtotal_ticket.pack(fill="x")
        self.total_ticket = texto(totales, "", size=30, bold=True)
        self.total_ticket.pack(fill="x")
        self.pagar_boton = self.accion(ticket, "Confirmar Venta", self.confirmar_venta, kind="success")
        self.pagar_boton.pack(fill="x", padx=12, pady=(0, 11))
        for var in (self.pago, self.tipo_descuento, self.descuento, self.recibido):
            var.trace_add("write", lambda *_: self._totales_pos())

    def _refrescar_lista_pos(self):
        productos = db.buscar_productos(self.pos_busqueda.get())
        self.lista_pos.cargar(fila(p["codigo"],
                                  (p["codigo"], p["producto"], moneda(p["precio_venta"]), p["stock_actual"]),
                                  "suave" if not p["stock_actual"] else "",
                                  (p["codigo"], p["producto"], p["precio_venta"], p["stock_actual"])) for p in productos)

    def refrescar_caja(self):
        self._refrescar_lista_pos()
        self._dibujar_ticket()
        cantidad, total = db.resumen_ventas_hoy()
        self.facturado_pos.configure(text=f"Hoy · {cantidad} ventas · {moneda(total)} facturado")

    def _agregar_desde_busqueda(self, _evento):
        def agregar():
            consulta = self.pos_busqueda.get().strip()
            if not consulta:
                return
            encontrados = db.buscar_productos(consulta)
            codigo = listas.normalizar_codigo(consulta)
            exacto = db.obtener_producto(codigo)
            if exacto and exacto["activo"]:
                self._incrementar_pos(codigo, 1)
            elif len(encontrados) == 1:
                self._incrementar_pos(encontrados[0]["codigo"], 1)
            else:
                raise ValueError("Selecciona un resultado o ingresa el código completo.")
            self.pos_busqueda.set("")
        self.seguro(agregar)
        return "break"

    def _agregar_seleccion_pos(self, _evento=None):
        def agregar():
            codigo = self.lista_pos.seleccionado()
            if not codigo:
                raise ValueError("Selecciona un producto para agregar.")
            self._incrementar_pos(codigo, 1)
        self.seguro(agregar)
        return "break"

    def _incrementar_pos(self, codigo, cambio):
        unidades = self.carrito.get(codigo, 0) + cambio
        if unidades <= 0:
            self.carrito.pop(codigo, None)
        else:
            p = db.obtener_producto(codigo)
            if cambio > 0 and (not p or not p["activo"] or p["stock_actual"] < unidades):
                raise ValueError(f"Solo hay {p['stock_actual'] if p and p['activo'] else 0} unidades disponibles.")
            self.carrito[codigo] = unidades
        self._dibujar_ticket()

    def _cambiar_ticket(self, cambio):
        codigo = self.ticket_tabla.seleccionado()
        if not codigo:
            raise ValueError("Selecciona un ítem del ticket.")
        self._incrementar_pos(codigo, cambio if cambio is not None else -self.carrito[codigo])

    def _dibujar_ticket(self):
        self.precios_ticket = {}
        filas = []
        for codigo, cantidad in self.carrito.items():
            p = db.obtener_producto(codigo)
            precio = db.dinero(p["precio_venta"]) if p else db.dinero(0)
            self.precios_ticket[codigo] = precio
            nombre = p["producto"] if p else codigo
            disponible = p and p["activo"] and p["stock_actual"] >= cantidad
            filas.append(fila(codigo, (nombre, cantidad, moneda(precio), moneda(precio * cantidad)),
                              "" if disponible else "error", (nombre, cantidad, float(precio), float(precio * cantidad))))
        self.ticket_tabla.cargar(filas)
        self._totales_pos()

    def _totales_pos(self):
        efectivo = self.pago.get() == "Efectivo"
        self.recibido_entrada.configure(state="normal" if efectivo else "disabled")
        subtotal = sum(self.precios_ticket[c] * n for c, n in self.carrito.items()) if self.carrito else 0
        recibido = self.recibido.get().strip() or None
        try:
            montos = db.calcular_ticket(subtotal, self.tipo_descuento.get(), self.descuento.get() or 0,
                                        self.pago.get(), recibido)
        except ValueError:
            self.subtotal_ticket.configure(text="Revisa el descuento o el importe recibido.", text_color=ERROR)
            self.total_ticket.configure(text="—")
            self.vuelto.configure(text="")
            self.pagar_boton.configure(state="disabled")
            return
        self.subtotal_ticket.configure(text=f"Subtotal {moneda(subtotal)} · Descuento {moneda(montos['descuento'])}",
                                       text_color=MUTED)
        self.total_ticket.configure(text=moneda(montos["total"]))
        falta = efectivo and montos["recibido"] < montos["total"]
        leyenda = f"Faltan {moneda(montos['total'] - montos['recibido'])}" if falta else f"Vuelto {moneda(montos['vuelto'])}"
        self.vuelto.configure(text=leyenda if efectivo else "", text_color=ERROR if falta else OK)
        self.pagar_boton.configure(state="normal" if self.carrito and not falta else "disabled")

    def confirmar_venta(self):
        try:
            ticket = db.registrar_ticket(self.carrito, self.pago.get(), self.tipo_descuento.get(),
                                         self.descuento.get() or 0, self.recibido.get().strip() or None,
                                         precios_esperados=self.precios_ticket)
        except ValueError:
            self._dibujar_ticket()
            raise
        self.ultimo_comprobante = ticket["id"]
        self.comprobante_boton.configure(state="normal")
        self.carrito.clear()
        self.recibido.set("")
        self.descuento.set("0")
        self.refrescar_caja()
        self._pie()
        self.buscadores["Caja Rápida"].focus_set()
        self.toast(f"Venta #{ticket['id']} registrada por {moneda(ticket['total'])}.")

    def _guardar_comprobante(self):
        venta_id = self.ultimo_comprobante
        if venta_id is None:
            raise ValueError("Registra una venta para guardar su comprobante.")
        with db.conectar() as conn:
            v = conn.execute("SELECT * FROM ventas WHERE id=?", (venta_id,)).fetchone()
        if not v:
            raise ValueError("El ticket ya no está en la base activa.")
        ruta = self._elegir_destino(f"Comprobante_{venta_id}", ".txt")
        if ruta:
            items = db.items_venta(venta_id)
            lineas = [self.configuracion["comercio"], f"Ticket #{venta_id} · {v['fecha_hora'].replace('T', ' ')}",
                      f"Medio de pago: {v['medio_pago']}", "ANULADO" if v["anulada"] else "Comprobante de venta", ""]
            lineas.extend(f"{i['cantidad']} × {i['producto']} ({i['codigo']})  {moneda(i['total'])}" for i in items)
            lineas.extend(("", f"Descuento: {moneda(v['descuento'])}", f"TOTAL: {moneda(v['total'])}"))
            if v["recibido"] is not None:
                lineas.extend((f"Recibido: {moneda(v['recibido'])}", f"Vuelto: {moneda(v['vuelto'])}"))
            Path(ruta).write_text("\n".join(lineas) + "\n", encoding="utf-8")
            self.toast("Comprobante guardado.")

    def _historial(self, vista):
        vista.grid_rowconfigure(1, weight=3)
        vista.grid_rowconfigure(2, weight=2)
        filtros = tarjeta(vista)
        filtros.grid(row=0, sticky="ew", pady=(0, 9))
        linea = grupo(filtros)
        linea.pack(fill="x", padx=11, pady=9)
        hoy = date.today()
        self.hist_desde = tk.StringVar(value=hoy.replace(day=1).isoformat())
        self.hist_hasta = tk.StringVar(value=hoy.isoformat())
        self.hist_pago = tk.StringVar(value="Todos")
        self.hist_busqueda = tk.StringVar()
        for variable, etiqueta in ((self.hist_desde, "Desde"), (self.hist_hasta, "Hasta"),
                                   (self.hist_busqueda, "Ticket")):
            caja = grupo(linea)
            caja.pack(side="left", padx=(0, 7))
            texto(caja, etiqueta, size=11, tone=MUTED).pack(fill="x")
            entrada = campo(caja, variable, width=96 if etiqueta != "Ticket" else 65)
            entrada.pack(fill="x")
            entrada.bind("<Return>", lambda _e: self.seguro(self.refrescar_historial))
            if etiqueta == "Ticket":
                self.buscadores["Historial de Ventas"] = entrada
        pago = grupo(linea)
        pago.pack(side="left", padx=(0, 7))
        texto(pago, "Medio de pago", size=11, tone=MUTED).pack(fill="x")
        menu(pago, self.hist_pago, ("Todos", *db.PAGOS, "Sin especificar"), width=117).pack()
        self.accion(linea, "Filtrar", self.refrescar_historial, kind="primary", width=66).pack(side="left", anchor="s")
        self.accion(linea, "Exportar Cierre de Caja (.xlsx)", self._exportar_cierre).pack(side="right", anchor="s")
        arriba = tarjeta(vista)
        arriba.grid(row=1, sticky="nsew", pady=(0, 9))
        encabezado(arriba, "Ventas registradas")
        self.ventas_tabla = self.tabla(arriba, [
            ("id", "Ticket", 65, False, "e"), ("fecha", "Fecha y hora", 151, True, "w"),
            ("pago", "Medio de pago", 125, False, "w"), ("uds", "Unidades", 76, False, "e"),
            ("total", "Total", 116, False, "e"), ("estado", "Estado", 108, False, "w"),
        ], height=4)
        self.ventas_tabla.pack(fill="both", expand=True, padx=11, pady=(4, 2))
        self.ventas_tabla.tree.bind("<<TreeviewSelect>>", self._ver_items)
        self.hist_info = texto(arriba, "", tone=MUTED, size=11)
        self.hist_info.pack(fill="x", padx=12, pady=(0, 5))
        abajo = tarjeta(vista)
        abajo.grid(row=2, sticky="nsew")
        barra = grupo(abajo)
        barra.pack(fill="x", padx=12, pady=(7, 4))
        self.items_titulo = texto(barra, "Ítems del ticket", size=15, bold=True)
        self.items_titulo.pack(side="left")
        self.anular_btn = self.accion(barra, "Anular Venta", self._anular_venta)
        self.anular_btn.pack(side="right")
        self.anular_btn.configure(state="disabled")
        self.ventas_items = self.tabla(abajo, [
            ("codigo", "Código", 102, False, "w"), ("producto", "Producto", 157, True, "w"),
            ("cant", "Cant.", 58, False, "e"), ("precio", "Precio unitario", 115, False, "e"),
            ("total", "Subtotal", 110, False, "e"),
        ], height=3)
        self.ventas_items.pack(fill="both", expand=True, padx=11, pady=(2, 10))
        self.ventas_visibles = {}

    def _consultar_historial(self):
        try:
            return db.buscar_ventas(self.hist_desde.get().strip(), self.hist_hasta.get().strip(),
                                    self.hist_pago.get(), self.hist_busqueda.get())
        except ValueError as exc:
            if "Invalid isoformat" in str(exc):
                raise ValueError("Usa fechas con el formato AAAA-MM-DD.") from None
            raise

    def refrescar_historial(self):
        ventas = self._consultar_historial()
        self.ventas_visibles = {str(v["id"]): v for v in ventas}
        filas = []
        for v in ventas:
            base = (v["id"], v["fecha_hora"].replace("T", " "), v["medio_pago"], v["cantidad"])
            estado = "Anulada" if v["anulada"] else "Confirmada"
            filas.append(fila(v["id"], (*base, moneda(v["total"]), estado), "error" if v["anulada"] else "ok",
                              (*base, v["total"], estado)))
        self.ventas_tabla.cargar(filas)
        efectivas = [v for v in ventas if not v["anulada"]]
        self.hist_info.configure(text=f"{len(efectivas)} confirmadas · {len(ventas)-len(efectivas)} anuladas · "
                                      f"{moneda(sum(v['total'] for v in efectivas))} facturado")
        self._ver_items()

    def _ver_items(self, _evento=None):
        v = self.ventas_visibles.get(self.ventas_tabla.seleccionado())
        self.anular_btn.configure(state="normal" if v and not v["anulada"] else "disabled")
        self.items_titulo.configure(text=f"Ítems del ticket #{v['id']}" if v else "Ítems del ticket")
        items = db.items_venta(v["id"]) if v else []
        self.ventas_items.cargar(fila(i["codigo"], (i["codigo"], i["producto"], i["cantidad"],
                                                     moneda(i["precio_unitario"]), moneda(i["total"])),
                                     orden=(i["codigo"], i["producto"], i["cantidad"], i["precio_unitario"], i["total"]))
                                 for i in items)

    def _anular_venta(self):
        v = self.ventas_visibles.get(self.ventas_tabla.seleccionado())
        if not v:
            raise ValueError("Selecciona el ticket que quieres anular.")
        if messagebox.askyesno("Anular venta", f"¿Anular el ticket #{v['id']} y devolver sus unidades al stock?",
                               parent=self):
            db.anular_venta(v["id"])
            self.refrescar_historial()
            self._pie()
            self.toast(f"Ticket #{v['id']} anulado. Stock devuelto.")

    def _exportar_cierre(self):
        ventas = self._consultar_historial()
        if not ventas:
            raise ValueError("No hay ventas en el período seleccionado.")
        ruta = self._elegir_destino("Cierre_de_Caja", ".xlsx")
        if ruta:
            listas.exportar_cierre(ruta, ventas)
            self.toast("Cierre de caja exportado.")

    def _preferencias(self, vista):
        comercio = tarjeta(vista)
        comercio.grid(row=0, sticky="ew", pady=(0, 10))
        encabezado(comercio, "Comercio y precios")
        campos = grupo(comercio)
        campos.pack(fill="x", padx=14, pady=(5, 11))
        campos.grid_columnconfigure((0, 1), weight=1, uniform="config")
        self.cfg_vars = {}
        for indice, (clave, etiqueta) in enumerate((
            ("comercio", "Nombre del comercio"), ("logo", "Ruta del logo (opcional)"),
            ("iva", "IVA por defecto (%)"), ("margen", "Margen por defecto (%)"),
        )):
            celda = grupo(campos)
            celda.grid(row=indice // 2, column=indice % 2, sticky="ew", padx=(0, 10), pady=4)
            texto(celda, etiqueta).pack(fill="x")
            self.cfg_vars[clave] = tk.StringVar(value=self.configuracion[clave])
            linea = grupo(celda)
            linea.pack(fill="x")
            campo(linea, self.cfg_vars[clave]).pack(side="left", fill="x", expand=True)
            if clave == "logo":
                self.accion(linea, "Elegir", self._elegir_logo, width=65).pack(side="right", padx=(5, 0))
        tema = grupo(comercio)
        tema.pack(fill="x", padx=14, pady=(0, 12))
        self.tema_oscuro = tk.BooleanVar(value=self.configuracion["tema"] == "dark")
        ctk.CTkSwitch(tema, text="Modo oscuro", variable=self.tema_oscuro, command=lambda: self.seguro(self._cambiar_tema),
                      progress_color=PRIMARY).pack(side="left")
        self.accion(tema, "Guardar configuración", self._guardar_config, kind="primary").pack(side="right")
        backups = tarjeta(vista)
        backups.grid(row=1, sticky="ew")
        encabezado(backups, "Copias de seguridad", "Se guarda una copia automática al cerrar la aplicación.")
        texto(backups, str(BACKUP_DIR), size=11, tone=MUTED,
              wraplength=680, justify="left").pack(fill="x", padx=14, pady=(3, 5))
        acciones = grupo(backups)
        acciones.pack(fill="x", padx=14, pady=(2, 13))
        self.accion(acciones, "Crear copia ahora", self._copia_manual, kind="primary").pack(side="left", padx=(0, 7))
        self.accion(acciones, "Restaurar backup", self._restaurar).pack(side="left", padx=(0, 7))
        self.accion(acciones, "Abrir carpeta", self._abrir_backups).pack(side="left")

    def _elegir_logo(self):
        ruta = filedialog.askopenfilename(parent=self, filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp")])
        if ruta:
            self.cfg_vars["logo"].set(ruta)

    def _cambiar_tema(self):
        tema = "dark" if self.tema_oscuro.get() else "light"
        db.guardar_configuracion({"tema": tema})
        self.configuracion["tema"] = tema
        ctk.set_appearance_mode(tema)
        Tabla.estilo(self)
        for tab in self.tablas:
            tab.actualizar_tema()
        self.refrescar_inicio()

    def _guardar_config(self):
        valores = {k: v.get().strip() for k, v in self.cfg_vars.items()}
        if not valores["comercio"]:
            raise ValueError("Escribe el nombre del comercio.")
        if valores["logo"]:
            with Image.open(valores["logo"]) as imagen:
                imagen.verify()
        for clave in ("iva", "margen"):
            valores[clave] = str(db.decimal_positivo(valores[clave]))
        db.guardar_configuracion(valores)
        self.configuracion.update(valores)
        self._poner_logo()
        self._etiqueta_iva()
        self.margen.set(valores["margen"])
        self._invalidar_analisis()
        self.toast("Configuración guardada.")

    def _copia_manual(self):
        copia = db.crear_backup()
        self.toast(f"Copia guardada · {copia.name}")

    @staticmethod
    def _abrir_backups():
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(BACKUP_DIR)

    def _restaurar(self):
        ruta = filedialog.askopenfilename(parent=self, initialdir=BACKUP_DIR if BACKUP_DIR.exists() else None,
                                          filetypes=[("Bases SQLite", "*.db")])
        if ruta and messagebox.askyesno("Restaurar backup", "¿Restaurar los datos de esta copia? "
                                       "Primero se guardará un respaldo de la base actual.", parent=self):
            db.restaurar_backup(ruta)
            self.configuracion = db.configuracion()
            for k, var in self.cfg_vars.items():
                var.set(self.configuracion[k])
            self.tema_oscuro.set(self.configuracion["tema"] == "dark")
            self._cambiar_tema()
            self._poner_logo()
            self._etiqueta_iva()
            self.margen.set(self.configuracion["margen"])
            self.cb_perfil.configure(values=list(db.perfiles()))
            self._invalidar_analisis()
            self.resultados = []
            self.incluidas.clear()
            self._dibujar_precios()
            self.estado_precios.configure(text="Copia restaurada. Analiza una lista para continuar.")
            self.carrito.clear()
            self.ultimo_comprobante = None
            self.comprobante_boton.configure(state="disabled")
            self._pie()
            self.toast("Base restaurada. La copia anterior quedó guardada.")

    def cerrar(self):
        try:
            db.crear_backup("cierre")
        except (OSError, sqlite3.Error) as exc:
            if not messagebox.askyesno("Copia de seguridad", f"No se pudo guardar el respaldo.\n{exc}\n\n"
                                       "¿Quieres cerrar de todos modos?", parent=self):
                return
        self.destroy()


if __name__ == "__main__":
    GestorApp().mainloop()
