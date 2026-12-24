import { useVirtualizer } from '@tanstack/react-virtual'
import { useDeferredValue } from 'react'
import { CreditCard, ArrowLeftRight } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowDown, ArrowUp, Banknote, Check, ListFilter, LoaderCircle, Minus, Package, Plus, ReceiptText, ScanBarcode,
  ShoppingCart, Trash2, X,
} from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { Modal } from './Controls'
import { ReceiptActions } from './Receipts'
import './checkout.css'

const clean = text => text.trim().toUpperCase().replace(/\s+/g, ' ')
const fold = text => clean(text).normalize('NFD').replace(/\p{Diacritic}/gu, '')
const empty = { subtotal: 0, descuento: 0, total: 0, vuelto: 0, faltante: 0 }
const collator = new Intl.Collator('es', { numeric: true, sensitivity: 'base' })

function sorted(items, key, descending) {
  if (!key) return items
  return [...items].sort((a, b) => {
    const comparison = typeof a[key] === 'string'
      ? collator.compare(a[key], b[key]) : a[key] - b[key]
    return descending ? -comparison : comparison
  })
}

function Catalog({ products, cart, add, search, notify, busy, loading, error, retry }) {
  const [query, setQuery] = useState('')
  const [order, setOrder] = useState({ key: 'producto', desc: false })
  const deferred = useDeferredValue(query)
  const list = useRef(null)
  const results = useMemo(() => {
    const term = fold(deferred)
    const found = term ? products.filter(p => fold(p.codigo).includes(term) || fold(p.producto).includes(term)) : products
    return sorted(found, order.key, order.desc)
  }, [products, deferred, order])
  const virtual = useVirtualizer({count:results.length,getScrollElement:()=>list.current,estimateSize:()=>window.innerHeight<=740?48:56,overscan:6})

  function sortButton(key, label) {
    const Icon = order.desc ? ArrowDown : ArrowUp
    const selected = order.key === key
    return <button type="button" title={'Ordenar por ' + label} aria-pressed={selected}
      onClick={() => {
        setOrder({ key, desc: selected && !order.desc })
        change(query)
      }}>{label}{selected && <Icon size={12} />}</button>
  }

  function change(value) {
    setQuery(value)

    if (list.current) list.current.scrollTop = 0
  }
  function scan(e) {
    if (e.ctrlKey || e.key !== 'Enter' || e.nativeEvent.isComposing) return
    e.preventDefault()
    if (e.repeat || !query.trim() || loading || busy) return
    const code = clean(e.currentTarget.value)
    const exact = products.find(p => p.codigo === code)
    const match = exact || (deferred===query && results.length === 1 ? results[0] : null)
    if (!match) {
      notify(results.length ? 'Elegí un resultado o ingresá el código completo.' : 'No se encontró el producto.', true)
      search.current.select()
      return
    }
    if (add(match)) change('')
    else search.current.select()
  }
  return <section className="panel pos-catalog">
    <div className="pos-catalog-head">
      <h2><Package size={18} />Productos <span className="pos-count">{results.length}</span></h2>
      <div className="search pos-search">
        <ScanBarcode size={18} />
        <input ref={search} value={query} aria-label="Buscar o escanear producto" disabled={busy} autoComplete="off"
          onChange={e => change(e.target.value)} onKeyDown={scan} placeholder="Buscar por nombre o código…" />
        {query ? <button className="icon-button" onClick={() => { change(''); search.current.focus() }}
          aria-label="Borrar búsqueda"><X size={15} /></button> : <kbd>Ctrl F</kbd>}
      </div>
    </div>
    <div className="pos-product-grid pos-labels">
      <span>{sortButton('producto', 'Producto')}<span> / </span>{sortButton('codigo', 'Código')}</span>
      {sortButton('precio_venta', 'Precio')}{sortButton('stock_actual', 'Stock')}<span />
    </div>
    <div ref={list} className="pos-scroll" aria-busy={loading}>
      {error ? <div className="pos-empty" role="alert">{error}<button className="btn" onClick={retry}>Reintentar</button></div>
        : !results.length ? <div className="pos-empty">
          {loading ? <LoaderCircle className="animate-spin" /> : query ? 'Sin resultados' : 'Sin productos activos'}
        </div> : <div style={{height:virtual.getTotalSize(),position:'relative'}}>{virtual.getVirtualItems().map(row => {
          const p=results[row.index]
          const remaining = Math.max(0, p.stock_actual - (cart.get(p.codigo) || 0))
          const status = !remaining ? 'agotado' : remaining <= p.stock_minimo ? 'bajo' : 'disponible'
          const price = moneda(p.precio_venta)
          return <button key={p.codigo} ref={virtual.measureElement} data-index={row.index} style={{position:'absolute',top:0,left:0,transform:'translateY('+row.start+'px)'}} className="pos-product-grid pos-product"
            title={p.producto + ' · ' + price + ' · ' + remaining + ' disponibles'}
            aria-label={'Agregar ' + p.producto + ' al ticket'} disabled={!remaining || busy || loading}
            onClick={e => { if (e.detail < 2 && add(p) && query) change('') }}>
            <span className="pos-product-info"><strong>{p.producto}</strong><small>{p.codigo}</small></span>
            <span className="pos-price">{price}</span>
            <span className={'status ' + status}>{remaining}</span>
            <span className="pos-add"><Plus size={15} /></span>
          </button>
        })}</div>}
    </div>
  </section>
}

