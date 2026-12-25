import { Bulk, Columns, Inline, useSaved, Views } from './InventoryTools'
import { useMemo, useState, useRef } from 'react'
import {
  ArrowDown, ArrowUp, ArrowUpDown, CircleCheck, ChevronLeft, ChevronRight, CircleX,
  Upload, Star, Download, Hammer, Layers, ListFilter, LoaderCircle, Package, PackageOpen, PackagePlus, Plus,
  Search, TriangleAlert, Wrench, Ruler, Nut, Drill, LockKeyhole, Hand, X, RotateCcw,
} from 'lucide-react'
import { call, mensaje, estados, inicial, moneda } from './bridge'
import { Dropdown, RowMenu } from './Controls'

const cards = [
  ['todos', 'Total productos', Package, 'total'],
  ['disponible', 'En stock', CircleCheck, 'disponible'],
  ['bajo', 'Stock bajo', TriangleAlert, 'bajo'],
  ['agotado', 'Sin stock', CircleX, 'agotado'],
]

const headers = [
  ['producto','Producto',202], ['codigo_barras','Código de barras',150,true], ['marca','Marca',110,true],
  ['unidad','Unidad',90,true], ['categoria','Categoría',105,true], ['proveedor','Proveedor',122,true],
  ['costo_actual','Costo',99,true], ['precio_venta','Precio de venta',137], ['margen','Margen %',95,true],
  ['stock_actual','Stock',76], ['stock_minimo','Mínimo',77,true], ['estado','Estado',110],
]

const glyphs = [
  [/martillo|mazo/i, Hammer], [/taladro|atornillador/i, Drill], [/llave|pinza|destornillador/i, Wrench],
  [/métrica|nivel|regla/i, Ruler], [/tornillo|tuerca|bul[oó]n/i, Nut], [/candado/i, LockKeyhole], [/guante/i, Hand],
]

function ProductRow({ product, open, session, visible, selected, toggle, refresh, notify }) {
  const Icon = glyphs.find(([pattern]) => pattern.test(product.producto))?.[1] || Package
  const active = !!product.activo
  return <tr>
    {session.admin && <td className="check-cell"><input type="checkbox" checked={selected.has(product.codigo)} disabled={!active}
      aria-label={'Seleccionar '+product.codigo} onChange={()=>toggle(product.codigo)}/></td>}
    <td>
      <button disabled={!session.admin} className="product-entry disabled:opacity-100" onClick={() => open(active ? 'edit' : 'restore', product)}
        title={product.producto + ' · ' + product.codigo}>
        <span className="item-icon"><Icon size={18} /></span>
        <span className="min-w-0 text-left">
          <span className="product-name font-medium">{product.producto}</span>
          <span className="code">{product.codigo} {!!product.favorito && <Star size={11} className="inline text-accent-text" fill="currentColor"/>}</span>
        </span>
      </button>
    </td>
    {visible.slice(1,-1).map(([key])=>{
      if(['stock_actual','stock_minimo','precio_venta'].includes(key)) return <Inline key={key} field={key} enabled={session.admin && active}
        {...{product,notify,refresh}}>{key==='precio_venta'?moneda(product[key]):product[key]}</Inline>
      if(key==='margen') return <td key={key} className="numeric">{product.precio_venta>0?((1-product.costo_actual/product.precio_venta)*100).toFixed(1)+'%':'—'}</td>
      if(key==='costo_actual') return <td className="numeric" key={key}>{moneda(product[key])}</td>
      return <td key={key} title={product[key]}>{product[key]||'—'}</td>
    })}
    <td><span className={'status ' + product.estado}><i />{active ? estados[product.estado] : 'Archivado'}</span></td>
    {session.admin && <td><div className="flex items-center justify-end gap-1">
      {active && <button type="button" className="icon-button adjust" aria-label={'Ajustar stock de ' + product.producto}
        title="Ajustar stock" onClick={() => open('adjust', product)}><PackagePlus size={17} /></button>}
      <RowMenu product={product} open={open} />
    </div></td>}
  </tr>
}

