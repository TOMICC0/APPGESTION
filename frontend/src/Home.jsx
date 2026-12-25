import { animate } from 'framer-motion'
import { useEffect, useState } from 'react'
import {
  ArrowRight, Banknote, CalendarDays, ChartNoAxesCombined, ChevronRight,
  CircleCheck, LoaderCircle, PackageOpen, ReceiptText, ShoppingCart, TriangleAlert,
} from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import './home.css'

const corto = new Intl.NumberFormat('es-AR', { notation: 'compact', maximumFractionDigits: 1 })
const entero = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 })
const fechaLarga = new Intl.DateTimeFormat('es-AR', { weekday: 'long', day: 'numeric', month: 'long' })
const diaCorto = new Intl.DateTimeFormat('es-AR', { weekday: 'short' })
const fechaLocal = iso => new Date(iso + 'T12:00:00')

function Counter({value, format}) {
  const [n,setN] = useState(0)
  useEffect(()=>{
    const control = animate(n,value,{duration:.35,onUpdate:setN,ease:'easeOut'})
    return ()=>control.stop()
  },[value])
  return format(n)
}

function VentasSemana({ profit, dias, tickets, historial }) {
  const max = Math.max(...dias.map(([, total]) => total))
  const escala = 10 ** Math.floor(Math.log10(max || 1))
  const techo = Math.ceil((max || 1) / escala) * escala
  const total = dias.reduce((sum, [, valor]) => sum + valor, 0)
  return <section className="panel week-panel">
    <header className="panel-title">
      <div><h2>Ventas de los últimos 7 días</h2><p>Facturación de ventas confirmadas</p></div>
      <button className="link-action" onClick={historial}>Historial <ArrowRight size={15} /></button>
    </header>
    {max > 0 ? <div className="weekly-chart" aria-label={'Facturación semanal ' + moneda(total)}>
      <div className="scale">
        {[1, .75, .5, .25, 0].map(fraccion =>
          <div key={fraccion}><span>$ {corto.format(techo * fraccion)}</span></div>)}
      </div>
      <div className="columns">
        {dias.map(([iso, valor], i) => {
          const date = fechaLocal(iso)
          const label = fechaLarga.format(date) + ' · ' + moneda(valor) + ' · ' + (tickets[iso] || 0) + ' tickets · Ganancia estimada ' + moneda(profit[iso]||0)
          return <div key={iso} className="column"  aria-label={label} tabIndex={0}>
            {valor > 0 && <div className={'bar' + (i === 6 ? ' today' : '')} style={{ height: valor / techo * 100 + '%' }}>
              {valor > 0 && <span className="bar-value">{valor >= 100000 ? corto.format(valor) : entero.format(valor)}</span>}
            </div>}
            <span className="day-label">{i === 6 ? 'Hoy' : diaCorto.format(date).replace('.', '') + ' ' + date.getDate()}</span>
            <span className="chart-tip">{label}</span>
          </div>
        })}
      </div>
    </div> : <div className="home-empty"><ChartNoAxesCombined size={26} />
      <span>Sin ventas confirmadas en los últimos 7 días.</span></div>}
  </section>
}

function MasVendidos({ productos, caja }) {
  return <section className="panel ranking">
    <header className="panel-title">
      <div><h2>Más vendidos</h2><p>Los 5 productos con más unidades del mes</p></div>
    </header>
    {productos.length ? <ol>
      {productos.map((p, i) => <li key={p.codigo}>
        <span className="rank">{i + 1}</span>
        <span className="truncate" title={p.producto + ' · ' + p.codigo}>{p.producto}</span>
        <b>{entero.format(p.cantidad)} <span>ud.</span></b><strong>{moneda(p.facturado)}</strong>
        <i style={{width:p.cantidad/productos[0].cantidad*100+'%'}} />
      </li>)}
    </ol> : <div className="home-empty"><PackageOpen size={25} />Sin ventas este mes.<button className="btn primary" onClick={caja}>Abrir caja</button></div>}
  </section>
}

