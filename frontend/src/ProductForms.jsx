import { useState } from 'react'
import { Archive, ArrowRight, Check, Minus, Package, Plus, RotateCcw } from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { CloseButton, Modal } from './Controls'

function Field({ label, money, ...props }) {
  return <label className="field">
    <span>{label}{props.required && <span className="text-indigo-300"> *</span>}</span>
    <div className="input-control">
      {money && <span className="text-slate-400">$</span>}
      <input {...props} />
    </div>
  </label>
}

function Footer({ another, busy, close, error, action, danger, disabled = false }) {
  return <footer className="form-footer">
    {error && <div role="alert" className="form-error">{error}</div>}
    <div className="flex justify-end gap-2.5">
      <button type="button" className="btn" disabled={busy} onClick={close}>Cancelar</button>
      {another && <button className="btn" type="submit" value="another" disabled={busy}>Guardar y crear otro</button>}
      <button type="submit" disabled={busy || disabled} className={'btn ' + (danger ? 'danger' : 'primary')}>
        {!danger && <Check size={16} />}{busy ? 'Guardando…' : action}
      </button>
    </div>
  </footer>
}

function ProductForm({ margin, product, categories, close, submit, busy, error }) {
  const [cost,setCost]=useState(String(product?.costo_actual??''))
  const [price,setPrice]=useState(String(product?.precio_venta??''))
  const c=Number(cost.replace(',','.')), p=Number(price.replace(',','.'))
  const suggestion=Number.isFinite(c) && c>=0 ? (c*(1+Number(margin)/100)).toFixed(2) : null
  const editing = !!product
  const title = editing ? 'Editar producto' : 'Nuevo producto'
  function save(e) {
    e.preventDefault()
    const values = Object.fromEntries(new FormData(e.currentTarget))
    const request = editing ? ['editar_producto', product.codigo, values] : ['crear_producto', values]
    const form = e.currentTarget
    values.favorito = !!values.favorito
    const again = e.nativeEvent.submitter?.value==='another'
    submit(request, editing ? 'Producto actualizado' : 'Producto creado', !editing, again ? ()=>{
      form.reset()
      setCost('')
      setPrice('')
      for(const key of ['proveedor','marca','categoria','unidad']) form.elements[key].value = values[key]
      form.elements.codigo.focus()
    }:null)
  }
  return <Modal title={title} drawer onClose={close} busy={busy}>
    <form onSubmit={save}>
      <header className="form-head"><h2>{title}</h2><CloseButton close={close} disabled={busy} /></header>
      <div className="form-body">
        <Field label="Nombre del producto" name="producto" defaultValue={product?.producto} data-initial=""
          autoComplete="off" placeholder="Ej. Martillo carpintero 500 g" required />
        <div className="form-grid">
          <Field label="Código" name="codigo" defaultValue={product?.codigo} placeholder="Ej. FER-001"
            autoComplete="off" readOnly={editing} required />
          <Field label="Categoría" name="categoria" list="categories" defaultValue={product?.categoria}
            placeholder="Elegí o escribí una" autoComplete="off" />
          <datalist id="categories">{categories.map(c => <option key={c} value={c} />)}</datalist>
          <Field label="Marca" name="marca" defaultValue={product?.marca} />
          <Field label="Unidad" name="unidad" defaultValue={product?.unidad} placeholder="Ej. unidad, kg, m" />
        </div>
        <div className="form-grid">
          <Field label="Proveedor" name="proveedor" defaultValue={product?.proveedor} />
          <Field label="Código de barras" name="codigo_barras" defaultValue={product?.codigo_barras}/>
        </div>
        <label className="flex items-center gap-2"><input type="checkbox" name="favorito" defaultChecked={!!product?.favorito}/>Destacar en Favoritos de Caja Rápida</label>
        <h3>Precios y existencias</h3>
        <div className="form-grid">
          <Field label="Costo" name="costo_actual" money inputMode="decimal" value={cost} onChange={e=>setCost(e.target.value)}
            placeholder="0,00" required />
          <Field label="Precio de venta" name="precio_venta" money inputMode="decimal" value={price} onChange={e=>setPrice(e.target.value)}
            placeholder="0,00" required />
          <Field label="Stock mínimo" name="stock_minimo" type="number" min="0" step="1" defaultValue={product?.stock_minimo ?? 5} required />
          <Field label="Stock actual" readOnly value={product?.stock_actual ?? 0} />
        </div>
        <div className="pro-line">
          <button className="link-action" type="button" disabled={!suggestion} onClick={()=>setPrice(suggestion)}>Sugerido {suggestion?moneda(suggestion):'—'}</button>
          <span>Margen real {p>0 && Number.isFinite(c)?((p-c)/p*100).toFixed(1)+'%':'—'}</span>
        </div>
        <p className="field-note">Usá «Ajustar stock» para registrar las entradas y salidas con su motivo.</p>
      </div>
      <Footer another={!editing} {...{ busy, close, error }} action={editing ? 'Guardar cambios' : 'Crear producto'} />
    </form>
  </Modal>
}

