"""Crea inventario de demostración y una lista nueva de proveedor."""
from datetime import datetime, timedelta
import os
from pathlib import Path

import pandas as pd

BASE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Proyecto-App-Demo"

PRODUCTOS = [
    ("FER-001", "Martillo carpintero 500 g", 5200, 12900, 18, 5),
    ("FER-002", "Destornillador Phillips mediano", 1800, 4450, 32, 8),
    ("FER-003", "Destornillador plano mediano", 1750, 4300, 4, 6),
    ("FER-004", "Pinza universal 8 pulgadas", 6800, 16800, 12, 4),
    ("FER-005", "Llave ajustable 10 pulgadas", 7900, 19500, 7, 4),
    ("FER-006", "Cinta métrica 5 m", 3100, 7650, 21, 6),
    ("FER-007", "Nivel de aluminio 40 cm", 4500, 11100, 3, 5),
    ("FER-008", "Taladro percutor 650 W", 48500, 119900, 8, 2),
    ("FER-009", "Broca acero rápido 6 mm", 950, 2350, 44, 12),
    ("FER-010", "Disco de corte 115 mm", 1100, 2720, 2, 10),
    ("FER-011", "Candado de bronce 40 mm", 4200, 10400, 16, 5),
    ("FER-012", "Tornillo hexagonal 1/4 x 2", 85, 210, 260, 50),
    ("FER-013", "Guantes moteados de trabajo", 1300, 3200, 9, 10),
    ("FER-014", "Llave combinada 13 mm", 2400, 5900, 0, 3),
    ("FER-015", "Silicona selladora transparente", 2900, 7150, 14, 4),
]


def main():
    os.environ["GESTOR_PRO_DATA_DIR"] = str(BASE)
    if __package__:
        from . import database as db
    else:
        import database as db

    db.inicializar_db()
    db.importar_maestro([
        {"codigo": c, "producto": p, "costo_actual": costo, "precio_venta": precio,
         "stock_actual": stock, "stock_minimo": minimo}
        for c, p, costo, precio, stock, minimo in PRODUCTOS
    ], reemplazar=True)
    for indice, p in enumerate(db.buscar_productos()):
        db.guardar_producto({**p, "categoria": "Herramientas" if indice % 3 else "Accesorios",
                             "marca": "Ferro", "unidad": "unidad", "proveedor": "Ferretería Demo"}, nuevo=False)
    for dias in range(6, -1, -1):
        pago = db.PAGOS[dias % len(db.PAGOS)]
        ticket = db.registrar_ticket({"FER-001": 1, "FER-012": dias + 1}, pago, descuento=dias)
        momento = (datetime.now() - timedelta(days=dias)).isoformat(timespec="seconds")
        with db.conectar() as conn:
            conn.execute("UPDATE ventas SET fecha_hora=? WHERE id=?", (momento, ticket["id"]))
            conn.execute("UPDATE movimientos_stock SET fecha_hora=? WHERE venta_id=?", (momento, ticket["id"]))
    nuevos = [
        ("FER-001", "Martillo carpintero 500 g", 5600),   # aumento
        ("FER-002", "Destornillador Phillips mediano", 1800),  # igual
        ("FER-003", "Destornillador plano mediano", 1600),  # baja
        ("FER-004", "Pinza universal 8 pulgadas", 7100),
        ("FER-005", "Llave ajustable 10 pulgadas", 7900),
        ("FER-006", "Cinta métrica 5 m", 3400),
        ("FER-007", "Nivel de aluminio 40 cm", 4500),
        ("FER-008", "Taladro percutor 650 W", 52000),
        ("FER-009", "Broca acero rápido 6 mm", 950),
        ("FER-010", "Disco de corte 115 mm", 1250),
        ("FER-016", "Sierra de arco 12 pulgadas", 6300),
        ("FER-017", "Juego de llaves Allen 9 piezas", 4800),
    ]
    lista = pd.DataFrame(nuevos, columns=["Codigo", "Producto", "Costo_Nuevo"])
    lista["Marca"] = "Ferro"
    lista["Unidad"] = "unidad"
    lista.to_excel(BASE / "lista_proveedor_nueva.xlsx", index=False)
    db.guardar_perfil("Ferretería Demo", {"codigo": "Codigo", "producto": "Producto", "costo": "Costo_Nuevo",
                                        "marca": "Marca", "unidad": "Unidad"})
    db.guardar_configuracion({"comercio": "Ferretería Demo"})
    print(f"Base lista: {BASE / 'inventario.db'} (15 productos)")
    print(f"Lista de proveedor: {BASE / 'lista_proveedor_nueva.xlsx'} (12 artículos)")


if __name__ == "__main__":
    main()