function DailySummary({ data }) {
  return <section className="panel pos-day" aria-label="Resumen del día">
    <div><ReceiptText size={17} /><span>Ventas de hoy</span><strong>{data?.cantidad ?? '—'}</strong></div>
    <div><Banknote size={18} /><span>Facturado hoy</span><strong>{data ? moneda(data.total) : '—'}</strong></div>
  </section>
}

function TicketLine({ item, amount, change, busy }) {
  const { codigo, producto, precio_venta, stock_actual, cantidad } = item
  const badStock = !stock_actual || cantidad > stock_actual
  return <div className="pos-line" data-codigo={codigo}>
    <span className="pos-product-info" title={(producto || codigo) + ' · ' + codigo}>
      <strong>{producto || codigo}</strong>
      <small className={badStock ? 'danger-text' : ''}>
        {!producto ? 'Inactivo' : badStock ? 'Stock disponible ' + stock_actual : moneda(precio_venta) + ' c/u'}
      </small>
    </span>
    <div className="pos-stepper">
      <button disabled={busy} onClick={() => change(codigo, cantidad - 1)} aria-label={'Restar una unidad de ' + codigo}>
        <Minus size={14} /></button>
      <input type="number" min="1" max={Math.min(stock_actual || 1, 1000000)} step="1"
        aria-label={'Cantidad de ' + codigo} value={cantidad} disabled={busy}
        onFocus={e => e.target.select()}
        onChange={e => change(codigo, e.target.value === '' ? '' : Number(e.target.value))}
        onBlur={() => { if (cantidad === '') change(codigo, 1) }} />
      <button disabled={busy || !stock_actual || cantidad >= Math.min(stock_actual, 1000000)}
        onClick={() => change(codigo, Number(cantidad) + 1)} aria-label={'Sumar una unidad de ' + codigo}><Plus size={14} /></button>
    </div>
    <strong className="pos-line-total" title={amount == null ? '' : moneda(amount)}>{amount == null ? '—' : moneda(amount)}</strong>
    <button className="icon-button" aria-label={'Quitar ' + codigo} onClick={() => change(codigo, 0)}
      disabled={busy} title="Quitar producto"><Trash2 size={15} /></button>
  </div>
}

// Una sola cotización en vuelo. Cada cambio invalida el permiso de cobro previo.
function useQuote(request) {
  const [preview, setPreview] = useState(null)
  const queue = useRef(Promise.resolve())
  useEffect(() => {
    if (!request) return
    let stale = false
    queue.current = queue.current.then(async () => {
      if (stale) return
      try {
        const quote = await call('cotizar_venta', ...request)
        if (!stale) setPreview({ request, quote })
      } catch (err) {
        if (!stale) setPreview({ request, error: mensaje(err) })
      }
    })
    return () => { stale = true }
  }, [request])
  return preview?.request === request ? preview : null
}

