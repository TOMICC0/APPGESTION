import { useState } from 'react'
import { Star, ReceiptText, Volume2, Percent, Check } from 'lucide-react'
import { ReceiptActions } from './Receipts'
import { call, mensaje, moneda } from './bridge'

let audio
export function beep(error = false) {
  try {
    audio ??= new AudioContext()
    const oscillator = audio.createOscillator()
    const volume = audio.createGain()
    const t = audio.currentTime
    oscillator.frequency.value = error ? 220 : 920
    volume.gain.setValueAtTime(.055, t)
    volume.gain.exponentialRampToValueAtTime(.0001, t + (error ? .22 : .09))
    oscillator.connect(volume).connect(audio.destination)
    oscillator.start()
    oscillator.stop(t + .23)
  } catch { /* El escáner sigue disponible aunque el equipo no tenga audio. */ }
}

export function EmptyTicket({ data, add, notify, busy }) {
  const [latest, setLatest] = useState(false)
  const favorites = data?.productos.filter(p=>p.favorito) || []
  return <div className="p-4">
    <div className="quick-views">
      <button aria-pressed={!latest} onClick={()=>setLatest(false)}><Star size={14}/>Favoritos</button>
      <button aria-pressed={latest} onClick={()=>setLatest(true)}><ReceiptText size={14}/>Últimas 3 ventas</button>
    </div>
    {latest ? data?.recientes.length ? data.recientes.map(v=><div className="pro-line" key={v.id}>
      <span>#{v.id} · {v.fecha_hora.slice(11,16)}</span><strong>{moneda(v.total)}</strong>
      <ReceiptActions source="history" id={v.id} disabled={busy} notify={notify}/>
    </div>) : <p className="field-note py-5">Todavía no hay ventas.</p> :
      favorites.length ? <div className="fav-grid">{favorites.map(p=><button key={p.codigo} disabled={!p.stock_actual || busy} onClick={()=>add(p)}>
        <strong className="truncate">{p.producto}</strong>
        <span>{moneda(p.precio_venta)} · {p.stock_actual} ud.</span>
      </button>)}</div> :
      <div className="pos-empty py-6"><Star size={21}/><strong>El ticket está vacío</strong>
        Marcá la estrella junto a un producto para tenerlo a mano.</div>}
  </div>
}

export function Split({ value, change, methods, rates, quote, busy }) {
  const select = (key, label) => <label className="field">{label}
    <select className="input-control" value={value[key]} disabled={busy} onChange={e=>change({...value,[key]:e.target.value})}>
      {methods.map(m=><option key={m} value={m}>{m}{rates[m] ? ' '+(rates[m]>0?'+':'')+rates[m]+'%' : ''}</option>)}
    </select></label>
  return <div className="split-payment">
    {select('primero','Primer medio')}
    <label className="field">Importe recibido
      <input className="input-control" aria-label="Importe del primer pago" inputMode="decimal" disabled={busy}
        value={value.monto} onChange={e=>change({...value,monto:e.target.value})} placeholder="0,00"/></label>
    {select('segundo','Segundo medio')}
    <div className="field">Saldo<strong className="input-control">{quote?.pagos ? moneda(quote.pagos[value.segundo]) : '—'}</strong></div>
  </div>
}

export function PosSettings({ info, configure, notify }) {
  const [config,setConfig] = useState(info.caja)
  const [chips, setChips] = useState(config.chips.join(' · '))
  const [busy,setBusy] = useState(false)
  async function save(e) {
    e.preventDefault()
    setBusy(true)
    try {
      const datos = { ...config, chips: chips.split(/[·;%\s]+/).filter(Boolean) }
      const caja = await call('guardar_opciones_caja', datos)
      configure({...info,caja})
      setConfig(caja)
      setChips(caja.chips.join(' · '))
      notify('Preferencias de caja guardadas.')
    } catch (err) { notify(mensaje(err),true) } finally { setBusy(false) }
  }
  return <form onSubmit={save} className="panel pro-settings">
    <h2><Percent size={17}/>Descuentos y medios de pago</h2>
    <label className="field">Descuentos rápidos (%)
      <input className="input-control" value={chips} onChange={e=>setChips(e.target.value)}/></label>
    <p className="field-note">Separá hasta ocho porcentajes con espacios. Para decimales usá coma.</p>
    <div className="form-grid">{info.pagos.map(m=><label key={m} className="field">{m} (%)
      <input className="input-control" value={config.ajustes[m]} required
        onChange={e=>setConfig({...config,ajustes:{...config.ajustes,[m]:e.target.value}})}/></label>)}</div>
    <p className="field-note">Usá valores negativos para descuentos y positivos para recargos. En un cobro mixto, cada ajuste se aplica a su parte.</p>
    <label className="flex items-center gap-2"><Volume2 size={16}/>Sonido al agregar o superar el stock
      <input type="checkbox" checked={config.sonido} onChange={e=>setConfig({...config,sonido:e.target.checked})}/></label>
    <button className="btn primary self-start" disabled={busy}><Check size={16}/>Guardar preferencias</button>
  </form>
}
