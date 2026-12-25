import { useDeferredValue, useEffect, useMemo, useState } from 'react'
import {
  ArrowDown, ArrowUp, ArrowUpDown, Banknote, Ban, ChevronLeft, ChevronRight, CircleCheck,
  Download, ListFilter, LoaderCircle, ReceiptText, RotateCcw, Search, TriangleAlert, UsersRound,
} from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { CloseButton, Dropdown, Modal } from './Controls'
import { ReceiptActions } from './Receipts'
import './history.css'

import Budgets from './Budgets'
const salesColumns = [
  ['id', 'Ticket'], ['fecha_hora', 'Fecha y hora'], ['medio_pago', 'Medio de pago'],
  ['operador_nombre', 'Operador'],
  ['cantidad', 'Unidades', true], ['total', 'Total', true], ['anulada', 'Estado'],
]
const itemColumns = [
  ['codigo', 'Código'], ['producto', 'Producto'], ['cantidad', 'Cant.', true],
  ['precio_unitario', 'P. unitario', true], ['total', 'Subtotal', true],
]
const stats = [
  ['facturado', 'Total facturado', Banknote, 'todos'],
  ['confirmadas', 'Confirmadas', CircleCheck, 'disponible'],
  ['anuladas', 'Anuladas', Ban, 'agotado'],
]

function dateTime(value) {
  const [date, time] = value.split(/[T ]/)
  return date.split('-').reverse().join('/') + (time ? ' · ' + time.slice(0, 8) : '')
}

function Status({ sale }) {
  return <span className={'status ' + (sale.anulada ? 'agotado' : 'disponible')}>
    <i />{sale.anulada ? 'Anulada' : 'Confirmada'}
  </span>
}

function Headers({ columns, order, update, details = false }) {
  return <thead><tr>
    {columns.map(([key, label, numeric]) => {
      const active = key === order.orden
      const Icon = !active ? ArrowUpDown : order.descendente ? ArrowDown : ArrowUp
      return <th scope="col" key={key} aria-sort={active ? (order.descendente ? 'descending' : 'ascending') : 'none'}>
        <button className={(numeric ? 'justify-end ' : '') + (active ? 'sorted' : '')}
          onClick={() => update({ orden: key, descendente: active && !order.descendente })}>
          {label}<Icon size={13} />
        </button>
      </th>
    })}
    {details && <th scope="col" aria-label="Detalle" />}
  </tr></thead>
}