export default function Checkout({ pending, consume, info, active, revision, onChange, notify, search }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [refresh, setRefresh] = useState(0)
  const [cart, setCart] = useState(new Map())
  const [lineOrder, setLineOrder] = useState('')
  const [payment, setPayment] = useState('Efectivo')
  const [type, setType] = useState('%')
  const [discount, setDiscount] = useState('')
  const [cash, setCash] = useState('')
  const [receipt, setReceipt] = useState(null)
  const [busy, setBusy] = useState(false)
  const charging = useRef(false)
  const lines = useRef(null)
  const retry = () => setRefresh(n => n + 1)
  const cashPayment = payment === 'Efectivo'

  useEffect(() => {
    if (active) search.current?.focus()
  }, [active, search])
  useEffect(() => {
    if (!active) return
    let stale = false
    setLoading(true)
    call('catalogo_caja').then(response => {
      if (stale) return
      setData(response)
      setError('')
    }).catch(err => {
      if (stale) return
      setData(null)
      setError(mensaje(err))
    }).finally(() => { if (!stale) setLoading(false) })
    return () => { stale = true }
  }, [active, revision, refresh])

  const products = useMemo(() => new Map(data?.productos.map(p => [p.codigo, p])), [data])
  const rows = useMemo(() => Array.from(cart, ([codigo, cantidad]) => ({
    ...products.get(codigo), codigo, cantidad,
  })), [cart, products])
  const units = rows.reduce((sum, row) => sum + Number(row.cantidad), 0)
  const invalid = rows.some(row => !Number.isInteger(row.cantidad) || row.cantidad < 1 || row.cantidad > 1000000)
  const short = rows.some(row => !row.stock_actual || row.cantidad > row.stock_actual)
  const request = useMemo(() => {
    if (!active || loading || !rows.length || invalid || short) return null
    const items = rows.map(({ codigo, cantidad, precio_venta }) => ({ codigo, cantidad, precio_venta }))
    return [items, payment, type, discount.trim(), cash.trim()]
  }, [active, loading, rows, invalid, short, payment, type, discount, cash])
  const preview = useQuote(request)
  // Estimación visual mientras responde Python. Nunca autoriza un cobro.
  const estimate = useMemo(() => {
    if (!request || preview) return null
    const cents = rows.map(r => Math.round(r.precio_venta * 100) * r.cantidad)
    const subtotal = cents.reduce((a,b)=>a+b,0)
    const rate = Number(discount.replace(',','.'))
    const off = Math.round((type==='%' ? subtotal * rate / 100 : rate * 100) + Number.EPSILON)
    if (!Number.isFinite(off) || off < 0 || off > subtotal) return null
    const total = subtotal-off
    const paid = cashPayment && cash ? Math.round(Number(cash.replace(',','.'))*100) : total
    if (!Number.isFinite(paid)) return null
    return {subtotal:subtotal/100, descuento:off/100, total:total/100, importes:cents.map(n=>n/100),
      faltante:Math.max(0,total-paid)/100, vuelto:Math.max(0,paid-total)/100}
  },[request,preview,rows,discount,type,cash,cashPayment])
  const quote = rows.length ? preview?.quote ?? estimate : empty
  const displayRows = sorted(rows.map((row, index) => ({ ...row, importe: quote?.importes?.[index] })),
    lineOrder, ['cantidad', 'precio_venta', 'importe'].includes(lineOrder))
  const issue = invalid ? 'Ingresá una cantidad entera entre 1 y 1.000.000.'
    : short ? 'Revisá los productos sin stock suficiente.' : preview?.error

  function loadTicket({venta, items}) {
    setCart(new Map(items.map(item => [item.codigo, item.cantidad])))
    setPayment(info.pagos.includes(venta.medio_pago) ? venta.medio_pago : 'Efectivo')
    setCash('')
    setType(venta.descuento ? '$' : '%')
    setDiscount(venta.descuento ? String(venta.descuento) : '')
    setLineOrder('')
    consume(null)
    notify('Ticket #' + venta.id + ' cargado con precios actuales. Revisá el total antes de cobrar.')
  }
  useEffect(()=>{
    if(!active || !pending || loading || !data) return
    if (pending.venta) {
      if (!cart.size) loadTicket(pending)
      return
    }
    const product=products.get(pending)
    if(product) add(product)
    else notify('Producto no disponible',true)
    consume(null)
  },[pending,active,loading,data])
  useEffect(()=>{
    if(!active) return
    function quick(e){
      if(document.querySelector('dialog[open]') || e.repeat) return
      if(e.key==='F9'||(e.ctrlKey && e.key==='Enter')){
        e.preventDefault()
        document.querySelector('.pos-confirm')?.click()
      }
    }
    window.addEventListener('keydown',quick)
    return ()=>window.removeEventListener('keydown',quick)
  },[active])
  function change(code, amount) {
    if (charging.current) return
    setCart(current => {
      const next = new Map(current)
      if (amount !== '' && amount <= 0) next.delete(code)
      else next.set(code, amount)
      return next
    })
  }
  function add(product) {
    const amount = Number(cart.get(product.codigo) || 0) + 1
    if (amount > Math.min(product.stock_actual, 1000000)) {
      notify('No podés agregar más unidades de ' + product.producto + '.', true)
      return false
    }
    change(product.codigo, amount)
    search.current?.animate([{background:'#10b98144'},{background:'transparent'}],250)
    search.current?.focus()
    requestAnimationFrame(() => {
      lines.current?.querySelector('[data-codigo="' + CSS.escape(product.codigo) + '"]')?.scrollIntoView({ block: 'nearest' })
    })
    return true
  }
  async function charge() {
    if (!active || !quote?.token || charging.current) return
    charging.current = true
    setBusy(true)
    try {
      const ticket = await call('confirmar_venta', quote.token)
      setReceipt(ticket.id)
      setCart(new Map())
      setDiscount('')
      setCash('')
      onChange()
      notify('Venta #' + ticket.id + ' registrada por ' + moneda(ticket.total) + '.')
      requestAnimationFrame(() => { if (search.current?.offsetWidth) search.current.focus() })
    } catch (err) {
      notify(mensaje(err), true)
      retry()
    } finally {
      charging.current = false
      setBusy(false)
    }
  }
  const draft = quote?.token ? {
    venta: { ...quote, medio_pago: payment, borrador: true },
    items: displayRows.map(row => ({ ...row, precio_unitario: row.precio_venta, total: row.importe })),
  } : null

  return <section className="workspace pos">
    {active && pending?.venta && cart.size > 0 && <Modal title="Reemplazar el carrito" onClose={() => consume(null)}>
      <div className="form-head"><h2>¿Reemplazar el carrito?</h2></div>
      <div className="form-body">Se quitarán los productos actuales y se cargará el ticket #{pending.venta.id} con precios vigentes. El ticket original se conserva.</div>
      <div className="form-footer flex justify-end gap-3">
        <button className="btn" onClick={() => consume(null)}>Conservar carrito</button>
        <button className="btn primary" onClick={() => loadTicket(pending)}>Cargar ticket</button>
      </div>
    </Modal>}
    <header className="page-head">
      <div><h1>Caja Rápida</h1><p>Escaneá un código y pulsá Enter, o elegí un producto.</p></div>
      <ReceiptActions id={receipt} source="checkout" disabled={busy || !active} notify={notify} />
    </header>
    <div className="pos-layout">
      <div className="pos-sidebar">
        <Catalog products={data?.productos || []} {...{ cart, add, search, notify, busy, loading, error, retry }} />
        <DailySummary data={data?.hoy} />
      </div>
      <section className="panel pos-ticket">
        <header className="pos-ticket-head">
          <h2><ShoppingCart size={18} />Ticket de venta</h2>
          <div className="pos-ticket-tools">
            <ReceiptActions source="draft" draft={draft} disabled={busy || !active} notify={notify} />
            <span className="pos-count">{units} {units === 1 ? 'unidad' : 'unidades'}</span>
            {rows.length > 1 && <label className="pos-line-order" title="Orden del ticket">
              <ListFilter size={16} />
              <select value={lineOrder} aria-label="Orden del ticket" onChange={e => setLineOrder(e.target.value)}>
                <option value="">Orden de carga</option><option value="producto">Producto</option>
                <option value="cantidad">Mayor cantidad</option><option value="precio_venta">Mayor precio unitario</option>
                <option value="importe">Mayor subtotal</option>
              </select>
            </label>}
          </div>
        </header>
        <div className="pos-scroll" ref={lines}>
          {rows.length ? displayRows.map(item =>
            <TicketLine key={item.codigo} {...{ item, change, busy }} amount={item.importe} />)
            : <div className="pos-empty">
              <span className="empty-icon"><ShoppingCart size={23} /></span>
              <strong>El ticket está vacío</strong>
              <button className="btn primary" onClick={()=>search.current?.focus()}>Buscar producto</button>
            </div>}
        </div>
        <footer className="pos-payment">
          <div className="pos-payment-fields">
            <div className="field">
              <div className="v5-chips discount"><label htmlFor="pos-discount">Desc.</label>{[5,10,15].map(v=><button key={v} disabled={busy} aria-pressed={type==='%'&&discount===String(v)} onClick={()=>{setType('%');setDiscount(String(v))}}>{v}%</button>)}</div>
              <div className="input-control pos-discount">
                <input id="pos-discount" inputMode="decimal" name="descuento" value={discount} disabled={busy}
                  onChange={e => setDiscount(e.target.value)} placeholder="0" />
                <select aria-label="Tipo de descuento" name="tipo" value={type} disabled={busy}
                  onChange={e => setType(e.target.value)}><option>%</option><option>$</option></select>
              </div>
            </div>
            <label className="field"><span className="flex gap-2 items-center">{payment==="Efectivo"?<Banknote size={15}/>:payment==="Transferencia"?<ArrowLeftRight size={15}/>:<CreditCard size={15}/>} Medio de pago</span>
              <select name="pago" className="input-control" disabled={busy} value={payment}
                onChange={e => { setPayment(e.target.value); setCash('') }}>
                {info?.pagos?.map(p => <option key={p}>{p}</option>)}
              </select>
            </label>
            {cashPayment && <>
              <label className="field">Efectivo recibido
                <div className="input-control"><span className="pos-currency">$</span>
                  <input name="recibido" inputMode="decimal" value={cash} disabled={busy}
                    onChange={e => setCash(e.target.value)} placeholder="Importe exacto" />
                </div>
              </label>
              <div className={'pos-change ' + (quote?.faltante ? 'agotado' : 'disponible')} aria-live="polite">
                <span>{quote?.faltante ? 'Faltan' : 'Vuelto'}</span>
                <strong>{quote ? moneda(quote.faltante || quote.vuelto) : '—'}</strong>
              </div>
            </>}
          </div>
          <div className="pos-bill">
            {issue ? <span className="danger-text" role="alert">{issue}</span> :
              <><span>Subtotal {quote ? moneda(quote.subtotal) : '—'}</span>
                <span>Descuento {quote ? moneda(quote.descuento) : '—'}</span></>}
          </div>
          <div className="pos-total">
            <span>Total a cobrar</span><strong>{quote ? moneda(quote.total) : '—'}</strong>
          </div>
          <button className="btn pos-confirm" disabled={busy || !quote?.token} onClick={charge}>
            {busy ? <LoaderCircle className="animate-spin" size={18} /> : <Check size={18} />}
            {busy ? 'Registrando venta…' : 'Confirmar venta · F9'}
          </button>
        </footer>
      </section>
    </div>
  </section>
}
