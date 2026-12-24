import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft, Check, ChevronDown, LoaderCircle, LockKeyhole, Pencil, Plus,
  ShieldCheck, Store, UserRound, UsersRound,
} from 'lucide-react'
import { call, mensaje } from './bridge'
import { CloseButton, Modal } from './Controls'
import { foreground, swatches } from './palette'
import './operators.css'

const roles = { general: 'General', vendedor: 'Vendedor', dueno: 'Dueño' }

function Avatar({ profile }) {
  const color = profile.color_avatar || swatches[0][1]
  const words = profile.nombre.trim().split(/\s+/)
  const initials = [words[0], words.length > 1 ? words.at(-1) : '']
    .map(word => Array.from(word)[0]).join('').toLocaleUpperCase('es-AR')
  return <span className="operator-avatar" style={{ backgroundColor: color, color: foreground(color) }} aria-hidden="true">
    {initials || <UserRound size={18} />}
  </span>
}

function PinInput({ label, name = 'pin', value, change, focus, login = false }) {
  return <label className="field">{label}
    <span className="input-control">
      <LockKeyhole size={15} />
      <input name={name} type="password" inputMode="numeric" autoComplete={login ? 'off' : 'new-password'}
        aria-label={label} placeholder="4 dígitos" pattern="[0-9]{4}" maxLength={4}
        value={value} onChange={event => change(event.target.value.replace(/\D/g, ''))} ref={focus} />
    </span>
  </label>
}

function ProfilePicker({ session, changeSession, notify, close }) {
  const [target, setTarget] = useState(null)
  const [pin, setPin] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef(null)
  useEffect(() => { input.current?.focus() }, [target])
  const locked = !session.activo
  const profiles = session.operadores.filter(profile => profile.activo)
  const title = locked ? 'Elegí tu perfil' : 'Cambiar perfil'

  function back() {
    setTarget(null)
    setPin('')
    setError('')
  }
  async function enter(profile) {
    if (busy) return
    if (profile.id === session.activo?.id) return close()
    setError('')
    if (profile.tiene_pin && !target) return setTarget(profile)
    setBusy(true)
    try {
      const result = await call('cambiar_operador', profile.id, pin)
      await changeSession(result)
      close()
      notify('Perfil activo · ' + result.activo.nombre)
    } catch (err) {
      setError(mensaje(err))
      setPin('')
      input.current?.focus()
    } finally { setBusy(false) }
  }
  function dismiss() {
    if (target) back()
    else if (!locked) close()
  }
  return <Modal className="operator-picker" title={title} busy={busy} onClose={dismiss}>
    <header className="form-head">
      <h2>{title}</h2>
      {!locked && <CloseButton close={close} disabled={busy} />}
    </header>
    {target ? <form className="operator-pin" onSubmit={e => { e.preventDefault(); if (pin.length === 4) enter(target) }}>
      <div className="form-body">
        <div className="operator-identity">
          <Avatar profile={target} />
          <div><strong>{target.nombre}</strong><small>{roles[target.rol]}</small></div>
        </div>
        <PinInput label="PIN de acceso" value={pin} focus={input} login change={value => { setPin(value); setError('') }} />
        {error && <p role="alert" className="form-error">{error}</p>}
      </div>
      <footer className="form-footer flex justify-between gap-3">
        <button type="button" className="btn" disabled={busy} onClick={back}><ArrowLeft size={16} />Volver</button>
        <button type="submit" className="btn primary" disabled={busy || pin.length !== 4}>
          {busy && <LoaderCircle className="animate-spin" size={15} />}Ingresar
        </button>
      </footer>
    </form> : <div className="form-body">
      <p className="secondary-text">{locked
        ? 'Las ventas y los movimientos de stock se registran a nombre del perfil activo.'
        : 'Al cambiar de perfil se descartan el carrito y la lista de precios pendientes.'}</p>
      <div className="operator-choices">
        {profiles.map(profile => {
          const selected = profile.id === session.activo?.id
          return <button key={profile.id} type="button" data-operator-id={profile.id}
            onClick={() => enter(profile)} aria-current={selected ? 'true' : undefined} disabled={busy}>
            <Avatar profile={profile} />
            <strong>{profile.nombre}</strong>
            <small>{roles[profile.rol]}
              {profile.tiene_pin && <LockKeyhole size={13} aria-label="Requiere PIN" />}
            </small>
            {selected && <Check size={16} className="operator-check" aria-label="Perfil activo" />}
          </button>
        })}
      </div>
      {error && <p role="alert" className="form-error">{error}</p>}
    </div>}
  </Modal>
}

