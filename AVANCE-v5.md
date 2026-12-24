# Gestor Pro v5 · entrega local

El ejecutable del Escritorio coincide con dist/Gestor-Pro-v5.exe. Se conserva v4. Las dos versiones usan la misma base local por defecto. No se publicó en GitHub.

## Cambios
- Caché con invalidación selectiva, tablas paginadas, catálogo virtualizado en caja y vista inmediata de importes antes de validar en Python.
- Navegación animada, comandos de teclado, notificaciones, temas y paneles de edición.
- Inicio con detalle de tickets, facturación por producto con descuentos prorrateados y reposición directa.
- Importación por selección o arrastre, opciones avanzadas en un modal y filtros de variación.
- Caja con descuentos, confirmación por F9 y ticket para copiar o imprimir. Historial con filtros rápidos y anulación.

## Verificación
- 27 pruebas de Python aprobadas. Sintaxis de Python y compilación de Vite correctas.
- PyWebView con bases aisladas de 15 y 10.015 productos. Se probaron ambos temas, navegación, venta, anulación, precios, deshacer, copia y restauración. Se comprobaron las dimensiones a 1280 × 720, 1360 × 840 y con ventana maximizada.
- Ejecutable probado con 15 productos en las seis secciones y respaldo al cierre.
- Se simuló el evento de archivo soltado. Queda probar el arrastre físico desde Windows, una impresora y un lector de barras reales. No se midieron FPS ni latencia exacta.

Ver README.md para iniciar, probar y compilar.
