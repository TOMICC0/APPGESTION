import { useVirtualizer } from '@tanstack/react-virtual'
import { useDeferredValue } from 'react'
import { beep, EmptyTicket, Split } from "./PosTools"
import { Star, Wallet, CreditCard, ArrowLeftRight } from 'lucide-react'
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

function Catalog({ star, products, cart, add, search, notify, busy, loading, error, retry }) {
  const [query, setQuery] = useState('')
  const [order, setOrder] = useState({ key: 'producto', desc: false })
  const [onlyStock,setOnlyStock] = useState(false)
  const deferred = useDeferredValue(query)
  const list = useRef(null)
  const results = useMemo(() => {
    const term = fold(deferred.replace(/^\d+\*/, ""))
    const found = term ? products.filter(p => fold(p.codigo).includes(term) || fold(p.codigo_barras).includes(term) || fold(p.producto).includes(term)) : products
    return sorted(onlyStock ? found.filter(p=>p.stock_actual > (cart.get(p.codigo)||0)) : found, order.key, order.desc)
  }, [products, deferred, order, onlyStock, cart])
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
    const [, qty, code] = clean(e.currentTarget.value).match(/^(?:(\d+)\*)?(.*)$/)
    if (!code || Number(qty)===0) return notify('Revisá la cantidad y el código.',true)
    const matches = products.filter(p => p.codigo === code || clean(p.codigo_barras) === code)
    if (matches.length>1) return notify('Código ambiguo. Elegí el producto en la lista.',true)
    const exact = matches[0]
    const match = exact || (deferred===query && results.length === 1 ? results[0] : null)
    if (!match) {
      notify(results.length ? 'Elegí un resultado o ingresá el código completo.' : 'No se encontró el producto.', true)
      search.current.select()
      return
    }
    if (add(match, Number(qty||1))) change('')
    else search.current.select()
  }
  return <section className="panel pos-catalog">
    <div className="pos-catalog-head">
      <h2><Package size={18} />Productos <span className="pos-count">{results.length}</span>
        <label className="stock-check ml-auto"><input type="checkbox" checked={onlyStock} onChange={e=>setOnlyStock(e.target.checked)}/>Solo con stock</label></h2>
      <div className="search pos-search">
        <ScanBarcode size={18} />
        <input ref={search} value={query} aria-label="Buscar o escanear producto" disabled={busy} autoComplete="off"
          onChange={e => change(e.target.value)} onKeyDown={scan} placeholder="Nombre, barras o 5*código…" />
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
          return <div key={p.codigo} ref={virtual.measureElement} data-index={row.index} style={{position:'absolute',top:0,left:0,transform:'translateY('+row.start+'px)'}} className="pos-catalog-row">
            <button className="icon-button" disabled={busy} aria-label={'Favorito ' + p.codigo} aria-pressed={!!p.favorito}
              onClick={()=>star(p)}><Star size={16} fill={p.favorito?'currentColor':'none'}/></button>
            <button className="pos-product-grid pos-product"
            title={p.producto + ' · ' + price + ' · ' + remaining + ' disponibles'}
            aria-label={'Agregar ' + p.producto + ' al ticket'} disabled={!remaining || busy || loading}
            onClick={e => { if (e.detail < 2 && add(p) && query) change('') }}>
            <span className="pos-product-info"><strong>{p.producto}</strong><small>{p.codigo}</small></span>
            <span className="pos-price">{price}</span>
            <span className={'status ' + status}>{remaining}</span>
            <span className="pos-add"><Plus size={15} /></span>
          </button></div>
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

