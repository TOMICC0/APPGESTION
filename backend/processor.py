"""Importación de listas de proveedor y exportación de planillas."""
from __future__ import annotations

import json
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
    "codigo": ("Código", "codigo", "cod", "sku", "codigoproducto", "art", "ref", "referencia", "id", "articulo"),
    "codigo_barras": ("Código de barras", "ean", "barcode", "codigobarras", "codigodebarras", "codbarra", "upc", "gtin"),
    "producto": ("Producto", "producto", "descripcion", "detalle", "nombre", "product", "item", "articulo"),
    "costo": ("Costo", "costonuevo", "costo", "precio", "cost", "precioneto", "costoneto", "preciounitario",
              "neto", "pcosto", "lista", "importe"),
    "stock": ("Stock", "stock", "stockactual", "cantidad", "cant", "existencia", "existencias", "disponible",
              "unidades", "qty", "saldo", "disp"),
    "minimo": ("Stock mínimo", "stockminimo", "minimo", "min", "puntopedido", "reposicion"),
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


def detectar_mapeo(columnas):
    nombres = {_clave(c): str(c) for c in columnas}
    campos = {campo: next((nombres[a] for a in alias[1:] if a in nombres), "") for campo, alias in CAMPOS.items()}
    if campos["producto"] == campos["codigo"]:
        campos["producto"] = ""
    if not campos["codigo"] and campos["codigo_barras"]:
        campos["codigo"], campos["codigo_barras"] = campos["codigo_barras"], ""
    return campos


def _cabecera(filas):
    def puntaje(fila):
        campos = detectar_mapeo(fila)
        return 10 * bool(campos["costo"] and campos["codigo"]) + sum(map(bool, campos.values()))
    return max(((puntaje(f), -i) for i, f in enumerate(filas[:15]) if any(f)), default=(0, 0))


