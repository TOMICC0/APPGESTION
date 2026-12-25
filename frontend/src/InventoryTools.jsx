import { useState, useEffect, useRef } from 'react'
import { Columns3, Printer, X, Star, Archive, Percent, Tags } from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { Modal, CloseButton } from './Controls'
import { useTheme } from './Theme'
import { printPage, Shelf } from './Print'

import { toast } from 'sonner'

export function useSaved(key, initial) {
  const [value, setValue] = useState(initial)
  const edited = useRef(false)
  useEffect(()=>{
    let live = true
    call('preferencias_inventario',key).then(result=>{
      if(live && !edited.current && result) setValue(result)
    }).catch(err=>toast.error(mensaje(err)))
    return ()=>{live=false}
  },[key])
  return [value, next=>{
    edited.current=true
    setValue(next)
    call('preferencias_inventario',key,next).catch(err=>toast.error(mensaje(err)))
  }]
}

export function Columns({ cols, setCols, options }) {
  const [open,setOpen]=useState(false)
  return <>
    <button className="btn" onClick={()=>setOpen(true)}><Columns3 size={15}/>Columnas</button>
    {open && <Modal title="Columnas" onClose={()=>setOpen(false)}>
      <div className="form-head"><h2>Columnas visibles</h2><CloseButton close={()=>setOpen(false)}/></div>
      <div className="form-body"><div className="form-grid">
        {options.map(([key,name])=><label className="flex items-center gap-2" key={key}>
          <input type="checkbox" checked={cols.includes(key)} onChange={e=>setCols(e.target.checked?[...cols,key]:cols.filter(c=>c!==key))}/>{name}
        </label>)}
      </div></div>
      <div className="form-footer flex justify-end"><button className="btn primary" onClick={()=>setOpen(false)}>Listo</button></div>
    </Modal>}
  </>
}

export function Views({ filters, change, initial }) {
  const [saved,setSaved]=useSaved('vistas',[])
  const [open,setOpen]=useState(false)
  function save(e){
    e.preventDefault()
    const key=new FormData(e.currentTarget).get('nombre').trim()
    if (!key)return
    setSaved([...saved.filter(v=>v.key!==key),{key,values:{...filters,pagina:1}}])
    setOpen(false)
  }
  return <div className="quick-views inventory-views">
    {[['Todos','todos'],['Stock bajo','critico',false,true],['Sin stock','agotado',false,true],['Favoritos','todos',true,true],['Solo activos','todos',false,true]].map(([label,state,fav=false,active=false])=>
      <button key={label} aria-pressed={filters.estado===state && fav===!!filters.favoritos && active===!!filters.activos}
        onClick={()=>change({...initial,estado:state,favoritos:fav,activos:active})}>{label}</button>)}
    {saved.map(v=><div key={v.key} className="flex items-center"><button onClick={()=>change(v.values)}>{v.key}</button>
      <button aria-label={'Quitar vista '+v.key} onClick={()=>setSaved(saved.filter(r=>r!==v))}><X size={12}/></button></div>)}
    <button onClick={()=>setOpen(true)}>+ Guardar filtro actual</button>
    {open && <Modal title="Guardar filtro" onClose={()=>setOpen(false)}>
      <form onSubmit={save}><div className="form-body"><label className="field">Nombre de la vista
        <input className="input-control" name="nombre" maxLength={40} data-initial="" required/></label></div>
        <div className="form-footer flex gap-2 justify-end">
          <button className="btn" type="button" onClick={()=>setOpen(false)}>Cancelar</button>
          <button className="btn primary">Guardar filtro</button>
        </div>
      </form>
    </Modal>}
  </div>
}

