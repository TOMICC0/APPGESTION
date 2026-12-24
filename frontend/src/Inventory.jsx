import { useState } from 'react'
import {
  ArrowDown, ArrowUp, ArrowUpDown, CircleCheck, ChevronLeft, ChevronRight, CircleX,
  Download, Hammer, Layers, ListFilter, LoaderCircle, Package, PackageOpen, PackagePlus, Plus,
  Search, TriangleAlert, Wrench, Ruler, Nut, Drill, LockKeyhole, Hand, X, RotateCcw,
} from 'lucide-react'
import { estados, inicial, moneda } from './bridge'
import { Dropdown, RowMenu } from './Controls'

const cards = [
  ['todos', 'Total productos', Package, 'total'],
  ['disponible', 'En stock', CircleCheck, 'disponible'],
  ['bajo', 'Stock bajo', TriangleAlert, 'bajo'],
  ['agotado', 'Sin stock', CircleX, 'agotado'],
]

const headers = [
  ['producto', 'Producto'], ['categoria', 'Categoría'], ['costo_actual', 'Costo'],
  ['precio_venta', 'Precio de venta'], ['stock_actual', 'Stock'], ['estado', 'Estado'],
]

const glyphs = [
  [/martillo|mazo/i, Hammer], [/taladro|atornillador/i, Drill], [/llave|pinza|destornillador/i, Wrench],
  [/métrica|nivel|regla/i, Ruler], [/tornillo|tuerca|bul[oó]n/i, Nut], [/candado/i, LockKeyhole], [/guante/i, Hand],
]

function ProductRow({ product, open, session }) {
  const Icon = glyphs.find(([pattern]) => pattern.test(product.producto))?.[1] || Package
  const active = !!product.activo
  return <tr>
    <td>
      <button disabled={!session.admin} className="product-entry disabled:opacity-100" onClick={() => open(active ? 'edit' : 'restore', product)}
        title={product.producto + ' · ' + product.codigo}>
        <span className="item-icon"><Icon size={18} /></span>
        <span className="min-w-0 text-left">
          <span className="product-name font-medium">{product.producto}</span>
          <span className="code">{product.codigo}</span>
        </span>
      </button>
    </td>
    <td className="category-column" title={product.categoria}>{product.categoria || '—'}</td>
    {session.ver_costos && <td className="numeric cost-column" title={moneda(product.costo_actual)}>{moneda(product.costo_actual)}</td>}
    <td className="numeric font-medium" title={moneda(product.precio_venta)}>{moneda(product.precio_venta)}</td>
    <td className="numeric" title={'Mínimo de stock: ' + product.stock_minimo}>
      {product.stock_actual} <span className="text-slate-400 text-xs">{product.unidad === 'unidad' || !product.unidad ? 'ud.' : product.unidad}</span>
      <span className="code">Mín. {product.stock_minimo}</span>
    </td>
    <td><span className={'status ' + product.estado}><i />{active ? estados[product.estado] : 'Archivado'}</span></td>
    {session.admin && <td><div className="flex items-center justify-end gap-1">
      {active && <button type="button" className="icon-button adjust" aria-label={'Ajustar stock de ' + product.producto}
        title="Ajustar stock" onClick={() => open('adjust', product)}><PackagePlus size={17} /></button>}
      <RowMenu product={product} open={open} />
    </div></td>}
  </tr>
}

function InventoryTable({ session, filters, data, update, loading, error, reload, open, clear }) {
  const sorted = filters.descendente ? ArrowDown : ArrowUp
  const hasFilters = filters.buscar || filters.categoria || filters.estado !== 'todos'
  function sort(column) {
    update({ orden: column, descendente: filters.orden === column && !filters.descendente })
  }
  return <div className="table-scroll" aria-busy={loading}>
    <table aria-label="Inventario de productos">
      <colgroup>
        <col /><col className="col-category" />{session.ver_costos && <col className="col-cost" />}<col className="col-price" />
        <col className="col-stock" /><col className="col-state" />{session.admin && <col className="col-actions" />}
      </colgroup>
      <thead><tr>
        {headers.map(([key, label], i) => {
          if (key === 'costo_actual' && !session.ver_costos) return null
          const active = filters.orden === key
          const Icon = active ? sorted : ArrowUpDown
          const secondary = key === 'producto' ? ['codigo', 'Código'] : key === 'stock_actual' ? ['stock_minimo', 'Mín.'] : null
          const selected = active || filters.orden === secondary?.[0]
          return <th key={key} scope="col" aria-sort={selected ? (filters.descendente ? 'descending' : 'ascending') : 'none'}>
            <div className={'inventory-sorts ' + (i >= 2 && i <= 4 ? 'justify-end' : '')}>
              <button className={active ? 'sorted' : ''} onClick={() => sort(key)}>{label}
                {(!secondary || active) && <Icon size={13} />}</button>
              {secondary && <button className={filters.orden === secondary[0] ? 'sorted' : ''}
                title={i === 4 ? 'Ordenar por stock mínimo' : 'Ordenar por código'}
                onClick={() => sort(secondary[0])}>{secondary[1]}{filters.orden === secondary[0] && <Icon size={12} />}</button>}
            </div>
          </th>
        })}
        {session.admin && <th scope="col" className="text-right">Acciones</th>}
      </tr></thead>
      <tbody>
        {!error && data.productos.map(p => <ProductRow session={session} product={p} key={p.codigo} open={open} />)}
      </tbody>
    </table>
    {(error || !data.productos.length) && <div className="empty">
      {loading ? <><LoaderCircle className="animate-spin" />Cargando inventario…</> : error ?
        <><TriangleAlert /><p>{error}</p><button className="btn" onClick={reload}>Reintentar</button></> :
        <><span className="empty-icon"><PackageOpen size={26} /></span>
          <h3>{hasFilters ? 'Sin resultados' : session.admin ? 'Agregá tu primer producto' : 'El inventario está vacío'}</h3>
          {(hasFilters || session.admin) && <button className="btn" onClick={hasFilters ? clear : () => open('new')}>
            {hasFilters ? 'Limpiar filtros' : 'Nuevo producto'}</button>}</>}
    </div>}
  </div>
}