export function OperatorSwitch({ session, changeSession, notify }) {
  const [open, setOpen] = useState(false)
  if (!session) return null
  const current = session.activo
  return <>
    {current && <button type="button" className="operator-switch" aria-label={'Cambiar perfil · ' + current.nombre}
      aria-haspopup="dialog" title={'Cambiar perfil · ' + current.nombre + ' · ' + roles[current.rol]}
      onClick={() => setOpen(true)}>
      <Avatar profile={current} /><span className="truncate">{current.nombre}</span><ChevronDown size={14} />
    </button>}
    {(open || !current) && <ProfilePicker {...{ session, changeSession, notify }} close={() => setOpen(false)} />}
  </>
}

function OperatorEditor({ profile, current, hasOwner, close, save }) {
  const [name, setName] = useState(profile.nombre)
  const [role, setRole] = useState(profile.rol)
  const [color, setColor] = useState(profile.color_avatar)
  const [active, setActive] = useState(!!profile.activo)
  const [pin, setPin] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [removePin, setRemovePin] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const title = profile.id ? 'Editar perfil' : 'Nuevo perfil'
  const self = current.id === profile.id
  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (!name.trim()) return setError('Escribí el nombre del operador.')
    if (pin !== confirmation) return setError('Los PIN no coinciden. Volvé a escribirlos.')
    if (pin && !/^\d{4}$/.test(pin)) return setError('El PIN debe tener exactamente cuatro dígitos.')
    const data = { nombre: name.trim(), rol: role, activo: active, color_avatar: color }
    if (profile.id) data.id = profile.id
    if (removePin || pin) data.pin = removePin ? '' : pin
    setError('')
    setBusy(true)
    try { await save(data) }
    catch (err) { setError(mensaje(err)) }
    finally { setBusy(false) }
  }
  return <Modal drawer className="operator-editor" title={title} onClose={close} busy={busy}>
    <form onSubmit={submit} noValidate>
      <header className="form-head"><h2>{title}</h2><CloseButton close={close} disabled={busy} /></header>
      <div className="form-body">
        <div className="operator-identity">
          <Avatar profile={{ nombre: name, color_avatar: color }} />
          <label className="field">Nombre
            <span className="input-control">
              <input name="nombre" placeholder="Nombre y apellido" autoComplete="off" maxLength={80} required
                data-initial="" value={name} onChange={e => setName(e.target.value)} />
            </span>
          </label>
        </div>
        <fieldset>
          <legend>Color del avatar</legend>
          <div className="operator-colors">
            {swatches.map(([label, hex]) => <button type="button" key={hex} aria-pressed={hex === color}
              aria-label={label} style={{ background: hex, color: foreground(hex) }} onClick={() => setColor(hex)}>
              {color === hex && <Check size={15} />}
            </button>)}
          </div>
        </fieldset>
        <fieldset>
          <legend>Rol</legend>
          <div className="operator-roles">
            {['dueno', 'vendedor'].map(value => <button type="button" key={value} data-role={value}
              aria-pressed={role === value} disabled={self && role !== value} onClick={() => setRole(value)}>
              {value === 'dueno' ? <ShieldCheck size={16} /> : <UserRound size={16} />}{roles[value]}
            </button>)}
          </div>
          <small className="field-note">{role === 'dueno'
            ? 'Acceso completo a precios, ganancias, perfiles y configuración.'
            : 'Puede vender, consultar el inventario y operar en Historial.'}</small>
        </fieldset>
        {!hasOwner && role === 'dueno' && <p className="operator-tip">
          Al guardar, vas a entrar con tu nuevo perfil de dueño. Se descartan el carrito y la lista de precios pendientes.
          General pasará a tener permisos de vendedor.
        </p>}
        <section className="operator-security">
          <div className="layout-row">
            <strong>PIN de acceso <small>Opcional</small></strong>
            {profile.tiene_pin && <button type="button" className="link-action" onClick={() => {
              setRemovePin(!removePin)
              setPin('')
              setConfirmation('')
              setError('')
            }}>{removePin ? 'Conservar PIN' : 'Quitar PIN'}</button>}
          </div>
          {removePin ? <p className="operator-tip">Al guardar, se podrá entrar a este perfil sin PIN.</p> : <>
            <div className="form-grid">
              <PinInput label={profile.tiene_pin ? 'Nuevo PIN' : 'PIN'} value={pin} change={setPin} />
              <PinInput name="confirmar_pin" label="Confirmar PIN" value={confirmation} change={setConfirmation} />
            </div>
            <small className="field-note">{profile.tiene_pin
              ? 'Dejá los campos vacíos para mantener el PIN actual.'
              : 'Sin PIN, cualquier persona con acceso a esta PC puede elegir el perfil.'}</small>
          </>}
        </section>
        {profile.id && !self && <button type="button" role="switch" aria-checked={active}
          className="operator-active" onClick={() => setActive(!active)}>
          <span><strong>Perfil activo</strong><small>Al desactivarlo conserva su historial de ventas.</small></span>
          <span className="toggle" aria-hidden="true"><i /></span>
        </button>}
      </div>
      <footer className="form-footer">
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="flex justify-end gap-3">
          <button type="button" className="btn" onClick={close} disabled={busy}>Cancelar</button>
          <button className="btn primary" data-action="save-operator" type="submit" disabled={busy}>
            {busy ? <LoaderCircle size={16} className="animate-spin" /> : <Check size={16} />}
            {profile.id ? 'Guardar cambios' : 'Crear perfil'}
          </button>
        </div>
      </footer>
    </form>
  </Modal>
}