function AdjustForm({ product, reasons, close, submit, busy, error }) {
  const [reason, setReason] = useState(reasons[0])
  const [direction, setDirection] = useState(1)
  const [quantity, setQuantity] = useState('1')
  const sign = reason === 'Reposición' ? 1 : reason === 'Rotura' ? -1 : direction
  const delta = sign * Number(quantity)
  const valid = Number.isSafeInteger(delta) && delta !== 0 && Number(quantity) > 0
  const after = product.stock_actual + delta
  function adjust(e) {
    e.preventDefault()
    if (valid && after >= 0) submit(['ajustar_stock', product.codigo, delta, reason], 'Stock actualizado')
  }
  return <Modal title="Ajustar stock" drawer onClose={close} busy={busy}>
    <form onSubmit={adjust}>
      <header className="form-head"><h2>Ajustar stock</h2><CloseButton close={close} disabled={busy} /></header>
      <div className="form-body">
        <div className="flex items-center gap-3">
          <span className="icon-tile"><Package size={20} /></span>
          <div className="min-w-0"><p className="font-medium break-words">{product.producto}</p>
            <p className="secondary-text break-words">{product.codigo}</p></div>
        </div>
        <label className="field">Motivo
          <select className="input-control" value={reason} onChange={e => setReason(e.target.value)}>
            {reasons.map(name => <option key={name}>{name}</option>)}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-2">
          {[[1, Plus, 'Entrada'], [-1, Minus, 'Salida']].map(([n, Icon, label]) =>
            <button key={n} type="button" className={'btn ' + (sign === n ? 'selected' : '')}
              disabled={n === -1 ? reason === 'Reposición' : reason === 'Rotura'} aria-pressed={sign === n}
              onClick={() => setDirection(n)}><Icon size={16} />{label}</button>)}
        </div>
        <Field label="Cantidad de unidades" type="number" min="1" step="1" value={quantity}
          onChange={e => setQuantity(e.target.value)} data-initial="" onFocus={e => e.target.select()} required />
        <div className="stock-preview">
          <span>Stock actual <b>{product.stock_actual}</b></span><ArrowRight size={17} />
          <span>Nuevo stock <b className={after < 0 ? 'danger-text' : 'text-emerald-300'}>{valid ? after : '—'}</b></span>
        </div>
      </div>
      <Footer busy={busy} disabled={!valid || after < 0} close={close} error={after < 0 ? 'La salida supera el stock disponible.' : error}
        action="Confirmar ajuste" />
    </form>
  </Modal>
}

function ArchiveForm({ product, close, submit, busy, error }) {
  const archive = !!product.activo
  const title = archive ? 'Archivar producto' : 'Reactivar producto'
  const Icon = archive ? Archive : RotateCcw
  return <Modal title={title} onClose={close} busy={busy}>
    <form onSubmit={e => {
      e.preventDefault()
      submit(['archivar_producto', product.codigo, archive], archive ? 'Producto archivado' : 'Producto reactivado')
    }}>
      <header className="form-head"><h2>{title}</h2><CloseButton close={close} disabled={busy} /></header>
      <div className="form-body">
        <div className="flex items-center gap-3"><Icon size={20} className="shrink-0 text-slate-400" />
          <strong className="break-words min-w-0">{product.producto} · {product.codigo}</strong></div>
        <p className="text-slate-400 leading-relaxed">{archive
          ? 'Se conservarán el stock y el historial. Podés reactivarlo desde el filtro Archivados.'
          : 'El producto volverá a aparecer en el inventario activo con su stock actual.'}</p>
      </div>
      <Footer {...{ busy, close, error }} action={archive ? 'Archivar' : 'Reactivar'} danger={archive} />
    </form>
  </Modal>
}

export default function ProductForms({ margin, again, action, product, close, saved, categories, reasons, optimistic }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(request, success, created = false, reset=null) {
    if (busy) return
    setBusy(true)
    setError('')
    const undo = action === 'adjust' ? optimistic(request[1],request[2]) : null
    try {
      const result = await call(...request)
      if(reset) {setBusy(false);reset();again(success);return}
      saved(success, created ? result : null, result.token)
    } catch (err) {
      undo?.()
      setError(mensaje(err))
      setBusy(false)
    }
  }
  const Form = action === 'adjust' ? AdjustForm : action === 'archive' || action === 'restore' ? ArchiveForm : ProductForm
  return <Form {...{ margin, product, close, submit, busy, error, categories, reasons }} />
}