export default function Inventory({ session, filters, data, update, loading, error, reload, open, search, exportOrder, exporting }) {
  const { resumen, cantidad, pagina, paginas } = data
  const [scrollKey, setScrollKey] = useState(0)
  const first = cantidad ? (pagina - 1) * filters.limite + 1 : 0
  const last = Math.min(pagina * filters.limite, cantidad)
  const change = values => {
    setScrollKey(k => k + 1)
    update(values)
  }
  return <section className="inventory">
    <header className="page-head">
      <div><h1>Inventario</h1><p>{session.admin ? 'Gestioná tus productos, precios y stock.' : 'Consultá precios y stock disponible.'}</p></div>
      {session.admin && <div className="flex items-center gap-2.5">
        <button className="btn" onClick={exportOrder} disabled={exporting || !!error}
          title="Descargar pedido de reposición en Excel">
          {exporting ? <LoaderCircle size={16} className="animate-spin" /> : <Download size={16} />}Exportar pedido
        </button>
        <button className="btn primary" onClick={() => open('new')} disabled={!!error || !resumen}>
          <Plus size={18} />Nuevo producto
        </button>
      </div>}
    </header>

    <div className="grid grid-cols-4 gap-3.5 stats">
      {cards.map(([state, title, Icon, key]) =>
        <button key={state} aria-pressed={filters.estado === state} className={'stat ' + state}
          onClick={() => change({ estado: state === filters.estado ? 'todos' : state, buscar: '', categoria: '' })}>
          <span className="stat-info"><span>{title}</span><strong>{resumen ? resumen[key].toLocaleString('es-AR') : '—'}</strong></span>
          <span className="stat-icon"><Icon size={21} /></span>
        </button>)}
    </div>

    <section className="inventory-panel">
      <div className="toolbar">
        <div className="search">
          <Search size={17} />
          <input ref={search} aria-label="Buscar en inventario" autoComplete="off" placeholder="Buscar por nombre o código…"
            value={filters.buscar} onChange={e => change({ buscar: e.target.value })} />
          {filters.buscar ? <button className="icon-button" aria-label="Borrar búsqueda"
            onClick={() => { change({ buscar: '' }); search.current.focus() }}><X size={15} /></button> : <kbd>Ctrl F</kbd>}
        </div>
        <div className="grow" />
        <Dropdown label="Categoría" icon={Layers} value={filters.categoria} active={!!filters.categoria}
          options={[['', 'Todas las categorías'], ...(resumen?.categorias ?? []).map(c => [c, c])]}
          onChange={categoria => change({ categoria })} />
        <Dropdown label="Estado" icon={ListFilter} value={filters.estado} active={filters.estado !== 'todos'}
          options={Object.entries(estados)} onChange={estado => change({ estado })} />
        <button type="button" className="btn square" title="Restablecer filtros y orden" aria-label="Restablecer filtros y orden"
          onClick={() => change(inicial)} disabled={!filters.buscar && !filters.categoria && filters.estado === 'todos' && filters.orden === 'producto' && !filters.descendente}>
          <RotateCcw size={16} />
        </button>
      </div>
      <InventoryTable session={session} key={scrollKey} {...{ filters, data, loading, error, reload, open }}
        update={change} clear={() => change(inicial)} />
      <footer className="pagination">
        <span>{first}–{last} de {cantidad} {cantidad === 1 ? 'producto' : 'productos'}</span>
        <div className="flex items-center gap-2">
          <span className="mr-1">Filas por página</span>
          <Dropdown compact label="Filas por página" value={String(filters.limite)}
            options={['10', '25', '50', '100'].map(n => [n, n])} onChange={n => change({ limite: Number(n) })} />
          <span className="page-count">{pagina} de {paginas}</span>
          <button className="btn square" aria-label="Página anterior" disabled={pagina <= 1}
            onClick={() => change({ pagina: pagina - 1 })}><ChevronLeft size={16} /></button>
          <button className="btn square" aria-label="Página siguiente" disabled={pagina >= paginas}
            onClick={() => change({ pagina: pagina + 1 })}><ChevronRight size={16} /></button>
        </div>
      </footer>
    </section>
  </section>
}
