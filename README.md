# Gestor Pro | Precios y Stock · v8

Abrí `Gestor-Pro-v8.exe` en Windows. Usá **Ctrl+K** para ejecutar acciones y **Ctrl+F** para buscar en la sección actual. **Esc** cierra los paneles. Para trabajar con varias personas, entrá en **Configuración → Perfiles y Usuarios**. Al crear el primer dueño, el perfil General pasa a operar como vendedor. Podés ocultar los costos a los vendedores y asignar PIN a los perfiles personales.

## Cargar mercadería

- **Actualizar Precios** lee Excel, CSV y PDF con tablas de texto. Detecta encabezados dentro de las primeras 15 filas. Podés corregir las columnas y guardar un perfil por proveedor. Seleccioná «Sumar IVA» si los costos vienen sin impuesto. El precio de venta sugerido suma el porcentaje configurado al costo. El margen real se expresa sobre el precio de venta.
- **Precios** conserva existencias y mínimos de forma predeterminada. **Inventario → Importar lista / inventario** propone reemplazar si tenés hasta 5 productos activos y sumar si tenés más. Revisá la opción antes de aplicar. Una celda de stock vacía deja la cantidad actual. Al reemplazar, un cero explícito deja el producto sin stock. Una fila nueva sin stock importado arranca en cero.
- Si cambia el código, revisá las coincidencias de nombre sugeridas. Elegí **Vincular** para mantener el código interno, **Crear nuevo** para usar el del archivo o quitá esa fila de la selección. Si un código aparece varias veces se utiliza su última fila válida.
- Cada lote genera un respaldo y un Excel en `Reportes`. **Deshacer** revierte precios, mínimos y el cambio de existencias del lote. Conserva los movimientos posteriores y archiva las altas con movimientos. Si el resultado daría stock negativo se cancela la reversión completa.
- **Inventario** permite cambiar precio de venta, stock y mínimo con doble clic. **Enter** guarda y **Esc** cancela. Marcá productos para cambiar precios, categorías, proveedores o favoritos, imprimir etiquetas A4 o archivar. La selección de la cabecera incluye todas las páginas del filtro con productos activos. Las columnas y las vistas guardadas se conservan por operador.

## Vender y controlar la caja

- **Caja Rápida** admite hasta cinco tickets por sesión. **F2** enfoca el lector, **F4** abre el medio de pago, **F8** deja el ticket en espera y **F9** o **Ctrl+Enter** confirma. Usá `5*FER-001` y Enter para agregar cinco unidades. Fuera de los campos, **+** y **−** modifican el último artículo. Los tickets en espera no reservan stock y se descartan al cambiar de operador o cerrar. Para conservarlos usá presupuestos.
- **Configuración → Caja Rápida** permite editar descuentos rápidos, sonido y ajustes por medio. En **Pago mixto** ingresá el primer importe efectivamente recibido. Se calcula cuánto cubre del subtotal descontado y se aplica el ajuste del segundo medio al saldo.
- **Clientes** guarda datos, compras y deuda. En caja elegí un cliente para habilitar el fiado. Registrá sus entregas desde la ficha y copiá el resumen para WhatsApp. Las entregas ingresan en caja sin facturar otra vez. No se admiten saldos negativos, incluso al anular una venta ya pagada parcialmente.
- **Historial** permite consultar, anular, deshacer y rehacer ventas, filtrar por operador y exportar a Excel. Un **presupuesto** conserva importes y descuento sin reservar unidades ni aplicar ajustes de pago. Imprimilo o guardalo como PDF desde Historial. Convertirlo carga el carrito con precios actuales y se vincula al ticket al confirmar el cobro.
- **Arqueo** permite abrir un turno de caja compartido por los operadores de esta PC. Registra ingresos y egresos con motivo. El efectivo esperado incluye el fondo inicial, cobros y entregas en efectivo y movimientos manuales. Los demás medios se informan aparte. Se puede vender sin turno abierto. Esas operaciones quedan fuera del arqueo. Imprimí el parcial X o cierre Z o exportá en Excel como dueño.
- **Inicio** muestra ventas, ganancia estimada de tickets con costos registrados, reposición y ranking mensual. El capital y la ganancia potencial se calculan sobre los productos activos y sus valores actuales.

