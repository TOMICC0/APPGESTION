import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Archive, ChevronDown, Ellipsis, PackagePlus, Pencil, RotateCcw, X } from 'lucide-react'

export function Modal({ children, title, onClose, busy = false, drawer = false, className = '' }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    const previous = document.activeElement
    dialog.showModal()
    const focus = dialog.querySelector('[data-initial]')
    if (focus) focus.focus()
    return () => {
      dialog.close()
      previous?.focus?.()
    }
  }, [])
  return createPortal(
    <dialog ref={ref} aria-label={title}
      className={(drawer ? 'drawer ' : 'modal ') + className}
      onCancel={e => { e.preventDefault(); if (!busy) onClose() }}
      onClick={e => { if (e.target === ref.current && !busy) onClose() }}>
      <div className="modal-inner">
        {children}
      </div>
    </dialog>, document.body)
}

export function CloseButton({ close, disabled }) {
  return <button type="button" className="icon-button" aria-label="Cerrar" disabled={disabled} onClick={close}><X size={19} /></button>
}

export function Dropdown({ value, options, onChange, label, icon: Icon, active = false, compact = false }) {
  return <label className={'select-wrap ' + (active ? 'filter-applied ' : '') + (compact ? 'compact' : '')}>
    {Icon && <Icon size={16} className="shrink-0" />}
    <span className="truncate">{options.find(o => o[0] === value)?.[1] || label}</span>
    <ChevronDown size={15} className="shrink-0 text-slate-400" />
    <select aria-label={label} value={value} onChange={e => onChange(e.target.value)}>
      {options.map(([key, name]) => <option value={key} key={key}>{name}</option>)}
    </select>
  </label>
}

export function RowMenu({ product, open }) {
  const [position, setPosition] = useState(null)
  const button = useRef(null)
  const panel = useRef(null)
  useEffect(() => {
    if (!position) return
    const close = () => setPosition(null)
    function outside(e) {
      if (!panel.current?.contains(e.target) && !button.current?.contains(e.target)) close()
    }
    function escape(e) {
      if (e.key === 'Escape') {
        close()
        button.current.focus()
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    panel.current?.querySelector('button')?.focus({ preventScroll: true })
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [position])
  function toggle() {
    const rect = button.current.getBoundingClientRect()
    const above = rect.bottom + 150 > window.innerHeight
    setPosition(position ? null : {
      right: window.innerWidth - rect.right,
      ...(above ? { bottom: window.innerHeight - rect.top + 5 } : { top: rect.bottom + 5 }),
    })
  }
  function choose(action) {
    setPosition(null)
    open(action, product)
  }
  return <>
    <button type="button" ref={button} aria-label={'Acciones de ' + product.producto} aria-expanded={!!position}
      className="icon-button" title="Más acciones" onClick={toggle}><Ellipsis size={18} /></button>
    {position && createPortal(<div className="popup" style={position} ref={panel}>
      {product.activo ? <>
        <button onClick={() => choose('edit')}><Pencil />Editar producto</button>
        <button onClick={() => choose('adjust')}><PackagePlus />Ajustar stock</button>
        <button className="danger-text" onClick={() => choose('archive')}><Archive />Archivar</button>
      </> : <button onClick={() => choose('restore')}><RotateCcw />Reactivar producto</button>}
    </div>, document.body)}
  </>
}