function InventoryTable({ session, filters, data, update, loading, error, reload, open, clear, visible, selected, toggle, selectAll, refresh, notify }) {
  const sorted = filters.descendente ? ArrowDown : ArrowUp
  const hasFilters = filters.favoritos || filters.buscar || filters.categoria || filters.estado !== 'todos'
  function sort(column) {
    update({ orden: column, descendente: filters.orden === column && !filters.descendente })
  }
  return <div className="table-scroll" aria-busy={loading}>
    <table className={visible.length>7?'many':''} aria-label="Inventario de productos" style={{minWidth:visible.reduce((n,col)=>n+col[2],session.admin?120:0)}}>
      <colgroup>
        {session.admin && <col style={{width:36}}/>}
        {visible.map(([key,,width])=><col className={key==='producto'?'name':''} key={key} style={{width:key==='producto'?undefined:width}}/>)}
        {session.admin && <col style={{width:84}}/>}
      </colgroup>
      <thead><tr>
        {session.admin && <th className="check-cell"><input type="checkbox" aria-label="Seleccionar todos los filtrados"
          disabled={loading || !data.seleccionables || filters.estado==='archivado'} checked={!!selected.size && selected.size===data.seleccionables}
          ref={node=>{if(node)node.indeterminate=!!selected.size&&selected.size!==data.seleccionables}}
          onChange={e=>selectAll(e.target.checked)}/></th>}
        {visible.map(([key, label], i) => {
          if (key==='margen')return <th key={key} className="numeric">{label}</th>
          const active = filters.orden === key
          const Icon = active ? sorted : ArrowUpDown
          const secondary = key === 'producto' ? ['codigo', 'Código'] : null
          const selected = active || filters.orden === secondary?.[0]
          return <th key={key} scope="col" aria-sort={selected ? (filters.descendente ? 'descending' : 'ascending') : 'none'}>
            <div className={'inventory-sorts ' + (['stock_actual','stock_minimo','costo_actual','precio_venta'].includes(key) ? 'justify-end' : '')}>
              <button className={active ? 'sorted' : ''} onClick={() => sort(key)}>{key==='precio_venta'?<><span className="wide-price">Precio de venta</span><span className="short-price">Venta</span></>:label}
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
        {!error && data.productos.map(p => <ProductRow {...{visible,selected,toggle,refresh,notify}} session={session} product={p} key={p.codigo} open={open} />)}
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

export default function Inventory({ importList, notify, refresh, session, filters, data, update, loading, error, reload, open, search, exportOrder, exporting }) {
  const { resumen, cantidad, pagina, paginas } = data
  const [cols,setCols]=useSaved('columnas',['categoria','costo_actual','stock_minimo'])
  const options = useMemo(()=>headers.filter(([key])=>session.ver_costos || !['costo_actual','margen'].includes(key)),[session.ver_costos])
  const visible = useMemo(()=>options.filter(([key,,,optional])=>!optional || cols.includes(key)),[cols,options])
  const [selected,setSelected] = useState(new Set())
  const selecting = useRef(0)
  const clear = ()=>{selecting.current++;setSelected(new Set())}
  function toggle(code){
    selecting.current++
    const next=new Set(selected)
    if(next.has(code))next.delete(code)
    else next.add(code)
    setSelected(next)
  }
  async function selectAll(include){
    if(!include)return clear()
    try {
      const seq=++selecting.current
      const result=await call('listar_productos',{...filters,solo_codigos:true})
      if(seq===selecting.current)setSelected(new Set(result.codigos))
    } catch(err){notify(mensaje(err),true)}
  }
  const [scrollKey, setScrollKey] = useState(0)
  const first = cantidad ? (pagina - 1) * filters.limite + 1 : 0
  const last = Math.min(pagina * filters.limite, cantidad)
  const change = values => {
    if(!values.pagina || values.estado!==undefined)clear()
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
        <button className="btn primary" onClick={importList}><Upload size={16}/>Importar lista / inventario</button>
        <button className="btn" onClick={() => open('new')} disabled={!!error || !resumen}>
          <Plus size={18} />Nuevo producto
        </button>
      </div>}
    </header>

    <div className="grid grid-cols-4 gap-3.5 stats">
      {cards.map(([state, title, Icon, key]) =>
        <button key={state} aria-pressed={filters.estado === state} className={'stat ' + state}
          onClick={() => change({ ...inicial, estado: state === filters.estado ? 'todos' : state, buscar: '', categoria: '' })}>
          <span className="stat-info"><span>{title}</span><strong>{resumen ? resumen[key].toLocaleString('es-AR') : '—'}</strong></span>
          <span className="stat-icon"><Icon size={21} /></span>
        </button>)}
    </div>

    <section className="inventory-panel">
      <Views filters={filters} initial={inicial} change={change}/>
      <div className="toolbar">
        <Columns {...{cols,setCols}} options={options.filter(c=>c[3])}/>
        <div className="search">
          <Search size={17} />
          <input ref={search} aria-label="Buscar en inventario" autoComplete="off" placeholder="Nombre, código o barras…"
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
          onClick={() => change(inicial)} disabled={filters.activos && !filters.favoritos && !filters.buscar && !filters.categoria && filters.estado === 'todos' && filters.orden === 'producto' && !filters.descendente}>
          <RotateCcw size={16} />
        </button>
      </div>
      <InventoryTable session={session} key={scrollKey} {...{ filters, data, loading, error, reload, open }}
        {...{visible,selected,toggle,selectAll,refresh,notify}} update={change} clear={() => change(inicial)} />
      {!!selected.size && <Bulk {...{selected,clear,refresh,notify}}/>}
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
