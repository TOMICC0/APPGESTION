const boot = method => new Promise((resolve, reject) => {
  // El objeto api puede existir antes de que PyWebView publique los métodos.
  if (typeof window.pywebview?.api?.[method] === 'function') {
    resolve(window.pywebview.api)
    return
  }
  const ready = () => {
    clearTimeout(timeout)
    resolve(window.pywebview.api)
  }
  const timeout = setTimeout(() => {
    window.removeEventListener('pywebviewready', ready)
    reject(new Error('Abrí Gestor Pro desde la aplicación de escritorio para conectar el inventario.'))
  }, 4500)
  window.addEventListener('pywebviewready', ready, { once: true })
})

async function invoke(method, ...args) {
  const api = await boot(method)
  if (typeof api[method] !== 'function') {
    throw new Error('La ventana necesita actualizarse. Volvé a abrir Gestor Pro.')
  }
  return api[method](...args)
}

export const estados = {
  todos: 'Todos los estados', disponible: 'En stock', bajo: 'Stock bajo',
  agotado: 'Sin stock', critico: 'Para reponer', archivado: 'Archivados',
}

export const inicial = {
  activos:true, favoritos: false, buscar: '', categoria: '', estado: 'todos',
  orden: 'producto', descendente: false, pagina: 1, limite: 25,
}

const formato = new Intl.NumberFormat('es-AR', {
  style: 'currency', currency: 'ARS', minimumFractionDigits: 2,
})
export const moneda = value => formato.format(value)

export function mensaje(error) {
  const detalle = error?.message || 'Ocurrió un problema. Intentá nuevamente.'
  if (detalle.includes('UNIQUE constraint failed: operadores.nombre')) return 'Ya existe un perfil con ese nombre.'
  if (detalle.includes('UNIQUE constraint')) return 'Ese código ya está en uso.'
  if (detalle.includes('database is locked')) return 'El inventario está ocupado. Volvé a intentarlo.'
  return detalle
}

const cache = new Map()
const reads = new Set(['listar_clientes','presupuestos','estado_caja','ficha_cliente','inicio','resumen','listar_productos','catalogo_caja','historial_ventas','perfiles_precios','detalle_venta'])
const stock = ['inicio','resumen','listar_productos','catalogo_caja']
const business = ['listar_clientes','estado_caja','presupuestos','ficha_cliente']
const mutations = {
  guardar_cliente: business, registrar_entrega: business, guardar_presupuesto: business, operar_caja: business,
  favorito_caja: stock, editar_celda: stock, lote_productos: stock,
  crear_producto: stock, editar_producto: stock, ajustar_stock: stock, archivar_producto: stock,
  deshacer_accion: [...stock,...business, 'historial_ventas', 'detalle_venta'],
  confirmar_venta: [...stock,...business,'historial_ventas'], anular_venta: [...stock,...business,'historial_ventas'],
  aplicar_precios: stock, deshacer_precios: stock, guardar_perfil_precios: ['perfiles_precios'],
}
export function invalidate(names) {
  for (const [key, entry] of cache) if (!names || names.includes(entry.method)) cache.delete(key)
}
export function call(method,...args) {
  if (!reads.has(method)) return invoke(method,...args).then(result => {
    if (['restaurar_copia', 'restaurar_respaldo', 'vaciar_inventario', 'cambiar_operador', 'guardar_operador', 'ocultar_costos_vendedor'].includes(method)) invalidate()
    else if (mutations[method]) invalidate(mutations[method])
    return result
  })
  const key = JSON.stringify([method,...args])
  const hit = cache.get(key)
  if (hit && Date.now() - hit.at < 30000) return hit.promise
  const promise = invoke(method,...args).catch(err => {
    if (cache.get(key)?.promise === promise) cache.delete(key)
    throw err
  })
  cache.set(key,{method,promise,at:Date.now()})
  if (cache.size > 40) cache.delete(cache.keys().next().value)
  return promise
}