export function Inline({ product, field, enabled, refresh, notify, children }) {
  const [edit,setEdit]=useState(null)
  const [pending,setPending]=useState(null)
  async function keydown(e) {
    if(e.key==='Escape')setEdit(null)
    if(e.key!=='Enter'||e.repeat)return
    const raw=e.target.value.trim()
    const value=Number(raw.replace(',','.'))
    if(!raw || !Number.isFinite(value) || value<0 || (field!=='precio_venta' && !Number.isSafeInteger(value))) {
      return notify('Ingresá un valor válido y no negativo.',true)
    }
    setPending(value)
    setEdit(null)
    try {
      await call('editar_celda',product.codigo,field,edit,value)
      notify('Cambio guardado.')
    } catch(err) {notify(mensaje(err),true)}
    finally {setPending(null);refresh()}
  }
  return <td className="numeric" data-field={field} title={enabled?'Doble clic para editar · Enter guarda · Esc cancela':undefined}
    onDoubleClick={()=>{if(enabled && pending===null)setEdit(product[field])}}>
    {edit!==null ? <input className="input-control inline-value" autoFocus onFocus={e=>e.target.select()} inputMode="decimal"
      aria-label={field+' '+product.codigo} defaultValue={edit} onKeyDown={keydown} onBlur={()=>setEdit(null)}/> :
      pending===null ? children : field==='precio_venta'?moneda(pending):pending}
  </td>
}

const tools = [
  ['precio','Ajustar precio %',Percent],['categoria','Categoría / Proveedor',Tags],
  ['favorito','Favoritos',Star],['etiquetas','Etiquetas',Printer],['archivar','Archivar',Archive],
]

export function Bulk({ selected, clear, refresh, notify }) {
  const [action,setAction]=useState('')
  const [field,setField]=useState('categoria')
  const [value,setValue]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const {design}=useTheme()
  const title=tools.find(t=>t[0]===action)?.[1]
  async function run(key, data) {
    if(busy)return
    setBusy(true)
    setError('')
    try {
      const result=await call('lote_productos',[...selected],key,data)
      if(key==='etiquetas') await printPage(<Shelf brand={design.comercio} rows={result}/>)
      else {notify(result+' productos actualizados.');setAction('');clear();refresh()}
    } catch(err){if(action)setError(mensaje(err));else notify(mensaje(err),true)}
    finally {setBusy(false)}
  }
  return <div className="bulk-bar">
    <strong>{selected.size} seleccionados</strong>
    {tools.map(([key,label,Icon])=><button key={key} disabled={busy}
      onClick={()=>{setValue(key==='favorito'?'si':'');setError('');if(key==='etiquetas')run(key,null);else setAction(key)}}>
      <Icon size={15}/>{label}</button>)}
    <button onClick={clear} disabled={busy} aria-label="Quitar selección"><X size={16}/></button>
    {action && <Modal title={title} busy={busy} onClose={()=>setAction('')}>
      <form onSubmit={e=>{e.preventDefault();run(action==='categoria'?field:action,action==='favorito'?value==='si':value)}}>
        <div className="form-head"><h2>{title}</h2><CloseButton close={()=>setAction('')} disabled={busy}/></div>
        <div className="form-body">
          {action==='categoria' && <select className="input-control" value={field} onChange={e=>setField(e.target.value)}>
            <option value="categoria">Categoría</option><option value="proveedor">Proveedor</option></select>}
          {action==='favorito' && <select className="input-control" value={value} onChange={e=>setValue(e.target.value)}>
            <option value="si">Marcar favoritos</option><option value="no">Desmarcar favoritos</option></select>}
          {['precio','categoria'].includes(action) && <input className="input-control" data-initial="" required
            placeholder={action==='precio'?'Porcentaje, ej. +10 o -5':'Nuevo valor'} value={value} onChange={e=>setValue(e.target.value)}/>}
          <p>Se {action==='archivar'?'archivarán':'modificarán'} <b>{selected.size} productos</b>{action==='precio' && value?' · '+value+' % sobre el precio de venta':''}.</p>
          {error && <p className="form-error">{error}</p>}
        </div>
        <footer className="form-footer flex justify-end gap-2">
          <button type="button" className="btn" disabled={busy} onClick={()=>setAction('')}>Cancelar</button>
          <button className={'btn '+(action==='archivar'?'danger':'primary')} disabled={busy}>Confirmar</button>
        </footer>
      </form>
    </Modal>}
  </div>
}