function Ticket({ sale, close, canceled, redo, undo }) {
  const [items, setItems] = useState(null)
  const [order, setOrder] = useState({})
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const title = 'Ticket #' + sale.id

  useEffect(() => {
    let stale = false
    call('detalle_venta', sale.id).then(data => {
      if (!stale) setItems(data)
    }).catch(err => {
      if (!stale) setError(mensaje(err))
    })
    return () => { stale = true }
  }, [sale.id])

  const rows = useMemo(() => {
    if (!items || !order.orden) return items
    const key = order.orden
    return [...items].sort((a, b) => {
      const diff = typeof a[key] === 'number' ? a[key] - b[key] : a[key].localeCompare(b[key], 'es')
      return order.descendente ? -diff : diff
    })
  }, [items, order])

  async function submit() {
    if (!confirm || busy || !items) return
    setBusy(true)
    setSaved('')
    setError('')
    try {
      const result = await call('anular_venta', sale.id)
      canceled(sale.id, result?.token)
    } catch (err) {
      setError(mensaje(err))
    } finally {
      setBusy(false)
    }
  }

  return <Modal drawer className="history-ticket" title={title} onClose={close} busy={busy}>
    <header className="form-head">
      <div className="flex items-center gap-3"><h2>{title}</h2><Status sale={sale} /></div>
      <CloseButton close={close} disabled={busy} />
    </header>
    <div className="history-receipt">
      <div className="history-metadata">
        <span>Fecha y hora<strong>{dateTime(sale.fecha_hora)}</strong></span>
        <span>Medio de pago<strong>{sale.medio_pago}</strong></span>
        <span>Operador<strong>{sale.operador_nombre || 'General'}</strong></span>
        <span>Unidades<strong>{sale.cantidad}</strong></span>
      </div>
      {sale.cliente_nombre && <p>Cliente · {sale.cliente_nombre}</p>}
      {sale.anulada_en && <p className="secondary-text">Anulación registrada el {dateTime(sale.anulada_en)}</p>}
      {rows ? <>
        <div className="history-items">
          <table aria-label="Ítems del ticket">
            <colgroup><col /><col /><col /><col /><col /></colgroup>
            <Headers columns={itemColumns} order={order} update={setOrder} />
            <tbody>{rows.map(item => <tr key={item.codigo}>
              <td>{item.codigo}</td>
              <td>{item.producto}</td>
              <td className="numeric">{item.cantidad}</td>
              <td className="numeric">{moneda(item.precio_unitario)}</td>
              <td className="numeric">{moneda(item.total)}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <dl className="history-totals">
          <div><dt>Subtotal</dt><dd>{moneda(sale.total + sale.descuento - sale.ajuste_pago)}</dd></div>
          <div><dt>Descuento</dt><dd>{sale.descuento > 0 && '− '}{moneda(sale.descuento)}</dd></div>
          {!!sale.ajuste_pago && <div><dt>Ajuste por medio de pago</dt><dd>{moneda(sale.ajuste_pago)}</dd></div>}
          {sale.medio_pago==='Pago mixto' && Object.entries(JSON.parse(sale.pagos)).map(([m,n])=><div key={m}><dt>{m}</dt><dd>{moneda(n)}</dd></div>)}
          <div className="history-sum"><dt>{sale.anulada ? 'Total anulado' : 'Total'}</dt><dd>{moneda(sale.total)}</dd></div>
          {sale.recibido != null && <>
            <div><dt>Recibido</dt><dd>{moneda(sale.recibido)}</dd></div>
            <div><dt>Vuelto</dt><dd>{moneda(sale.vuelto)}</dd></div>
          </>}
        </dl>
      </> : !error && <div className="history-wait"><LoaderCircle className="animate-spin" />Cargando ticket…</div>}
    </div>
    <footer className="form-footer">
      {saved && <p className="history-saved disponible" role="status">{saved}</p>}
      {confirm && <div className="history-warning agotado" role="alert">
        <TriangleAlert size={19} />
        <div><strong>¿Anular el ticket #{sale.id} por {moneda(sale.total)}?</strong>
          <p>Se devolverá el stock. Podés revertir esta acción durante unos segundos desde el aviso.</p></div>
      </div>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="history-ticket-actions">
        {confirm ? <>
          <button key="back" autoFocus className="btn" disabled={busy} onClick={() => { setConfirm(false); setError('') }}>Volver</button>
          <button key="confirm" className="btn danger history-confirm" disabled={busy} onClick={submit}>
            {busy ? 'Anulando…' : 'Confirmar anulación'}</button>
        </> : <>
          {items && <button type="button" className="btn history-redo" disabled={busy || !redo}
            onClick={() => { redo({ venta: sale, items }); close() }} title="Cargar los productos en Caja para corregir la venta">
            <RotateCcw size={16} />Rehacer en Caja</button>}
          {!sale.anulada && <button key="cancel" className="btn history-cancel agotado" disabled={busy || !items}
            onClick={() => { setConfirm(true); setSaved(''); setError('') }}><Ban size={16} />Anular venta</button>}
          <ReceiptActions source="history" id={sale.id} disabled={busy || !items} onBusy={setBusy}
            notify={(text, bad) => { setSaved(bad ? '' : text); setError(bad ? text : '') }} />
        </>}
      </div>
    </footer>
  </Modal>
}

function Filters({ filters, payments, operators, search, update, reset }) {
  return <form className="history-filters" onSubmit={e => { e.preventDefault(); update({}) }}>
    {['Desde', 'Hasta'].map(label => {
      const field = label.toLowerCase()
      return <label className="field" key={field}>{label}
        <input className="input-control" name={field} type="date" value={filters[field]} required
          min="0001-01-01" max="9999-12-30" onChange={e => update({ [field]: e.target.value })} />
      </label>
    })}
    <label className="field">Medio de pago
      <select name="pago" className="input-control" value={filters.pago} onChange={e => update({ pago: e.target.value })}>
        {['Todos', ...payments, 'Sin especificar'].map(method => <option key={method}>{method}</option>)}
      </select>
    </label>
    <label className="field">Operador
      <select name="operador_id" className="input-control" value={filters.operador_id ?? 'Todos'}
        onChange={e => update({ operador_id: e.target.value === 'Todos' ? 'Todos' : Number(e.target.value) })}>
        <option value="Todos">Todos los operadores</option>
        {operators.map(op => <option key={op.id} value={op.id}>{op.nombre}</option>)}
      </select>
    </label>
    <label className="field">Ticket
      <span className="input-control">
        <Search size={16} />
        <input ref={search} name="consulta" value={filters.consulta} onChange={e => update({ consulta: e.target.value })}
          autoComplete="off" inputMode="numeric" placeholder="N.º de ticket" />
      </span>
    </label>
    <button className="btn" type="submit" title="Filtrar ventas" aria-label="Filtrar ventas">
      <ListFilter size={16} /><span>Filtrar</span>
    </button>
    <button className="btn square" type="button" title="Restablecer filtros" aria-label="Restablecer filtros"
      onClick={reset}><RotateCcw size={16} /></button>
  </form>
}

export default function HistoryView({ info, active, revision, onChange, notify, search, session, redo, undo }) {
  const defaults = useMemo(() => ({
    desde: info?.hoy?.slice(0, 8) + '01', hasta: info?.hoy, pago: 'Todos', consulta: '', operador_id: 'Todos',
    orden: 'fecha_hora', descendente: true, pagina: 1, limite: 25,
  }), [info?.hoy])
  const [budgets,setBudgets] = useState(false)
  const [changes, setChanges] = useState({})
  const filters = useMemo(() => ({ ...defaults, ...changes }), [defaults, changes])
  const deferredFilters = useDeferredValue(filters)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [sale, setSale] = useState(null)
  const [breakdown, setBreakdown] = useState(false)
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    if (!active || budgets || !defaults.hasta) return
    let stale = false
    setLoading(true)
    const timer = setTimeout(async () => {
      try {
        const result = await call('historial_ventas', deferredFilters)
        if (!stale) {
          setError('')
          setData(result)
        }
      } catch (err) {
        if (!stale) {
          setError(mensaje(err))
          setData(null)
        }
      } finally {
        if (!stale) setLoading(false)
      }
    }, deferredFilters.consulta ? 120 : 0)
    return () => { stale = true; clearTimeout(timer) }
  }, [active, revision, deferredFilters, defaults.hasta, budgets])

  if (!active || !defaults.hasta) return null

  function update(values) {
    setChanges(old => ({ ...old, pagina: 1, ...values }))
  }
  function reset() {
    setChanges({})
  }
  function canceled(id, token) {
    setSale(null)
    onChange()
    if (token && undo) undo('Ticket #' + id + ' anulado. Se devolvieron las unidades al stock.', token)
    else notify('Ticket #' + id + ' anulado. Se devolvieron las unidades al stock.')
  }
  async function exportReport() {
    if (loading || exporting || !data?.cantidad) return
    setExporting(true)
    try {
      const file = await call('exportar_cierre', filters)
      if (file) notify('Cierre de caja guardado en ' + file)
    } catch (err) {
      notify(mensaje(err), true)
    } finally {
      setExporting(false)
    }
  }

  const { cantidad = 0, pagina = 1, paginas = 1, ventas = [], resumen } = data ?? {}
  const first = cantidad ? (pagina - 1) * filters.limite + 1 : 0
  const last = Math.min(pagina * filters.limite, cantidad)

  return <section className="workspace history-view">
    <header className="page-head">
      <div><h1>Historial de ventas</h1><p>Consultá los tickets y la facturación de cada operador.</p></div>
      <div className="quick-views ml-auto"><button aria-pressed={!budgets} onClick={()=>setBudgets(false)}>Ventas</button>
        <button aria-pressed={budgets} onClick={()=>setBudgets(true)}>Presupuestos</button></div>
      {!budgets && session.admin && <button className="btn primary history-export" disabled={loading || exporting || !cantidad}
        onClick={exportReport} title="Guardar el cierre de caja en Excel con todos los tickets filtrados">
        {exporting ? <LoaderCircle className="animate-spin" size={16} /> : <Download size={16} />}Exportar cierre de caja
      </button>}
    </header>
    {budgets ? <Budgets {...{redo,notify,revision}}/> : <>
    <div className="history-stats">
      {stats.map(([key, label, Icon, tone]) => <div className={'stat ' + tone} key={key}>
        <span className="stat-info"><span>{label}</span>
          <strong title={resumen && key === 'facturado' ? moneda(resumen[key]) : undefined}>
            {!resumen ? '—' : key === 'facturado' ? moneda(resumen[key]) : resumen[key].toLocaleString('es-AR')}
          </strong>
        </span>
        <span className="stat-icon"><Icon size={21} /></span>
      </div>)}
    </div>
    <div className="v5-chips">
      {['Hoy','7 días','Este mes','Todos'].map((name,i)=>{
        const start = new Date(info.hoy+'T12:00:00Z')
        start.setUTCDate(start.getUTCDate()-6)
        const desde=[info.hoy,start.toISOString().slice(0,10),defaults.desde,'0001-01-01'][i]
        return <button key={name} aria-pressed={filters.desde===desde && filters.hasta===info.hoy} onClick={()=>update({desde,hasta:info.hoy})}>{name}</button>
      })}
      <button type="button" className="ml-auto flex items-center gap-2" disabled={loading || !cantidad}
        onClick={() => setBreakdown(true)} data-action="operator-totals"><UsersRound size={15} />Totales por operador</button>
    </div>
    {breakdown && <Modal title="Totales por operador" onClose={() => setBreakdown(false)} className="operator-totals">
      <header className="form-head"><h2>Totales por operador</h2><CloseButton close={() => setBreakdown(false)} /></header>
      <div className="form-body">
        <p className="secondary-text">Ventas de todas las páginas con los filtros actuales. Elegí un perfil para ver sus tickets.</p>
        {resumen?.por_operador.map(row => <button key={row.operador_id} className="operator-total"
          onClick={() => { update({ operador_id: row.operador_id }); setBreakdown(false) }}>
          <div className="min-w-0 text-left"><strong className="truncate block">
            {session.operadores.find(o => o.id === row.operador_id)?.nombre || row.operador_nombre}</strong>
            <small>{row.confirmadas} {row.confirmadas === 1 ? 'confirmada' : 'confirmadas'} · {row.anuladas} {row.anuladas === 1 ? 'anulada' : 'anuladas'}</small></div>
          <b>{moneda(row.facturado)}</b><ChevronRight size={16} />
        </button>)}
      </div>
      <footer className="form-footer flex justify-between gap-2"><span>Total facturado</span><strong>{moneda(resumen?.facturado || 0)}</strong></footer>
    </Modal>}
    <div className="panel history-list">
      <Filters filters={filters} payments={[...info.pagos,'Pago mixto','Cuenta corriente']}
        operators={session?.operadores || []}
        search={search} update={update} reset={reset} />
      <div className="table-scroll" key={JSON.stringify(filters)} aria-busy={loading}>
        <table className="history-table" aria-label="Ventas registradas">
          <colgroup><col /><col /><col /><col /><col /><col /><col /><col /></colgroup>
          <Headers columns={salesColumns} order={filters} update={update} details />
          <tbody>{ventas.map(v => <tr key={v.id} onClick={() => { if (!loading) setSale(v) }}>
            <td><button aria-label={'Ver ticket #' + v.id} disabled={loading}>
              <ReceiptText size={16} />#{v.id}</button></td>
            <td><time dateTime={v.fecha_hora}>{dateTime(v.fecha_hora)}</time></td>
            <td>{v.medio_pago}</td>
            <td className="history-operator" title={v.operador_nombre || 'General'}>{v.operador_nombre || 'General'}</td>
            <td className="numeric">{v.cantidad}</td>
            <td className="numeric font-medium" title={moneda(v.total)}>{moneda(v.total)}</td>
            <td><Status sale={v} /></td>
            <td><ChevronRight size={16} /></td>
          </tr>)}</tbody>
        </table>
        {!ventas.length && <div className="empty">
          {loading ? <><LoaderCircle className="animate-spin" />Cargando ventas…</> :
            error ? <><TriangleAlert /><p role="alert">{error}</p></> : <>
              <span className="empty-icon"><ReceiptText size={26} /></span><h3>Sin ventas para estos filtros</h3>
            </>}
          {!loading && <button className="btn primary" onClick={reset}>Restablecer filtros</button>}
        </div>}
      </div>
      <footer className="pagination">
        <span>{first}–{last} de {cantidad} {cantidad === 1 ? 'ticket' : 'tickets'}</span>
        <div className="flex items-center gap-2">
          <span className="mr-1">Filas por página</span>
          <Dropdown compact label="Filas por página" value={String(filters.limite)}
            options={['10', '25', '50', '100'].map(n => [n, n])} onChange={n => update({ limite: Number(n) })} />
          <span className="page-count">{pagina} de {paginas}</span>
          <button className="btn square" aria-label="Página anterior" disabled={loading || pagina <= 1}
            onClick={() => update({ pagina: pagina - 1 })}><ChevronLeft size={16} /></button>
          <button className="btn square" aria-label="Página siguiente" disabled={loading || pagina >= paginas}
            onClick={() => update({ pagina: pagina + 1 })}><ChevronRight size={16} /></button>
        </div>
      </footer>
    </div>
    {sale && <Ticket sale={sale} close={() => setSale(null)} canceled={canceled} redo={redo} undo={undo} />}
    </>}
  </section>
}
