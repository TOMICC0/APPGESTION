"""Importación de listas de proveedor y exportación de planillas."""
from __future__ import annotations

import math
import re
import unicodedata
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

if __package__:
    from .database import _imagen_precio, dinero, decimal_positivo
else:
    from database import _imagen_precio, dinero, decimal_positivo

CAMPOS = {
    "codigo": ("Código", "codigo", "cod", "sku", "codigoproducto", "codigobarras", "ean"),
    "producto": ("Producto", "producto", "descripcion", "articulo", "nombre", "product"),
    "costo": ("Costo", "costonuevo", "costo", "precio", "cost", "precioneto", "costoneto"),
    "categoria": ("Categoría", "categoria", "familia", "rubro"),
    "marca": ("Marca", "marca", "fabricante"),
    "unidad": ("Unidad", "unidad", "presentacion", "um"),
}


def normalizar_codigo(valor):
    return " ".join(_texto(valor).upper().split())


def _texto(valor):
    return "" if valor is None or pd.isna(valor) else str(valor).strip()


def _clave(valor):
    texto = unicodedata.normalize("NFKD", str(valor).casefold())
    return re.sub(r"[^a-z0-9]", "", texto)


def leer_tabla(ruta):
    try:
        return _leer_tabla(ruta)
    except (ValueError, OSError):
        raise
    except Exception as exc:
        raise ValueError(f"No se pudo leer la lista: {exc}") from exc


def _leer_tabla(ruta):
    ruta = Path(ruta)
    ext = ruta.suffix.lower()
    if ext == ".xlsx":
        return pd.read_excel(ruta, dtype=str, keep_default_na=False)
    if ext == ".csv":
        for encoding in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                return pd.read_csv(ruta, dtype=str, sep=None, engine="python",
                                   encoding=encoding, keep_default_na=False)
            except UnicodeDecodeError:
                continue
        raise ValueError("No se pudo leer la codificación del CSV.")
    if ext == ".pdf":
        import pdfplumber
        with pdfplumber.open(ruta) as pdf:
            tablas = [t for pagina in pdf.pages for t in pagina.extract_tables() if t and t[0]]
        if not tablas:
            raise ValueError("No se detectaron tablas en el PDF.")
        encabezado = tuple(_texto(c) for c in tablas[0][0])
        filas = []
        for tabla in tablas:
            for fila in tabla:
                celdas = tuple(_texto(c) for c in fila)
                if len(celdas) == len(encabezado) and celdas != encabezado and any(celdas):
                    filas.append(celdas)
        columnas = set()
        nombres = []
        for indice, valor in enumerate(encabezado, 1):
            nombre = valor or f"Columna {indice}"
            while nombre in columnas:
                nombre += " (otra)"
            columnas.add(nombre)
            nombres.append(nombre)
        return pd.DataFrame(filas, columns=nombres)
    raise ValueError("Formato no admitido. Selecciona .xlsx, .csv o .pdf.")


def detectar_mapeo(columnas):
    nombres = {_clave(c): str(c) for c in columnas}
    return {campo: next((nombres[a] for a in alias[1:] if a in nombres), "") for campo, alias in CAMPOS.items()}


def _numero(valor):
    s = re.sub(r"\s+|ARS|\$", "", _texto(valor), flags=re.IGNORECASE)
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        n = float(s)
        return n if math.isfinite(n) and n >= 0 else None
    except ValueError:
        return None


def normalizar_lista(tabla, mapeo):
    elegidas = [mapeo[c] for c in CAMPOS if mapeo.get(c)]
    if any(c not in tabla for c in elegidas) or any(not mapeo.get(c) for c in ("codigo", "costo")):
        raise ValueError("Selecciona las columnas de código y costo.")
    if len(elegidas) != len(set(elegidas)):
        raise ValueError("Asigna una columna distinta a cada campo.")
    filas = {}
    descartadas = duplicadas = 0
    for original in tabla.to_dict("records"):
        codigo = normalizar_codigo(original[mapeo["codigo"]])
        costo = _numero(original[mapeo["costo"]])
        if not codigo or costo is None:
            descartadas += 1
            continue
        duplicadas += codigo in filas
        filas[codigo] = {"codigo": codigo, "costo": costo, **{
            c: _texto(original.get(mapeo.get(c))) for c in CAMPOS if c not in ("codigo", "costo")
        }}
    if not filas:
        raise ValueError("No hay filas válidas con código y costo.")
    return list(filas.values()), descartadas, duplicadas


def leer_lista(ruta):
    tabla = leer_tabla(ruta)
    filas, _, _ = normalizar_lista(tabla, detectar_mapeo(tabla.columns))
    return pd.DataFrame(filas)