export function Operators({ session, changeSession, notify }) {
  const [profile, setProfile] = useState(null)
  const [busy, setBusy] = useState(false)
  if (!session?.admin) return null
  const profiles = session.operadores
  const hasOwner = profiles.some(p => p.rol === 'dueno' && p.activo)
  const activeCount = profiles.filter(p => p.activo).length
  async function save(data) {
    const next = await call('guardar_operador', data)
    setProfile(null)
    await changeSession(next)
    notify(data.id ? 'Perfil actualizado.' : 'Perfil creado · ' + data.nombre)
  }
  async function toggleCosts() {
    if (busy) return
    setBusy(true)
    try {
      const result = await call('ocultar_costos_vendedor', !session.ocultar_costos)
      await changeSession(result)
      notify(result.ocultar_costos ? 'Costos ocultos para vendedores.' : 'Costos visibles para vendedores.')
    } catch (err) { notify(mensaje(err), true) }
    finally { setBusy(false) }
  }
  return <div className="operator-management">
    <section className="panel">
      <header>
        <span className="icon-tile"><UsersRound size={17} /></span>
        <div><h2>Perfiles del comercio</h2>
          <small>{activeCount} {activeCount === 1 ? 'perfil activo' : 'perfiles activos'}</small>
        </div>
        <button className="btn primary ml-auto" disabled={busy} type="button" data-action="new-operator"
          onClick={() => setProfile({ nombre: '', rol: hasOwner ? 'vendedor' : 'dueno', activo: true,
            color_avatar: swatches[profiles.length % swatches.length][1] })}>
          <Plus size={16} />Nuevo perfil
        </button>
      </header>
      <ul className="operator-roster">
        {profiles.map(p => <li key={p.id} data-profile={p.id}>
          <Avatar profile={p} />
          <div className="operator-details">
            <strong className="truncate" title={p.nombre}>{p.nombre}</strong>
            <small>{p.rol === 'general' ? (hasOwner ? 'Acceso de vendedor' : 'Acceso completo') : roles[p.rol]}
              {p.tiene_pin && <><LockKeyhole size={12} />Con PIN</>}
            </small>
          </div>
          {p.id === session.activo.id && <span className="operator-current">En uso</span>}
          {!p.activo && <span className="operator-inactive">Inactivo</span>}
          {p.rol !== 'general' && <button className="btn" type="button" disabled={busy}
            aria-label={'Editar perfil de ' + p.nombre} data-edit-operator={p.id} onClick={() => setProfile(p)}>
            <Pencil size={14} />Editar
          </button>}
        </li>)}
      </ul>
      {!hasOwner && <p className="operator-tip">Creá un perfil de dueño con PIN para restringir el acceso a precios, ganancias y configuración.</p>}
    </section>
    <section className="panel operator-permissions">
      <header><span className="icon-tile"><ShieldCheck size={17} /></span><h2>Permisos</h2></header>
      <div><ShieldCheck size={16} /><strong>Dueño</strong>
        <small>Administra los perfiles y tiene acceso a todas las secciones.</small></div>
      <div><UserRound size={16} /><strong>Vendedor</strong>
        <small>Opera en Caja Rápida e Historial y puede consultar Inventario.</small></div>
      <div><Store size={16} /><strong>General</strong>
        <small>Al crear el primer dueño, General pasa a tener acceso de vendedor. Siempre está disponible sin PIN.</small></div>
      <button type="button" role="switch" data-setting="hide-costs" aria-checked={session.ocultar_costos}
        disabled={busy} onClick={toggleCosts} className="operator-active">
        <strong>Ocultar costos a vendedores</strong>
        <span aria-hidden="true" className="toggle"><i /></span>
      </button>
    </section>
    {profile && <OperatorEditor {...{ profile, hasOwner, save }} current={session.activo} close={() => setProfile(null)} />}
  </div>
}
