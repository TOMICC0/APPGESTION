import { useEffect, useMemo, useDeferredValue, useState } from 'react'
import { Printer, ShoppingCart, Search } from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { printPage, Document, stamp } from './Print'
import { useTheme } from './Theme'

export default function Budgets({ redo, notify, revision }) {
  const {design} = useTheme()
  const [rows,setRows] = useState([])
  const [search,setSearch] = useState('')
  const term = useDeferredValue(search.trim().toLowerCase())
  const filtered = useMemo(()=>rows.filter(p=>
    [p.id,p.cliente_nombre || 'Consumidor Final',...p.items.map(i=>i.producto)].join(' ').toLowerCase().includes(term)),[rows,term])
  useEffect(()=>{
    let live=true
    call('presupuestos').then(r=>{if(live)setRows(r)}).catch(err=>notify(mensaje(err),true))
    return ()=>{live=false}
  },[revision])
  function print(p) {
    printPage(<Document design={design} title={'Presupuesto #'+p.id}>
      <p>{stamp(p.fecha_hora)} · {p.cliente_nombre||'Consumidor Final'}</p>
      <table><thead><tr><th>Código</th><th>Producto</th><th>Unidades</th><th>Precio</th><th>Importe</th></tr></thead>
        <tbody>{p.items.map(i=><tr key={i.codigo}><td>{i.codigo}</td><td>{i.producto}</td><td>{i.cantidad}</td>
          <td>{moneda(i.precio_unitario)}</td><td>{moneda(i.total)}</td></tr>)}</tbody></table>
      <p>Descuento {moneda(p.descuento)}</p><h2>Total {moneda(p.total)}</h2>
      <p>Presupuesto sin reserva de stock ni ajustes por medio de pago.</p>
    </Document>).catch(e=>notify(mensaje(e),true))
  }
  return <section className="panel commerce-table">
    <div className="toolbar"><div className="search"><Search size={16}/><input value={search} onChange={e=>setSearch(e.target.value)}
      placeholder="Número, cliente o producto…"/></div><span className="field-note">Al convertir se revisan precios y stock vigentes.</span></div>
    <div className="table-scroll">
      <table><thead><tr><th>Presupuesto</th><th>Cliente y productos</th><th>Total</th><th>Acciones</th></tr></thead>
      <tbody>{filtered.map(p=><tr key={p.id}>
        <td>#{p.id}<small>{stamp(p.fecha_hora)}</small></td>
        <td>{p.cliente_nombre || 'Consumidor Final'}<small>{p.items.map(i=>i.cantidad+' × '+i.producto).join(', ')}</small></td>
        <td>{moneda(p.total)}</td>
        <td><div className="flex gap-2 items-center"><button className="icon-button" title="Imprimir o guardar PDF" onClick={()=>print(p)}><Printer size={16}/></button>
          {p.venta_id ? <span className="status disponible">Ticket #{p.venta_id}</span> :
            <button className="btn" onClick={()=>redo({venta:{...p,presupuesto_id:p.id},items:p.items})}><ShoppingCart size={14}/>Convertir en venta</button>}</div></td>
      </tr>)}</tbody></table>
      {!filtered.length && <div className="empty">Sin presupuestos. Podés crearlos desde Caja Rápida.</div>}
    </div>
  </section>
}
