import { useEffect, useState, useDeferredValue, useMemo } from 'react'
import { Plus, Search, UsersRound, Pencil, Wallet, MessageCircle } from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { Modal, CloseButton } from './Controls'
import { useTheme } from './Theme'
import { stamp } from './Print'

function Customer({ id, close, info, onChange, notify }) {
  const {design} = useTheme()
  const [record,setRecord] = useState(null)
  const [mode,setMode] = useState(id?'account':'edit')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [copied,setCopied] = useState(false)
  const client = record?.cliente
  useEffect(()=>{
    if(!id) return
    let live=true
    call('ficha_cliente',id).then(r=>{if(live)setRecord(r)}).catch(e=>setError(mensaje(e)))
    return ()=>{live=false}
  },[id])
  async function save(e) {
    e.preventDefault()
    if(busy)return
    setBusy(true)
    setError('')
    const data=Object.fromEntries(new FormData(e.currentTarget))
    try {
      if(mode==='payment') await call('registrar_entrega',id,data.importe,data.medio)
      else await call('guardar_cliente',{...data,id})
      onChange()
      close()
      notify(mode==='payment'?'Entrega registrada en caja.':'Cliente guardado.')
    } catch(err){setError(mensaje(err))}finally{setBusy(false)}
  }
  async function copy() {
    const text = [design.comercio, 'Hola, '+client.nombre+'. Este es tu resumen de cuenta:',
      ...record.movimientos.slice(0,10).map(r=>stamp(r.fecha_hora)+' · '+r.motivo+(r.venta_id?' #'+r.venta_id:'')+' · '+moneda(r.monto)),
      'Saldo pendiente: '+moneda(client.saldo_deudor)].join('\n')
    try {await navigator.clipboard.writeText(text);setCopied(true)}catch{setError('No se pudo copiar el mensaje.')}
  }
  const title = !id ? 'Nuevo cliente' : mode==='edit' ? 'Editar cliente' : mode==='payment' ? 'Registrar pago / entrega' : 'Cuenta corriente'
  return <Modal title={title} drawer className="customer-drawer" onClose={close} busy={busy}>
    <form onSubmit={save}>
      <header className="form-head"><h2>{title}</h2><CloseButton close={close} disabled={busy}/></header>
      <div className="form-body">
        {client && <><div><h2>{client.nombre}</h2><p className="field-note">{[client.telefono,client.documento,client.direccion].filter(Boolean).join(' · ')}</p></div>
          <div className="pro-summary">Saldo pendiente<strong>{moneda(client.saldo_deudor)}</strong></div></>}
        {mode==='edit' && [['nombre','Nombre'],['telefono','Teléfono'],['documento','Documento / CUIT'],['direccion','Dirección'],['notas','Notas']].map(([key,label])=>
          <label className="field" key={key}>{label}<input className="input-control" name={key} required={key==='nombre'} maxLength={500} defaultValue={client?.[key]}/></label>)}
        {mode==='payment' && <>
          <label className="field">Importe a recibir<input className="input-control" name="importe" required inputMode="decimal" defaultValue={client.saldo_deudor}/></label>
          <label className="field">Medio de pago<select className="input-control" name="medio">{info.pagos.map(m=><option key={m}>{m}</option>)}</select></label>
          <p className="field-note">La entrega reduce la deuda. Solo el efectivo suma al efectivo esperado del turno abierto.</p>
        </>}
        {mode==='account' && record && <>
          {client.notas && <p>{client.notas}</p>}
          <div className="flex gap-2">
            <button type="button" className="btn" onClick={()=>setMode('edit')}><Pencil size={15}/>Editar</button>
            <button type="button" className="btn" onClick={copy} title="Copiar mensaje para WhatsApp"><MessageCircle size={15}/>{copied?'Resumen copiado':'Resumen para WhatsApp'}</button>
          </div>
          <button type="button" className="btn primary" disabled={!client.saldo_deudor} onClick={()=>setMode('payment')}><Wallet size={16}/>Registrar pago / entrega</button>
          <h3>Movimientos de cuenta</h3>
          <div>{record.movimientos.map(r=><div className="pro-line" key={r.id}><span>{r.motivo} {r.venta_id && '#'+r.venta_id}<small>{stamp(r.fecha_hora)}</small></span><b>{moneda(r.monto)}</b></div>)}
            {!record.movimientos.length && <p className="field-note">Sin movimientos de crédito.</p>}</div>
          <h3>Compras</h3>
          <div>{record.ventas.map(v=><div className="pro-line" key={v.id}><span>#{v.id} · {v.anulada?'Anulada':v.medio_pago}<small>{stamp(v.fecha_hora)}</small></span><b>{moneda(v.total)}</b></div>)}
            {!record.ventas.length && <p className="field-note">Todavía no hay compras.</p>}</div>
        </>}
        {error && <p className="form-error">{error}</p>}
      </div>
      {mode!=='account' && <footer className="form-footer flex justify-end gap-3">
        <button type="button" className="btn" disabled={busy} onClick={()=>{if(!id)return close();setError('');setMode('account')}}>Cancelar</button>
        <button className="btn primary" disabled={busy}>{mode==='edit'?'Guardar cliente':'Confirmar entrega'}</button>
      </footer>}
    </form>
  </Modal>
}

export default function Customers({ initialDebt, ...props }) {
  const [rows,setRows]=useState([])
  const [debt,setDebt]=useState(initialDebt)
  const [query,setQuery]=useState('')
  const [selected,setSelected]=useState(null)
  const term=useDeferredValue(query.trim().toLowerCase())
  useEffect(()=>{
    let live=true
    call('listar_clientes').then(r=>{if(live)setRows(r)}).catch(e=>props.notify(mensaje(e),true))
    return ()=>{live=false}
  },[props.revision])
  const filtered=useMemo(()=>rows.filter(c=>(!debt || c.saldo_deudor>0) &&
    [c.nombre,c.telefono,c.documento].join(' ').toLowerCase().includes(term)),[rows,debt,term])
  return <section className="workspace">
    <header className="page-head"><div><h1>Clientes</h1><p>Compras, entregas y cuentas corrientes.</p></div>
      <button className="btn primary" onClick={()=>setSelected(0)}><Plus size={17}/>Nuevo cliente</button></header>
    <section className="panel commerce-table">
      <div className="toolbar">
        <div className="search"><Search size={16}/><input placeholder="Nombre, teléfono o documento…" value={query} onChange={e=>setQuery(e.target.value)}/></div>
        <div className="quick-views"><button aria-pressed={!debt} onClick={()=>setDebt(false)}>Todos</button>
          <button aria-pressed={debt} onClick={()=>setDebt(true)}>Saldo pendiente</button></div>
        <strong className="ml-auto">Por cobrar · {moneda(filtered.reduce((s,c)=>s+c.saldo_deudor,0))}</strong>
      </div>
      <div className="table-scroll"><table><thead><tr><th>Cliente</th><th>Teléfono</th><th>Documento</th><th>Saldo</th><th/></tr></thead>
        <tbody>{filtered.map(c=><tr key={c.id} onClick={()=>setSelected(c.id)}>
          <td><strong>{c.nombre}</strong><small>{c.direccion}</small></td><td>{c.telefono||'—'}</td><td>{c.documento||'—'}</td>
          <td><span className={'status '+(c.saldo_deudor?'bajo':'disponible')}>{moneda(c.saldo_deudor)}</span></td>
          <td><button className="link-action">Ver ficha →</button></td></tr>)}</tbody></table>
        {!filtered.length && <div className="empty"><UsersRound/>Sin clientes para esta vista.</div>}
      </div>
    </section>
    {selected!==null && <Customer {...props} id={selected||null} close={()=>setSelected(null)}/>}
  </section>
}