def _leer_tabla(ruta):
    ruta = Path(ruta)
    ext = ruta.suffix.lower()
    if ext == ".xlsx":
        filas = pd.read_excel(ruta, header=None, dtype=str, keep_default_na=False).values.tolist()
    elif ext == ".csv":
        import csv
        import io
        for encoding in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                texto = ruta.read_text(encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        def leer(sep):
            return csv.reader(io.StringIO(texto), delimiter=sep, skipinitialspace=True)
        from itertools import islice
        def calidad(sep):
            muestra = list(islice(leer(sep), 15))
            return _cabecera(muestra)[0], sum(len(f) > 1 for f in muestra)
        filas = list(leer(max(";,\t|", key=calidad)))
    elif ext == ".pdf":
        import pdfplumber
        with pdfplumber.open(ruta) as pdf:
            filas = [f for pagina in pdf.pages for tabla in pagina.extract_tables() for f in tabla if f]
        if not filas:
            raise ValueError("No se detectaron tablas en el PDF.")
    else:
        raise ValueError("Formato no admitido. Selecciona .xlsx, .csv o .pdf.")
    filas = [[_texto(c) for c in f] for f in filas]
    _, posicion = _cabecera(filas)
    if not filas or not any(filas[-posicion]):
        raise ValueError("No se encontró el encabezado de la lista.")
    encabezado = filas[-posicion]
    nombres = []
    for indice, valor in enumerate(encabezado, 1):
        nombre = valor or f"Columna {indice}"
        while nombre in nombres:
            nombre += " (otra)"
        nombres.append(nombre)
    datos = []
    for fila in filas[1-posicion:]:
        if not any(fila) or fila == encabezado:
            continue
        if _clave(next(c for c in fila if c)) in ("total", "totales", "subtotal", "totalgeneral", "totalfinal"):
            continue
        if any(fila[len(nombres):]):
            raise ValueError("Hay más valores que columnas. Revisá los separadores de la lista.")
        datos.append(fila + [""] * (len(nombres) - len(fila)))
    return pd.DataFrame(datos, columns=nombres)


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
        cantidades = {}
        for campo in ("stock", "minimo"):
            texto = _texto(original.get(mapeo.get(campo)))
            if texto:
                n = _numero(texto)
                if n is None or not n.is_integer() or n > 2**53 - 1:
                    raise ValueError(f"{codigo}: revisá {CAMPOS[campo][0]}. Se requiere un entero no negativo.")
                cantidades[campo] = int(n)
            else:
                cantidades[campo] = None
        duplicadas += codigo in filas
        filas[codigo] = {"codigo": codigo, "costo": costo, **{
            c: _texto(original.get(mapeo.get(c))) for c in CAMPOS if c not in ("codigo", "costo")
        }, **cantidades}
        if _clave(mapeo["codigo"]) in CAMPOS["codigo_barras"][1:] and not filas[codigo]["codigo_barras"]:
            filas[codigo]["codigo_barras"] = codigo
    if not filas:
        raise ValueError("No hay filas válidas con código y costo.")
    return list(filas.values()), descartadas, duplicadas


def leer_lista(ruta):
    tabla = leer_tabla(ruta)
    filas, _, _ = normalizar_lista(tabla, detectar_mapeo(tabla.columns))
    return pd.DataFrame(filas)


def analizar_precios(tabla, mapeo, productos, iva, margen, modo="mantener", enlaces=None):
    from difflib import get_close_matches
    if modo not in ("mantener", "sumar", "reemplazar"):
        raise ValueError("Modo de stock inválido.")
    enlaces = enlaces or {}
    filas, descartadas, duplicadas = normalizar_lista(tabla, mapeo)
    actuales = {normalizar_codigo(p["codigo"]): p for p in productos}
    factor_iva = 1 + decimal_positivo(iva) / 100
    factor_margen = 1 + decimal_positivo(margen) / 100
    resultado = []
    por_nombre = {}
    for p in productos:
        if p.get("activo", 1):
            por_nombre.setdefault(_clave(p["producto"]), []).append(p["codigo"])
    por_largo = {}
    for nombre in por_nombre:
        por_largo.setdefault(len(nombre), []).append(nombre)
    for fila in filas:
        origen = codigo = fila["codigo"]
        candidato = None
        if codigo not in actuales and fila["producto"]:
            clave = _clave(fila["producto"])
            if clave in por_nombre:
                parecido = [clave]
            else:
                # Descartar longitudes incompatibles antes de calcular la similitud.
                candidatos = (n for largo, grupo in por_largo.items()
                              if 2 * min(largo, len(clave)) >= .85 * (largo + len(clave)) for n in grupo)
                parecido = get_close_matches(clave, candidatos, n=1, cutoff=.85) if clave else []
            if parecido and len(por_nombre[parecido[0]]) == 1:
                candidato = por_nombre[parecido[0]][0]
                if enlaces.get(origen):
                    if enlaces[origen] != candidato:
                        raise ValueError("La sugerencia cambió. Volvé a analizar la lista.")
                    codigo = candidato
        viejo = actuales.get(codigo)
        stock = viejo.get("stock_actual", 0) if viejo else 0
        minimo = viejo.get("stock_minimo", 5) if viejo else 5
        cambia = modo != "mantener" and fila["stock"] is not None
        nuevo = (fila["stock"] + (stock if modo == "sumar" else 0)) if cambia else stock
        if nuevo > 2**53 - 1:
            raise ValueError(f"Stock fuera de rango para {codigo}.")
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
            "Origen": origen, "Sugerencia": candidato, "Relacionado": actuales[candidato]["producto"] if candidato else "",
            "Pendiente": bool(candidato and origen not in enlaces),
            "Stock actual": stock, "Stock nuevo": nuevo, "Variación stock": nuevo - stock,
            "Mínimo": fila["minimo"] if modo != "mantener" and fila["minimo"] is not None else minimo,
            "Barras": fila["codigo_barras"] or (viejo.get("codigo_barras", "") if viejo else ""),
            "_anterior": _imagen_precio(viejo), "_modo": modo, "_minimo": minimo,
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
COLUMNAS_MONEDA = {"Importe", "Efectivo inicial", "Esperado", "Contado", "Diferencia", "Ajuste por pago", "Costo anterior", "Costo nuevo", "Precio de venta", "Subtotal", "Descuento", "Total",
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
    tabla = pd.DataFrame(df)
    tabla = tabla.drop(columns=[k for k in tabla if k.startswith("_") or k in ("Sugerencia", "Relacionado", "Pendiente")])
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
              "Cliente": v.get("cliente_nombre") or "Consumidor Final", "Ajuste por pago": v.get("ajuste_pago", 0),
              "Unidades": v["cantidad"], "Descuento": v["descuento"], "Total": v["total"],
              "Recibido": v["recibido"], "Vuelto": v["vuelto"],
              "Estado": "Anulada" if v["anulada"] else "Confirmada"} for v in ventas]
    cobros = []
    resumen = {}
    for v in ventas:
        if not v["anulada"]:
            pagos = json.loads(v["pagos"]) if v.get("pagos") else {v["medio_pago"]: v["total"]}
            for medio, importe in pagos.items():
                cobros.append({"Ticket": v["id"], "Medio": medio, "Importe": importe})
            cantidad, total = resumen.get(v["medio_pago"], (0, 0))
            resumen[v["medio_pago"]] = cantidad + 1, total + v["total"]
    grupos = [(p, n, round(t, 2)) for p, (n, t) in sorted(resumen.items())]
    grupos.append(("Total", sum(g[1] for g in grupos), round(sum(g[2] for g in grupos), 2)))
    return exportar_planilla(destino, {
        "Resumen": pd.DataFrame(grupos, columns=["Medio de pago", "Ventas", "Facturado"]),
        "Tickets": pd.DataFrame(filas),
        "Desglose": pd.DataFrame(cobros, columns=["Ticket", "Medio", "Importe"]),
    })


def exportar_arqueo(destino, turno):
    resumen = {"Turno": turno["id"], "Estado": turno["estado"], "Apertura": turno["fecha_apertura"],
               "Cierre": turno["fecha_cierre"], "Efectivo inicial": turno["monto_inicial"],
               "Esperado": turno["efectivo_esperado"], "Contado": turno["efectivo_real"],
               "Diferencia": turno["diferencia"], "Notas": turno["notas"]}
    columnas = ["Fecha", "Operador", "Motivo", "Ticket", "Medio", "Importe"]
    filas = [(m["fecha_hora"], m["operador"], m["motivo"], m["venta_id"], m["medio"], m["monto"])
             for m in turno["movimientos"]]
    return exportar_planilla(destino, {
        "Arqueo": pd.DataFrame([resumen]),
        "Movimientos": pd.DataFrame(filas, columns=columnas),
        "Por medio": pd.DataFrame(turno["totales"].items(), columns=["Medio", "Importe"]),
    })
