import { useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { Copy, Download, Eye, LoaderCircle, MessageCircle, Printer, ReceiptText, SlidersHorizontal } from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { CloseButton, Modal } from './Controls'
import { useTheme } from './Theme'
import './receipts.css'

const formats = [
  ['58', 'Térmico 58 mm', ReceiptText],
  ['80', 'Térmico 80 mm', ReceiptText],
  ['texto', 'WhatsApp / Texto', MessageCircle],
]
const fields = [
  ['logo', 'Logo del comercio'], ['direccion', 'Dirección'], ['telefono', 'Teléfono'], ['cuit', 'CUIT'],
  ['fecha', 'Fecha y hora'], ['numero', 'N.º de ticket'], ['pago', 'Medio de pago'], ['descuento', 'Descuento aplicado'],
]

function localDate(value) {
  if (value instanceof Date) {
    const two = n => String(n).padStart(2, '0')
    return [two(value.getDate()), two(value.getMonth() + 1), value.getFullYear()].join('/') +
      ' · ' + two(value.getHours()) + ':' + two(value.getMinutes())
  }
  const [day, time] = value.split(/[T ]/)
  return [day.split('-').reverse().join('/'), time?.slice(0, 5)].filter(Boolean).join(' · ')
}

// Una única lista de renglones para la vista térmica, la copia, el TXT y la impresión.
// Importes e identificación de la venta provienen de SQLite o de la cotización validada.
export function receiptLines(design, { venta, items }) {
  const lines = []
  const row = (key, label, amount) => lines.push({ key, label, amount })
  const divider = () => row('divider', '──────────────────────')
  row('brand', design.comercio || 'Mi comercio')
  if (design.mostrar_direccion && design.direccion) row('center', design.direccion)
  if (design.mostrar_telefono && design.telefono) row('center', 'Tel. ' + design.telefono)
  if (design.mostrar_cuit && design.cuit) row('center', 'CUIT ' + design.cuit)
  if (venta.cliente_nombre) row('center', venta.cliente_nombre)
  if (venta.anulada) row('notice', 'ANULADO')
  if (venta.borrador) row('notice', 'BORRADOR · SIN COBRAR')
  if (design.mostrar_numero && venta.id) row('number', 'Ticket #' + venta.id)
  if (design.mostrar_fecha && venta.fecha_hora) row('center', localDate(venta.fecha_hora))
  divider()
  for (const item of items) {
    row('item', item.cantidad + ' × ' + item.producto, moneda(item.total))
    row('detail', [item.codigo, moneda(item.precio_unitario) + ' c/u'].filter(Boolean).join(' · '))
  }
  divider()
  if (design.mostrar_descuento && venta.descuento > 0) {
    row('pair', 'Subtotal', moneda(venta.subtotal ?? (venta.total + venta.descuento - (venta.ajuste_pago||0))))
    row('pair', 'Descuento', '−' + moneda(venta.descuento))
  }
  if (venta.ajuste_pago) row('pair','Ajuste por pago',moneda(venta.ajuste_pago))
  row('total', 'TOTAL', moneda(venta.total))
  if (design.mostrar_pago) {
    row('pair', 'Medio de pago', venta.medio_pago)
    if (venta.medio_pago === 'Pago mixto') {
      const pagos = typeof venta.pagos==='string' ? JSON.parse(venta.pagos) : venta.pagos
      for (const [medio,monto] of Object.entries(pagos)) row('pair',medio,moneda(monto))
    }
    if (venta.recibido != null) {
      row('pair', 'Recibido', moneda(venta.recibido))
      row('pair', 'Vuelto', moneda(venta.vuelto))
    }
  }
  if (design.mostrar_pie && design.pie?.trim()) {
    divider()
    row('foot', design.pie.trim())
  }
  return lines
}

function receiptText(lines) {
  return lines.map(({ label, amount }) => amount == null ? label : label + ': ' + amount).join('\n')
}

function Paper({ design, lines }) {
  if (design.formato === 'texto') return <div className="receipt-message">{receiptText(lines)}</div>
  return <article className="receipt-paper" data-width={design.formato} aria-label="Comprobante térmico">
    {design.mostrar_logo && design.logo && <img alt="Logo del comercio" src={design.logo} />}
    {lines.map(({ key, label, amount }, i) => key === 'divider' ? <hr key={i} /> :
      <div className={'receipt-' + key} key={i}><span>{label}</span>
        {amount != null && <span>{amount}</span>}
      </div>)}
  </article>
}

// El área de impresión vive fuera de los diálogos y de los contenedores con scroll.
async function printReceipt(design, lines) {
  const host = document.createElement('div')
  host.className = 'receipt-print'
  document.body.append(host)
  const root = createRoot(host)
  try {
    flushSync(() => root.render(<Paper design={design} lines={lines} />))
    await host.querySelector('img')?.decode()
    window.print()
  } finally {
    root.unmount()
    host.remove()
  }
}

function exampleReceipt() {
  return {
    venta: {
      id: 1284, fecha_hora: new Date(), medio_pago: 'Efectivo',
      descuento: 1115, total: 10035, recibido: 11000, vuelto: 965,
    },
    items: [
      { codigo: 'FER-003', producto: 'Pinza universal', cantidad: 1, precio_unitario: 8250, total: 8250 },
      { codigo: 'FER-008', producto: 'Cinta aisladora', cantidad: 2, precio_unitario: 1450, total: 2900 },
    ],
  }
}

function Option({ name, label }) {
  const { design, update } = useTheme()
  const field = 'mostrar_' + name
  return <button type="button" role="switch" aria-checked={design[field]} className="receipt-option"
    data-field={field} onClick={() => update({ [field]: !design[field] })}>
    {label}<span aria-hidden="true" />
  </button>
}

export function ReceiptEditor() {
  const { design, update } = useTheme()
  const sample = useMemo(exampleReceipt, [])
  const preview = useRef(null)
  function changeFooter(text) {
    update({ pie: text })
    requestAnimationFrame(() => {
      const stage = preview.current
      if (stage) stage.scrollTop = stage.scrollHeight
    })
  }
  return <div className="receipt-editor">
    <section className="panel receipt-controls">
      <header><span className="icon-tile"><SlidersHorizontal size={17} /></span><h2>Contenido del ticket</h2></header>
      <div className="receipt-formats" role="group" aria-label="Formato del comprobante">
        {formats.map(([key, label, Icon]) => <button type="button" key={key} aria-pressed={design.formato === key}
          data-format={key} onClick={() => update({ formato: key })}><Icon size={16} />{label}</button>)}
      </div>
      <div className="receipt-options">
        {fields.map(([name, label]) => <Option key={name} name={name} label={label} />)}
      </div>
      <p className="receipt-help">El logo y los datos de contacto se configuran en Apariencia y Marca. Los campos vacíos se omiten.</p>
      <div className="receipt-foot-editor">
        <Option name="pie" label="Mensaje al pie" />
        <textarea name="pie" aria-label="Mensaje al pie del ticket" maxLength={500} rows={3}
          value={design.pie} disabled={!design.mostrar_pie} placeholder="¡Gracias por su compra!"
          onChange={e => changeFooter(e.target.value)} />
      </div>
    </section>
    <section className="panel receipt-preview">
      <header><span className="icon-tile"><Eye size={17} /></span><h2>Vista previa</h2><span className="receipt-sample">Ejemplo</span></header>
      <div className="receipt-stage" ref={preview}>
        <Paper design={design} lines={receiptLines(design, sample)} />
      </div>
      <p className="receipt-help">{design.formato === 'texto' ? 'WhatsApp y los archivos TXT solo incluyen texto.' :
        'La impresión incluye el logo si está activo. Las copias en texto lo omiten.'}</p>
    </section>
  </div>
}

export function ReceiptActions({ id, draft, disabled, notify, source, onBusy }) {
  const { design } = useTheme()
  const [busy, setBusy] = useState('')
  const [preview, setPreview] = useState(null)
  const [feedback, setFeedback] = useState(null)
  const isDraft = source === 'draft'
  const isCheckout = source === 'checkout'
  const title = isDraft ? 'Borrador de venta' : id ? 'Comprobante #' + id : 'Último comprobante'
  const unavailable = disabled || !!busy || !(isDraft ? draft : id)

  function report(text, error = false) {
    if (preview) setFeedback({ text, error })
    else notify(text, error)
  }

  async function run(action) {
    if (unavailable) return
    setBusy(action)
    onBusy?.(true)
    setFeedback(null)
    try {
      const data = isDraft ? { ...draft, venta: { ...draft.venta, fecha_hora: new Date() } } : null
      const lines = preview ?? receiptLines(design, data ?? await call('datos_comprobante', id))
      if (action === 'preview') setPreview(lines)
      if (action === 'print') await printReceipt(design, lines)
      if (action === 'copy') {
        await navigator.clipboard.writeText(receiptText(lines))
        report('Resumen copiado para WhatsApp.')
      }
      if (action === 'save') {
        const file = await call('guardar_comprobante', id, receiptText(lines) + '\n')
        if (file) report('Comprobante guardado en ' + file)
      }
    } catch (err) {
      report(action === 'copy' && err.name === 'NotAllowedError' ? 'No se pudo acceder al portapapeles.' : mensaje(err), true)
    } finally {
      setBusy('')
      onBusy?.(false)
    }
  }
  function actionButton(key, Icon, label, text = '', extra = '') {
    return <button type="button" className={(text ? 'btn' : 'icon-button') + ' ' + extra}
      disabled={unavailable} data-receipt={key} onClick={() => run(key)} aria-label={label} title={label}>
      {busy === key ? <LoaderCircle className="animate-spin" size={16} /> : <Icon size={16} />}{text}
    </button>
  }
  const close = () => { setPreview(null); setFeedback(null) }
  return <>
    <div className={'receipt-actions receipt-actions-' + source} role="group" aria-label={title}
      data-empty={isCheckout && !id}>
      {actionButton('preview', Eye, 'Ver ' + title.toLowerCase())}
      {actionButton('copy', Copy, 'Copiar ' + title.toLowerCase() + ' para WhatsApp')}
      {actionButton('print', Printer, 'Imprimir ' + title.toLowerCase())}
      {!isDraft && actionButton('save', Download, id ? 'Guardar comprobante #' + id + ' como TXT' : 'Disponible después de la primera venta',
        isCheckout ? id ? 'Guardar comprobante #' + id : 'Guardar último comprobante' : 'Guardar TXT', isCheckout ? 'pos-receipt' : '')}
    </div>
    {preview && <Modal className="receipt-dialog" title={title} busy={!!busy} onClose={close}>
      <header className="form-head"><h2>{title}</h2><CloseButton close={close} disabled={!!busy} /></header>
      <div className="receipt-stage"><Paper design={design} lines={preview} /></div>
      <footer className="form-footer">
        {feedback && <p role="status" className={feedback.error ? 'danger-text' : ''}>{feedback.text}</p>}
        <div className="receipt-actions">
          {!isDraft && actionButton('save', Download, 'Guardar comprobante como TXT', 'Guardar TXT')}
          {actionButton('copy', Copy, 'Copiar para WhatsApp', 'Copiar')}
          {actionButton('print', Printer, 'Imprimir', 'Imprimir', 'primary')}
        </div>
      </footer>
    </Modal>}
  </>
}
