import { createRoot } from 'react-dom/client'
import { flushSync } from 'react-dom'
import { moneda } from './bridge'

export async function printPage(page) {
  const host = document.createElement('div')
  host.className = 'receipt-print sheet'
  document.body.append(host)
  const root = createRoot(host)
  try {
    flushSync(()=>root.render(page))
    await host.querySelector('img')?.decode()
    window.print()
  } finally {
    root.unmount()
    host.remove()
  }
}

export function Shelf({ rows, brand }) {
  return <div className="shelf">{rows.map(row=><article key={row.codigo}>
    <small>{brand}</small><strong>{row.producto}</strong>
    <b>{moneda(row.precio_venta)}</b><span>{row.codigo}</span>
  </article>)}</div>
}

export function Document({ design, title, children }) {
  return <section className="print-document">
    <header>{design.logo && <img alt="" src={design.logo}/>}<div><h1>{design.comercio}</h1>
      <p>{[design.direccion,design.telefono,design.cuit].filter(Boolean).join(' · ')}</p></div></header>
    <h2>{title}</h2>{children}
  </section>
}

export const stamp = iso => new Date(iso).toLocaleString('es-AR',{dateStyle:'short',timeStyle:'short'})