export default function Checkout({ openShift, pending, consume, info, active, revision, onChange, notify, search }) {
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
  const [customers,setCustomers] = useState([])
  const [customer,setCustomer] = useState('')
  const [budget,setBudget] = useState(null)
  const [split,setSplit] = useState({primero:'Efectivo',segundo:'Transferencia',monto:''})
  const [tabs,setTabs] = useState([null])
  const [index,setIndex] = useState(0)
  const last = useRef(null)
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
    Promise.all([call('catalogo_caja'),call('listar_clientes')]).then(([response,clients]) => {
      if (stale) return
      setCustomers(clients)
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
  const splitPending = payment==='Pago mixto' && !split.monto.trim()
  const request = useMemo(() => {
    if (!active || loading || !rows.length || invalid || short || splitPending) return null
    const items = rows.map(({ codigo, cantidad, precio_venta }) => ({ codigo, cantidad, precio_venta }))
    return [items, payment, type, discount.trim(), cash.trim(), {
      cliente_id: Number(customer)||null, mixto: payment==='Pago mixto'?split:null, presupuesto_id:budget,
    }]
  }, [active, loading, rows, invalid, short, payment, type, discount, cash, customer, budget, split, info.caja])
  const preview = useQuote(request)
  // Estimación visual mientras responde Python. Nunca autoriza un cobro.
  const estimate = useMemo(() => {
    if (!request || preview || payment==='Pago mixto' || info.caja.ajustes[payment]) return null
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
    : short ? 'Revisá los productos sin stock suficiente.' : splitPending ? 'Ingresá el importe del primer pago.' : preview?.error

  function switchTicket(next) {
    if (busy || next === index || next >= 5) return
    const saved = [...tabs]
    saved[index] = { cart, payment, type, discount, cash, customer, budget, split, lineOrder, last:last.current }
    const target = saved[next]
    saved[next] = null
    setTabs(saved)
    setIndex(next)
    setCart(target?.cart || new Map())
    setPayment(target?.payment || 'Efectivo')
    setType(target?.type || '%')
    setDiscount(target?.discount || '')
    setCash(target?.cash || '')
    setCustomer(target?.customer || '')
    setBudget(target?.budget || null)
    setSplit(target?.split || {primero:'Efectivo',segundo:'Transferencia',monto:''})
    setLineOrder(target?.lineOrder || '')
    last.current = target?.last
    search.current?.focus()
  }
  async function star(p) {
    try {
      await call('favorito_caja',p.codigo,!p.favorito)
      onChange()
    } catch(err) {notify(mensaje(err),true)}
  }
  function clearTicket() {
    setCart(new Map())
    setDiscount('')
    setCash('')
    setBudget(null)
    setCustomer('')
    setPayment('Efectivo')
    setType('%')
    setSplit({...split,monto:''})
    last.current = null
  }
  async function saveBudget() {
    if (charging.current || busy) return
    charging.current = true
    setBusy(true)
    try {
      const id = await call('guardar_presupuesto',rows,type,discount,Number(customer)||null)
      clearTicket()
      onChange()
      notify('Presupuesto #' + id + ' guardado en Historial. No se descontó stock.')
    } catch(err) {notify(mensaje(err),true)}
    finally {charging.current=false;setBusy(false)}
  }
  function loadTicket({venta, items}) {
    setCustomer(venta.cliente_id ? String(venta.cliente_id) : '')
    setBudget(venta.presupuesto_id || null)
    last.current = items.at(-1)?.codigo
    setCart(new Map(items.map(item => [item.codigo, item.cantidad])))
    setPayment(info.pagos.includes(venta.medio_pago) ? venta.medio_pago : 'Efectivo')
    setCash('')
    setType(venta.descuento ? '$' : '%')
    setDiscount(venta.descuento ? String(venta.descuento) : '')
    setLineOrder('')
    consume(null)
    notify((venta.presupuesto_id ? 'Presupuesto #' : 'Ticket #') + venta.id + ' cargado con precios actuales. Revisá el total antes de cobrar.')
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
      if (busy) return
      if (e.key==='F2') {e.preventDefault();search.current?.focus();search.current?.select()}
      if (e.key==='F4') {
        e.preventDefault()
        const select = document.querySelector('.pos select[name=pago]')
        select?.focus()
        try {select?.showPicker?.()} catch { /* sigue disponible con las flechas */ }
      }
      if (e.key==='F8') {
        e.preventDefault()
        const free = tabs.findIndex((t,i)=>i!==index && !t?.cart.size && !t?.customer)
        if (tabs.length<5) switchTicket(tabs.length)
        else if(free>=0) switchTicket(free)
        else notify('Los cinco tickets están ocupados.',true)
      }
      if(e.key==='Escape') {
        search.current?.parentElement.querySelector('button')?.click()
        search.current?.focus()
      }
      if (['+','-'].includes(e.key) && !e.target.closest('input,select,textarea')) {
        const code = cart.has(last.current) ? last.current : [...cart.keys()].at(-1)
        if(code && products.has(code)) {
          e.preventDefault()
          if(e.key==='+') add(products.get(code))
          else change(code,cart.get(code)-1)
        }
      }
      if(e.key==='F9'||(e.ctrlKey && e.key==='Enter')){
        e.preventDefault()
        document.querySelector('.pos-confirm')?.click()
      }
    }
    window.addEventListener('keydown',quick)
    return ()=>window.removeEventListener('keydown',quick)
  })
  function change(code, amount) {
    if (charging.current) return
    setCart(current => {
      const next = new Map(current)
      if (amount !== '' && amount <= 0) next.delete(code)
      else next.set(code, amount)
      return next
    })
  }
  function add(product, qty=1) {
    const amount = Number(cart.get(product.codigo) || 0) + qty
    if (amount > Math.min(product.stock_actual, 1000000)) {
      if(info.caja.sonido) beep(true)
      notify('No podés agregar más unidades de ' + product.producto + '.', true)
      return false
    }
    if(info.caja.sonido) beep()
    last.current = product.codigo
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
      clearTicket()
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
    venta: { ...quote, cliente_nombre: customers.find(c=>c.id===Number(customer))?.nombre, medio_pago: payment, borrador: true },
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
      <div><h1>Caja Rápida</h1><p>F2 Buscar · F4 Pago · F8 Pausar · F9 / Ctrl+Enter Cobrar · ± Unidades · Esc Limpiar</p></div>
      <button className="btn ml-auto" disabled={busy} onClick={openShift}><Wallet size={16}/>Arqueo</button>
      <ReceiptActions id={receipt} source="checkout" disabled={busy || !active} notify={notify} />
    </header>
    <div className="pos-layout">
      <div className="pos-sidebar">
        <Catalog star={star} products={data?.productos || []} {...{ cart, add, search, notify, busy, loading, error, retry }} />
        <DailySummary data={data?.hoy} />
      </div>
      <section className="panel pos-ticket">
        <div className="quick-views ticket-tabs">
          {tabs.map((t,i)=><button key={i} disabled={busy} aria-pressed={i===index} onClick={()=>switchTicket(i)}>
            Ticket {i+1}{!!t?.cart.size && <i/>}
          </button>)}
          {tabs.length<5 && <button disabled={busy} onClick={()=>switchTicket(tabs.length)}>+ En espera</button>}
        </div>
        <header className="pos-ticket-head">
          <select className="input-control customer-select" aria-label="Cliente" disabled={busy} value={customer}
            onChange={e=>{setCustomer(e.target.value);if(!e.target.value && payment==='Cuenta corriente') setPayment('Efectivo')}}>
            <option value="">Consumidor Final</option>
            {customers.map(c=><option key={c.id} value={c.id}>{c.nombre} · {c.documento || '#'+c.id}</option>)}
          </select>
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
            : <EmptyTicket {...{data,add,notify,busy}}/>}
        </div>
        <footer className="pos-payment">
          <div className="pos-payment-fields">
            <div className="field">
              <div className="v5-chips discount"><label htmlFor="pos-discount">Desc.</label>{info.caja.chips.map(v=><button key={v} disabled={busy} aria-pressed={type==='%'&&discount===String(v)} onClick={()=>{setType('%');setDiscount(String(v))}}>{v}%</button>)}</div>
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
                {info.pagos.map(p => <option key={p} value={p}>{p}{info.caja.ajustes[p] ? ' (' + (info.caja.ajustes[p]>0?'+':'')+info.caja.ajustes[p]+'%)' : ''}</option>)}
                <option>Pago mixto</option>
                {!!customer && <option value="Cuenta corriente">Cuenta corriente / Fiado</option>}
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
          {payment==='Pago mixto' && <Split value={split} change={setSplit} methods={info.pagos} rates={info.caja.ajustes} {...{quote,busy}}/>}
          {cashPayment && rows.length>0 && <div className="quick-views bills">
            {['',10000,20000,50000].map(n=><button key={n} disabled={busy} onClick={()=>setCash(String(n))}>
              {n ? '$'+n.toLocaleString('es-AR') : 'Exacto'}</button>)}
          </div>}
          <div className="pos-bill">
            {issue ? <span className="danger-text" role="alert">{issue}</span> :
              <><span>Subtotal {quote ? moneda(quote.subtotal) : '—'}</span>
                <span>Descuento {quote ? moneda(quote.descuento) : '—'}</span>
                {!!quote?.ajuste_pago && <span>Ajuste {moneda(quote.ajuste_pago)}</span>}</>}
          </div>
          <div className="pos-total">
            <span>Total a cobrar</span><strong>{quote ? moneda(quote.total) : '—'}</strong>
          </div>
          <div className="flex items-center gap-2">
          <button className="btn" onClick={saveBudget} disabled={busy||!rows.length||invalid||loading||!!budget}
            title="Se guarda sin recargos de pago ni movimiento de stock">{budget?'Presup. #'+budget:'Guardar presupuesto'}</button>
          <button className="btn pos-confirm" disabled={busy || !quote?.token} onClick={charge}>
            {busy ? <LoaderCircle className="animate-spin" size={18} /> : <Check size={18} />}
            {busy ? 'Registrando venta…' : 'Confirmar venta · F9'}
          </button>
          </div>
        </footer>
      </section>
    </div>
  </section>
}
