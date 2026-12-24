import { useEffect, useRef, useState } from 'react'
import {
  Check, ChevronsDownUp, ChevronsUpDown, ImagePlus, LoaderCircle, Monitor,
  Moon, Palette, Pipette, RotateCcw, Store, Sun, Trash2,
} from 'lucide-react'
import { toast } from 'sonner'
import { BrandLogo, defaultVisuals, useTheme } from './Theme'
import { foreground, swatches } from './palette'
import { logoPng } from './logo'

function LogoPicker() {
  const { design, update } = useTheme()
  const input = useRef(null)
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(false)

  async function choose(files) {
    if (!files.length || busy) return
    if (files.length !== 1) return toast.error('Elegí un solo logo.')
    setBusy(true)
    try { update({ logo: await logoPng(files[0]) }) }
    catch (err) { toast.error(err.message) }
    finally { setBusy(false) }
  }

  return <div className={'upload-brand' + (drag ? ' drag' : '')}
    onDragOver={e => { e.preventDefault(); setDrag(true) }}
    onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setDrag(false) }}
    onDrop={e => {
      e.preventDefault()
      e.stopPropagation()
      setDrag(false)
      choose(e.dataTransfer.files)
    }}>
    <input type="file" ref={input} accept=".png,.jpg,.jpeg,.svg,.webp" hidden
      onChange={e => { choose(e.target.files); e.target.value = '' }} />
    <button type="button" className="logo-select" disabled={busy} onClick={() => input.current.click()}>
      <BrandLogo />
      <span>
        <strong>{busy ? <LoaderCircle className="animate-spin" size={15} /> : <ImagePlus size={16} />}
          {drag ? 'Soltá el logo acá' : design.logo ? 'Cambiar logo' : 'Subir logo o arrastrar acá'}
        </strong>
        <small>PNG, JPG, SVG o WebP · Hasta 8 MB</small>
      </span>
    </button>
    {design.logo && <button type="button" className="icon-button remove-logo" aria-label="Quitar logo"
      title="Quitar logo" onClick={() => update({ logo: null })} disabled={busy}><Trash2 size={16} /></button>}
  </div>
}

function IdentityField({ name, label, hint, limit, type = 'text' }) {
  const { design, update } = useTheme()
  return <label className="field">{label}
    <div className="input-control">
      <input type={type} name={name} value={design[name]} placeholder={hint} maxLength={limit}
        onChange={e => update({ [name]: e.target.value })}
        onBlur={e => {
          const value = e.target.value.trim() || (name === 'comercio' ? 'Mi comercio' : '')
          if (value !== e.target.value) update({ [name]: value })
        }} />
    </div>
  </label>
}

function Identity() {
  return <section className="panel brand-settings">
    <header><span className="icon-tile"><Store size={18} /></span><h2>Identidad del comercio</h2></header>
    <LogoPicker />
    <IdentityField name="comercio" label="Nombre comercial" hint="Mi comercio" limit={100} />
    <IdentityField name="subtitulo" label="Subtítulo" hint="Precios y Stock" limit={100} />
    <h3 className="contact-heading">Datos para el comprobante</h3>
    <IdentityField name="direccion" label="Dirección" hint="Calle, número y localidad" limit={180} />
    <div className="contact-pair">
      <IdentityField name="telefono" label="Teléfono" type="tel" hint="+54 11 1234 5678" limit={60} />
      <IdentityField name="cuit" label="CUIT" hint="30-12345678-9" limit={32} />
    </div>
  </section>
}

function LayoutSample({ theme }) {
  return <span className={'layout-sample sample-' + theme} aria-hidden="true">
    <span className="sample-nav"><i /><i /><i /></span>
    <span className="sample-main"><i /><i /><i /><i /></span>
  </span>
}

function ModePicker() {
  const { design, update } = useTheme()
  return <fieldset>
    <legend>Modo de color</legend>
    <div className="mode-options">
      {[['light', 'Claro', Sun], ['dark', 'Oscuro', Moon], ['system', 'Sistema', Monitor]].map(([id, label, Icon]) =>
        <button key={id} type="button" data-mode={id} aria-pressed={design.tema === id}
          onClick={() => update({ tema: id })} title={id === 'system' ? 'Seguir el modo de Windows' : label}>
          <LayoutSample theme={id} />
          <span className="mode-label"><Icon size={15} />{label}
            {design.tema === id && <Check className="ml-auto" size={15} />}
          </span>
        </button>)}
    </div>
  </fieldset>
}

function AccentPicker() {
  const { design, update } = useTheme()
  const selected = design.acento.toLowerCase()
  const [value, setValue] = useState(selected)
  const preset = swatches.find(([, hex]) => hex === selected)
  useEffect(() => { setValue(selected) }, [selected])
  const change = acento => update({ acento })
  return <fieldset>
    <legend>Color de acento <span className="accent-name">{preset?.[0] || 'Personalizado'}</span></legend>
    <div className="swatches">
      {swatches.map(([name, hex]) => <button key={name} type="button" className="swatch"
        title={name} aria-label={name} aria-pressed={selected === hex} onClick={() => change(hex)}
        style={{ backgroundColor: hex, color: foreground(hex) }}>{selected === hex && <Check size={16} />}</button>)}
      <label className={'swatch custom-picker' + (preset ? '' : ' picked')} title="Elegir otro color">
        <input type="color" value={selected} aria-label="Color personalizado" onChange={e => change(e.target.value)} />
        <Pipette size={16} />
      </label>
      <label className="color-code">
        <input aria-label="Color hexadecimal" value={value} spellCheck="false" maxLength={7}
          onFocus={e => e.target.select()}
          onChange={e => {
            const next = e.target.value
            setValue(next)
            if (/^#?[a-f\d]{6}$/i.test(next)) change('#' + next.replace('#', '').toLowerCase())
          }}
          onKeyDown={e => { if (e.key === 'Enter' || e.key === 'Escape') e.currentTarget.blur() }}
          onBlur={() => {
            if (!/^#?[a-f\d]{6}$/i.test(value)) toast.error('Usá seis dígitos hexadecimales, por ejemplo #6366F1.')
            setValue(selected)
          }} />
      </label>
    </div>
  </fieldset>
}

function DensityPicker() {
  const { design, update } = useTheme()
  return <fieldset>
    <legend>Densidad de la interfaz</legend>
    <div className="density-options">
      {[['comoda', 'Cómoda', ChevronsUpDown], ['compacta', 'Compacta', ChevronsDownUp]].map(([id, label, Icon]) =>
        <button key={id} type="button" data-density-option={id} aria-pressed={design.densidad === id}
          onClick={() => update({ densidad: id })}><Icon size={16} />{label}</button>)}
    </div>
  </fieldset>
}

export default function Appearance() {
  const { design, update } = useTheme()
  function reset() {
    const previous = Object.fromEntries(Object.keys(defaultVisuals).map(k => [k, design[k]]))
    update(defaultVisuals)
    toast('Se restableció el diseño. Conservamos los datos del comercio y del ticket.', {
      action: { label: 'Deshacer', onClick: () => update(previous) },
    })
  }
  return <div className="appearance-grid">
    <Identity />
    <section className="panel visual-settings">
      <header><span className="icon-tile"><Palette size={18} /></span><h2>Preferencias visuales</h2></header>
      <ModePicker />
      <AccentPicker />
      <DensityPicker />
      <div className="reset-row">
        <button type="button" className="reset-visual" onClick={reset}>
          <RotateCcw size={15} />Restablecer diseño por defecto
        </button>
      </div>
    </section>
  </div>
}
