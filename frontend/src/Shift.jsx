import { useEffect, useState } from 'react'
import { Printer, Wallet } from 'lucide-react'
import { Modal, CloseButton } from './Controls'
import { useTheme } from './Theme'
import { printPage, Document, stamp } from './Print'
import { call, mensaje, moneda } from './bridge'

function balance(value) {
  if(!Number.isFinite(value)) return '—'
  return Math.abs(value)<.005 ? 'Cuadra exacto' : (value>0?'Sobran ':'Faltan ')+moneda(Math.abs(value))
}

function Summary({ shift }) {
  return <>
    <p>Turno #{shift.id} · {stamp(shift.fecha_apertura)} {shift.fecha_cierre && ' → '+stamp(shift.fecha_cierre)}</p>
    <div>
      <div className="pro-line">Fondo inicial<strong>{moneda(shift.monto_inicial)}</strong></div>
      {Object.entries(shift.totales).map(([m,n])=><div className="pro-line" key={m}>Neto · {m}<b>{moneda(n)}</b></div>)}
      <div className="pro-summary">Efectivo esperado<strong>{moneda(shift.efectivo_esperado)}</strong></div>
      {shift.fecha_cierre && <><div className="pro-line">Contado <b>{moneda(shift.efectivo_real)}</b></div>
        <div className="pro-line">{balance(shift.diferencia)}<span>{shift.notas}</span></div></>}
    </div>
  </>
}

function Entries({ shift }) {
  return <div>{shift.movimientos.map(r=><div className="pro-line" key={r.id}>
    <span>{r.motivo}{r.venta_id?' #'+r.venta_id:''} · {r.medio}<small>{stamp(r.fecha_hora)} · {r.operador}</small></span>
    <strong>{moneda(r.monto)}</strong>
  </div>)}</div>
}

export default function Shift({ session, close, notify, onChange }) {
  const {design}=useTheme()
  const [data,setData]=useState(null)
  const [id,setId]=useState('')
  const [action,setAction]=useState('')
  const [amount,setAmount]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [refresh,setRefresh]=useState(0)
  const shift=data?.turno
  const closed=!!shift?.fecha_cierre
  useEffect(()=>{
    let live=true
    call('estado_caja',Number(id)||null).then(r=>{
      if(live) {setData(r);setAction(r.turno?'':'abrir');setAmount('')}
    }).catch(e=>setError(mensaje(e)))
    return ()=>{live=false}
  },[id,refresh])
  const print=()=>printPage(<Document design={design} title={closed?'Cierre Z':'Arqueo parcial X'}>
    <Summary shift={shift}/><Entries shift={shift}/>
  </Document>).catch(e=>setError(mensaje(e)))
  async function exportSheet() {
    setBusy(true)
    setError('')
    try {
      const file=await call('exportar_arqueo',shift.id)
      if(file)notify('Arqueo guardado en '+file)
    } catch(err){setError(mensaje(err))} finally {setBusy(false)}
  }
  async function save(e) {
    e.preventDefault()
    if(!action || busy)return
    const note = new FormData(e.currentTarget).get('nota')||''
    setBusy(true)
    setError('')
    try {
      const number=await call('operar_caja',action,amount,note,shift?.id||null)
      setData(null)
      setId(action==='cerrar'?String(number):'')
      setRefresh(x=>x+1)
      onChange()
      notify(action==='cerrar'?'Caja cerrada.':'Caja actualizada.')
    } catch(err){setError(mensaje(err))} finally {setBusy(false)}
  }
  const actions = {ingreso:'Ingreso',egreso:'Egreso',cerrar:'Cerrar caja'}
  return <Modal drawer className="shift-drawer" title="Arqueo de caja" onClose={close} busy={busy}>
    <form onSubmit={save}>
      <header className="form-head"><h2 className="flex items-center gap-2"><Wallet size={18}/>Arqueo de caja</h2><CloseButton close={close} disabled={busy}/></header>
      <div className="form-body">
        {data && <>
          <select className="input-control" aria-label="Turno" value={id} disabled={busy} onChange={e=>{setId(e.target.value);setData(null);setError('')}}>
            <option value="">Caja actual</option>
            {data.cierres.map(c=><option key={c.id} value={c.id}>Cierre #{c.id} · {stamp(c.fecha_cierre)}</option>)}
          </select>
          {shift ? <><Summary shift={shift}/>
            <div className="flex gap-2"><button type="button" className="btn grow" onClick={print}><Printer size={16}/>{closed?'Imprimir cierre Z':'Imprimir parcial X'} / PDF</button>
            {session.admin && <button type="button" className="btn" disabled={busy} onClick={exportSheet}>Exportar Excel</button>}</div>
            {!closed && <div className="quick-views">{Object.entries(actions).map(([key,name])=>
              <button key={key} type="button" disabled={busy} aria-pressed={action===key}
                onClick={()=>{setAction(action===key?'':key);setAmount('');setError('')}}>{name}</button>)}</div>}
          </> : <><h2>Apertura de caja</h2><p className="field-note">La caja se comparte entre operadores. Se computan los movimientos a partir de la apertura.</p></>}
          {action && <div key={action} className="grid gap-3">
            <label className="field">{action==='abrir'?'Monto inicial':action==='cerrar'?'Efectivo contado':'Monto en efectivo'}
              <input className="input-control" inputMode="decimal" placeholder="0,00" required disabled={busy} value={amount} onChange={e=>setAmount(e.target.value)}/></label>
            {action!=='abrir' && <input className="input-control" name="nota" placeholder={action==='cerrar'?'Notas del cierre':'Motivo del movimiento'} required={action!=='cerrar'} maxLength={300}/>}
            {action==='cerrar' && amount && <strong>{balance(Number(amount.replace(',','.'))-shift.efectivo_esperado)}</strong>}
            <button className="btn primary" disabled={busy}>{action==='abrir'?'Abrir caja':action==='cerrar'?'Confirmar cierre':'Registrar '+action}</button>
          </div>}
          {!closed && <p className="field-note">Entregas de clientes de hoy, todos los medios · {moneda(data.entregas)}</p>}
          {shift && <><h3>Movimientos del turno</h3><Entries shift={shift}/></>}
        </>}
      </div>
      {error && <div className="form-footer form-error">{error}</div>}
    </form>
  </Modal>
}