## Personalizar el comercio

1. Abrí **Configuración → Apariencia y Marca**. Arrastrá un PNG, JPG, SVG o WebP de hasta 8 MB o usá el selector. La aplicación guarda una versión PNG del logo dentro de la base local. Al quitarlo se ve la inicial del comercio.
2. Escribí el nombre comercial y el subtítulo. Podés añadir dirección, teléfono y CUIT para los comprobantes. Elegí tema claro, oscuro o del sistema, densidad cómoda o compacta y un acento de la paleta o personalizado. El botón del encabezado alterna entre claro y oscuro. Para volver al modo automático elegí **Sistema**.
3. En **Diseño de Ticket** elegí el formato y activá los campos que querés mostrar. La vista previa tiene datos de ejemplo. Los cambios de ambas pestañas se guardan automáticamente. Esperá el indicador **Guardado localmente** antes de cerrar.
4. Desde **Caja Rápida** podés ver, copiar, guardar o imprimir la última venta y revisar el borrador de la siguiente. **Historial** ofrece las mismas opciones para ventas anteriores, con el diseño vigente y una marca permanente en las anuladas. Para imprimir, seleccioná el mismo ancho de papel (58 u 80 mm) en el controlador de la impresora. WhatsApp y TXT solo admiten texto.

**Restablecer diseño por defecto** recupera el tema oscuro, el índigo, el espaciado cómodo, el subtítulo y la inicial en lugar del logo. Conserva el nombre, los datos de contacto y las opciones del ticket. Podés deshacerlo desde el aviso que aparece en pantalla.

**Datos compartidos con [v3](README-v3.md).** Las versiones 3 a 8 usan `%LOCALAPPDATA%\Proyecto-App\inventario.db`. Evitá alternar versiones sobre los mismos datos. Para probar con datos existentes, usá una copia. Las copias se guardan en `Backups` al cerrar, al aplicar precios y antes de restaurar. Restaurar reemplaza el contenido de la base y descarta el carrito y la lista en curso. Para trabajar con otra base, definí `GESTOR_PRO_DATA_DIR` antes de iniciar la app.

**Gestión de datos** crea y verifica una copia antes de vaciar. El vaciado elimina productos, tickets, presupuestos, movimientos y turnos. Conserva perfiles, diseño, proveedores y fichas de clientes con saldo cero. Para volver atrás, restaurá el respaldo anterior al vaciado.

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

Cerrá la v8 antes de reemplazar el ejecutable. El resultado queda en `dist\Gestor-Pro-v8.exe` e incluye la interfaz y las dependencias de Python. Funciona sin iniciar Vite.

~~~powershell
.\.venv-v4\Scripts\python.exe -m compileall -q backend tests
.\.venv-v4\Scripts\python.exe -m unittest discover -s tests -v
node --test frontend/tests/palette.test.js
npm.cmd --prefix frontend run build
.\.venv-v4\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name Gestor-Pro-v8 --paths . --add-data "frontend/dist;frontend/dist" --add-data "frontend/Inter-LICENSE.txt;frontend" --add-data "backend/assets;backend/assets" backend/main.py
.\dist\Gestor-Pro-v8.exe
~~~

Para ejecutar la interfaz ya compilada desde Python, usá `.\.venv-v4\Scripts\python.exe backend\main.py`. El comando `python app.py` y el script `build.ps1` siguen correspondiendo a v3.

El flujo **Build Windows app** prueba y compila la v8 en cada push a `main`. Para publicar en GitHub Releases, ejecutalo manualmente en `main` con la opción **publish** después de validar el ejecutable. Usá una versión nueva en `backend/__init__.py` para cada lanzamiento.
