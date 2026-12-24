# Gestor Pro | Precios y Stock

Aplicación de escritorio para Windows con dashboard, listas de proveedor, inventario, caja e historial de ventas.

## Descargar y usar

Descarga **Proyecto-App.exe** desde [GitHub Releases](https://github.com/TOMICC0/APPGESTION/releases) y ábrelo con doble clic. El ejecutable incluye Python y sus dependencias.

Los datos se guardan en %LOCALAPPDATA%\Proyecto-App\inventario.db. En esa misma carpeta están Reportes y Backups. Al iniciar la v3 se agregan las columnas y tablas faltantes a las bases anteriores. Los tickets anteriores conservan su importe y se muestran con el medio de pago «Sin especificar». La ganancia del dashboard se calcula para los tickets con costo registrado.

En el ejecutable, la app comprueba si hay una versión disponible y requiere tu autorización para instalarla. El instalador verifica el archivo con el SHA-256 publicado.

## Operaciones principales

- **Inicio** muestra la facturación de hoy, tickets y ganancia estimada del mes, ventas diarias y artículos críticos.
- **Actualizar Precios** acepta Excel, CSV y tablas de PDF. Elige el archivo, ajusta las columnas o carga el perfil del proveedor y pulsa **Analizar y ver vista previa**. Puedes filtrar y excluir filas. **Aplicar Cambios** crea un respaldo, actualiza la base y exporta el Excel. **Deshacer última actualización** revierte el lote sin sustituir el stock actual. Los productos creados en el lote que ya tienen movimientos o ventas se archivan para conservar su historial.
- **Inventario y Stock** permite crear, editar, archivar y reactivar productos. En **Ajustar Stock** escribe una variación con signo y selecciona el motivo. El pedido de reposición sugiere unidades para superar el stock mínimo.
- **Caja Rápida** acepta lectores que envían un código seguido de Enter. Cada lectura agrega una unidad. Revisa el descuento, el medio de pago y el vuelto antes de confirmar. Puedes guardar el último comprobante como TXT.
- **Historial de Ventas** filtra por fechas en formato AAAA-MM-DD, pago y número de ticket. Anular conserva el ticket y devuelve las unidades al stock. El cierre exporta los resultados filtrados y resume las ventas confirmadas por medio de pago.
- **Configuración** guarda el tema, los valores iniciales de IVA y margen, el nombre del comercio y el logo. Al cerrar se crea una copia de la base. Al restaurar una copia también se respalda la base activa.

Usa **Ctrl+F** para enfocar el buscador en Inventario, Caja e Historial.

## Desarrollo local

Con Python 3.12 en PowerShell:

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
~~~

Para probar con una ferretería de ejemplo, genera y abre la base de demostración separada. El generador vuelve a cargar los datos de esa demo cada vez que se ejecuta.

~~~powershell
.\.venv\Scripts\python.exe generate_samples.py
$env:GESTOR_PRO_DATA_DIR = Join-Path $env:LOCALAPPDATA 'Proyecto-App-Demo'
.\.venv\Scripts\python.exe app.py
Remove-Item Env:GESTOR_PRO_DATA_DIR
~~~

El Excel de proveedor de prueba queda en %LOCALAPPDATA%\Proyecto-App-Demo\lista_proveedor_nueva.xlsx.

## Compilación en Windows

Ejecuta .\build.ps1 en la raíz del proyecto. El resultado será dist\Proyecto-App.exe. Si las dependencias ya están instaladas, puedes ejecutar PyInstaller directamente.

~~~powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name Proyecto-App --collect-all customtkinter --add-data "assets;assets" app.py
~~~

Puedes añadir assets/logo.png y assets/icon.ico antes de compilar. En GitHub, el flujo de main genera el ejecutable y publica la versión de version.py si su etiqueta todavía no existe.