def analizar_precios(tabla, mapeo, productos, iva, margen):
    filas, descartadas, duplicadas = normalizar_lista(tabla, mapeo)
    actuales = {normalizar_codigo(p["codigo"]): p for p in productos}
    factor_iva = 1 + decimal_positivo(iva) / 100
    factor_margen = 1 + decimal_positivo(margen) / 100
    resultado = []
    for fila in filas:
        codigo = fila["codigo"]
        viejo = actuales.get(codigo)
        anterior = dinero(viejo["costo_actual"]) if viejo else None
        costo = dinero(dinero(fila["costo"]) * factor_iva)
        precio = dinero(costo * factor_margen)
        diferencia = round(float((costo - anterior) / anterior * 100), 2) if anterior else None
        if anterior is None:
            estado = "Producto Nuevo"
        elif costo > anterior:
            estado = "Subió"
        elif costo < anterior:
            estado = "Bajó"
        else:
            estado = "Sin cambios"
        resultado.append({
            "Codigo": codigo, "Producto": fila["producto"] or (viejo["producto"] if viejo else codigo),
            "Costo anterior": float(anterior) if anterior is not None else None,
            "Costo nuevo": float(costo), "Precio de venta": float(precio), "Diferencia_%": diferencia, "Estado": estado,
            "Categoría": fila["categoria"] or (viejo.get("categoria", "") if viejo else ""),
            "Marca": fila["marca"] or (viejo.get("marca", "") if viejo else ""),
            "Unidad": fila["unidad"] or (viejo.get("unidad", "") if viejo else ""),
            "_anterior": _imagen_precio(viejo),
        })
    return resultado, descartadas, duplicadas


def resumir_precios(filas):
    diferencias = [f["Diferencia_%"] for f in filas if f["Diferencia_%"] is not None]
    nuevos = sum(f["Estado"] == "Producto Nuevo" for f in filas)
    return {"actualizados": len(filas) - nuevos, "nuevos": nuevos,
            "aumento_promedio": sum(diferencias) / len(diferencias) if diferencias else 0.0}


def procesar_lista(ruta, productos_actuales, sin_iva, margen):
    tabla = leer_tabla(ruta)
    filas, _, _ = analizar_precios(tabla, detectar_mapeo(tabla.columns), productos_actuales, 21 if sin_iva else 0, margen)
    return pd.DataFrame(filas).drop(columns="_anterior"), resumir_precios(filas)


MONEDA = '"$" #,##0.00'
COLUMNAS_MONEDA = {"Costo anterior", "Costo nuevo", "Precio de venta", "Subtotal", "Descuento", "Total",
                   "Facturado", "Recibido", "Vuelto", "Precio unitario"}


def exportar_planilla(destino, hojas):
    destino = Path(destino)
    with pd.ExcelWriter(destino, engine="openpyxl") as writer:
        for nombre, tabla in hojas.items():
            tabla.to_excel(writer, index=False, sheet_name=nombre)
            ws = writer.sheets[nombre]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for celda in ws[1]:
                celda.font = Font(bold=True, color="FFFFFF")
                celda.fill = PatternFill("solid", fgColor="3730A3")
                celda.alignment = Alignment(horizontal="center")
            for indice, columna in enumerate(tabla.columns, 1):
                letra = get_column_letter(indice)
                ancho = max([len(str(columna)), *(len(str(c.value or "")) for c in ws[letra][1:])])
                ws.column_dimensions[letra].width = min(55, max(12, ancho + 3))
                for celda in ws[letra][1:]:
                    if celda.data_type == "f":
                        celda.data_type = "s"
                    if columna in COLUMNAS_MONEDA:
                        celda.number_format = MONEDA
                    elif columna == "Diferencia_%":
                        celda.number_format = '0.00"%"'
    return destino


def exportar_reporte(df, destino):
    tabla = pd.DataFrame(df).drop(columns="_anterior", errors="ignore")
    return exportar_planilla(destino, {"Precios": tabla})


def exportar_reposicion(destino, productos):
    filas = [{
        "Código": p["codigo"], "Producto": p["producto"], "Proveedor": p["proveedor"],
        "Categoría": p["categoria"], "Unidad": p["unidad"], "Stock": p["stock_actual"],
        "Mínimo": p["stock_minimo"], "Pedido sugerido": p["stock_minimo"] - p["stock_actual"] + 1,
    } for p in productos if p["activo"] and p["stock_actual"] <= p["stock_minimo"]]
    return exportar_planilla(destino, {"Reposición": pd.DataFrame(filas)})


def exportar_cierre(destino, ventas):
    filas = [{"Ticket": v["id"], "Fecha": v["fecha_hora"], "Operador": v.get("operador_nombre") or "General", "Medio de pago": v["medio_pago"],
              "Unidades": v["cantidad"], "Descuento": v["descuento"], "Total": v["total"],
              "Recibido": v["recibido"], "Vuelto": v["vuelto"],
              "Estado": "Anulada" if v["anulada"] else "Confirmada"} for v in ventas]
    resumen = {}
    for v in ventas:
        if not v["anulada"]:
            cantidad, total = resumen.get(v["medio_pago"], (0, 0))
            resumen[v["medio_pago"]] = cantidad + 1, total + v["total"]
    grupos = [(p, n, round(t, 2)) for p, (n, t) in sorted(resumen.items())]
    grupos.append(("Total", sum(g[1] for g in grupos), round(sum(g[2] for g in grupos), 2)))
    return exportar_planilla(destino, {
        "Resumen": pd.DataFrame(grupos, columns=["Medio de pago", "Ventas", "Facturado"]),
        "Tickets": pd.DataFrame(filas),
    })
