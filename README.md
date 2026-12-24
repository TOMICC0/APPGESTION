# Gestor Pro | Precios y Stock · v6

Abrí `Gestor-Pro-v6.exe` en Windows. **Ctrl+K** abre los comandos y **Ctrl+F** enfoca la búsqueda de la sección actual. Con **F1–F6** cambiás de sección y con **Esc** cerrás los paneles. En **Ctrl+K** también podés buscar un producto para editarlo o enviarlo a caja, crear una copia manual y actualizar los datos.

- **Inicio** muestra la facturación de hoy, los tickets y la ganancia estimada del mes, las ventas de siete días, los cinco productos más vendidos y las alertas. La facturación por producto distribuye los descuentos del ticket en proporción al importe de cada artículo. La ganancia solo incluye operaciones con costo registrado.
- **Actualizar precios** importa Excel, CSV y PDF con tablas de texto. Arrastrá un archivo o elegilo desde Windows. Si necesitás corregir el mapeo, abrí «Opciones avanzadas» y guardá el perfil del proveedor. Marcá «Sumar IVA» para costos sin impuesto. Revisá los cambios y excluí las filas que no quieras aplicar. Cada lote genera una copia y un Excel en `Reportes`. Deshacer conserva las existencias y archiva los productos nuevos con movimientos.
- **Inventario** permite buscar, filtrar, crear, editar, archivar y reactivar productos. Los ajustes de stock requieren un motivo. «Para reponer» agrupa los productos en el mínimo o por debajo, incluidos los agotados. Podés exportar el pedido en Excel.
- **Caja Rápida** acepta códigos con Enter o selección manual. Ajustá las cantidades, elegí el medio de pago y aplicá un descuento en pesos o porcentaje. En efectivo, ingresá lo recibido para ver el vuelto. Confirmá con **F9**. Podés imprimir el ticket, copiarlo o guardarlo en TXT.
- **Historial** filtra por fecha, número de ticket y medio de pago. Abrí el detalle para guardar un comprobante o anular una venta y devolver el stock. El cierre en Excel abarca todas las páginas del filtro.
- **Configuración** permite ajustar la apariencia y los comprobantes. En **General y copias** podés guardar IVA y margen, respaldar la base y restaurar copias. La búsqueda de versiones nuevas en GitHub queda desactivada inicialmente.

## Personalizar el comercio

1. Abrí **Configuración → Apariencia y Marca**. Arrastrá un PNG, JPG, SVG o WebP de hasta 8 MB o usá el selector. La aplicación guarda una versión PNG del logo dentro de la base local. Al quitarlo se ve la inicial del comercio.
2. Escribí el nombre comercial y el subtítulo. Podés añadir dirección, teléfono y CUIT para los comprobantes. Elegí tema claro, oscuro o del sistema, densidad cómoda o compacta y un acento de la paleta o personalizado. El botón del encabezado alterna entre claro y oscuro. Para volver al modo automático elegí **Sistema**.
3. En **Diseño de Ticket** elegí el formato y activá los campos que querés mostrar. La vista previa tiene datos de ejemplo. Los cambios de ambas pestañas se guardan automáticamente. Esperá el indicador **Guardado localmente** antes de cerrar.
4. Desde **Caja Rápida** podés ver, copiar, guardar o imprimir la última venta y revisar el borrador de la siguiente. **Historial** ofrece las mismas opciones para ventas anteriores, con el diseño vigente y una marca permanente en las anuladas. Para imprimir, seleccioná el mismo ancho de papel (58 u 80 mm) en el controlador de la impresora. WhatsApp y TXT solo admiten texto.

**Restablecer diseño por defecto** recupera el tema oscuro, el índigo, el espaciado cómodo, el subtítulo y la inicial en lugar del logo. Conserva el nombre, los datos de contacto y las opciones del ticket. Podés deshacerlo desde el aviso que aparece en pantalla.

**Datos compartidos con [v3](README-v3.md).** Las versiones 3, 4, 5 y 6 usan `%LOCALAPPDATA%\Proyecto-App\inventario.db`. Las copias se guardan en `Backups` al cerrar, al aplicar precios y antes de restaurar. Restaurar reemplaza el contenido de la base y descarta el carrito y la lista en curso. Para trabajar con otra base, definí `GESTOR_PRO_DATA_DIR` antes de iniciar la app.

## Instalación para desarrollo

Usá Windows con Microsoft Edge WebView2 Runtime, Python 3.12 a 3.14 y Node.js 22.12 o posterior. Ejecutá estos comandos en PowerShell desde la raíz del proyecto.

~~~powershell
python -m venv .venv-v4
.\.venv-v4\Scripts\python.exe -m pip install -r backend\requirements.txt
npm.cmd --prefix frontend ci
~~~

## Desarrollo

En la primera terminal, iniciá Vite y dejalo abierto.

~~~powershell
npm.cmd --prefix frontend run dev
~~~

En la segunda, iniciá Python. La ventana se conecta a `http://localhost:5173`. El puente con SQLite solo funciona dentro de la ventana de PyWebView.

~~~powershell
.\.venv-v4\Scripts\python.exe backend\main.py --dev
~~~

Para probar con una ferretería de muestra, usá este bloque en la segunda terminal en lugar del comando anterior. El generador vuelve a cargar la base de demostración.

~~~powershell
.\.venv-v4\Scripts\python.exe backend\generate_samples.py
$env:GESTOR_PRO_DATA_DIR = Join-Path $env:LOCALAPPDATA 'Proyecto-App-Demo'
.\.venv-v4\Scripts\python.exe backend\main.py --dev
Remove-Item Env:GESTOR_PRO_DATA_DIR
~~~

## Pruebas y compilación

Cerrá la v6 antes de reemplazar el ejecutable. El resultado queda en `dist\Gestor-Pro-v6.exe` e incluye la interfaz y las dependencias de Python. Funciona sin iniciar Vite.

~~~powershell
.\.venv-v4\Scripts\python.exe -m compileall -q backend tests
.\.venv-v4\Scripts\python.exe -m unittest discover -s tests -v
node --test frontend/tests/palette.test.js
npm.cmd --prefix frontend run build
.\.venv-v4\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name Gestor-Pro-v6 --paths . --add-data "frontend/dist;frontend/dist" --add-data "frontend/Inter-LICENSE.txt;frontend" --add-data "backend/assets;backend/assets" backend/main.py
.\dist\Gestor-Pro-v6.exe
~~~

Para ejecutar la interfaz ya compilada desde Python, usá `.\.venv-v4\Scripts\python.exe backend\main.py`. El comando `python app.py` y el script `build.ps1` siguen correspondiendo a v3.