function Criticos({ productos, alertas, replenish }) {
  return <section className="panel critical">
    <header className="panel-title">
      <div><h2>Productos para reponer</h2><p>Existencias iguales o inferiores al mínimo</p></div>
      <button className="link-action" onClick={() => alertas()}>Ver en inventario <ArrowRight size={15} /></button>
    </header>
    {productos.length ? <div className="critical-list">
      <table>
        <thead><tr><th>Producto</th><th>Código</th><th>Stock actual</th><th>Mínimo</th><th>Estado</th><th /></tr></thead>
        <tbody>{productos.map(p => <tr key={p.codigo} onClick={() => alertas(p.codigo)}>
          <td><button title={p.producto} className="truncate">{p.producto}</button></td>
          <td>{p.codigo}</td><td>{p.stock_actual}</td><td>{p.stock_minimo}</td>
          <td>{p.stock_actual === 0 ? <span className="status agotado"><i />Sin stock</span>
            : <span className="status bajo"><i />Stock bajo</span>}</td>
          <td><button className="link-action" onClick={e=>{e.stopPropagation();replenish(p)}}>+ Reponer</button></td>
        </tr>)}</tbody>
      </table>
    </div> : <div className="home-empty"><CircleCheck size={24} className="text-emerald-400" />
      Todos los productos activos están por encima del mínimo.</div>}
  </section>
}

export default function Home({ revision, navigate, alertas, onChange, replenish }) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    call('inicio').then(result => {
      if (live) { setDatos(result); setError('') }
    }).catch(err => { if (live) setError(mensaje(err)) })
    return () => { live = false }
  }, [revision])
  if (error) return <div className="empty"><TriangleAlert />{error}<button className="btn" onClick={onChange}>Reintentar</button></div>
  if (!datos) return <div className="skeleton" />
  const cards = [
    ['Facturado hoy', moneda(datos.hoy), 'Ventas confirmadas', Banknote, 'disponible'],
    ['Ventas del mes', entero.format(datos.ventas_mes), 'Tickets confirmados', ReceiptText, 'todos'],
    ['Ganancia estimada', moneda(datos.ganancia), 'Mes · tickets con costo', ChartNoAxesCombined, 'disponible'],
    ['Stock bajo', entero.format(datos.criticos.length), 'Incluye productos sin stock', TriangleAlert, 'bajo'],
  ]
  const fecha = fechaLarga.format(fechaLocal(datos.dias.at(-1)[0]))
  return <section className="workspace home">
    <header className="page-head">
      <div><h1>Inicio</h1><p><CalendarDays size={14} />{fecha.charAt(0).toUpperCase() + fecha.slice(1)}</p></div>
      <button className="btn primary" onClick={() => navigate('Caja Rápida')}><ShoppingCart size={17} />Ir a caja</button>
    </header>
    <div className="grid grid-cols-4 gap-3.5 stats">
      {cards.map(([label, value, hint, Icon, tone], i) => {
        const Tag = i === 3 ? 'button' : 'div'
        return <Tag className={'stat ' + tone} key={label} onClick={i === 3 ? () => alertas() : undefined}>
          <span className="home-stat-title">{label}<span className="stat-icon"><Icon size={17} /></span></span>
          <strong className={value.length > 15 ? 'long-value' : ''} title={value} style={{color:i===3 && datos.criticos.length?'var(--tone)':undefined}}><Counter value={[datos.hoy,datos.ventas_mes,datos.ganancia,datos.criticos.length][i]} format={i===0||i===2?moneda:entero.format} /></strong>
          <small>{hint}</small>
        </Tag>
      })}
    </div>
    <div className="capital-strip panel">
      <span>Capital invertido en stock <b>{moneda(datos.capital)}</b></span>
      <span>Ganancia potencial <b>{moneda(datos.potencial)}</b></span>
    </div>
    <div className="home-details">
      <VentasSemana profit={datos.ganancias} tickets={datos.tickets} dias={datos.dias} historial={() => navigate('Historial')} />
      <MasVendidos caja={()=>navigate('Caja Rápida')} productos={datos.top} />
    </div>
    <Criticos replenish={replenish} productos={datos.criticos} alertas={alertas} />
  </section>
}
