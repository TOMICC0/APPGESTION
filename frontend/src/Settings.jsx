import { useEffect, useRef, useState } from 'react'
import {
  ArchiveRestore, Check, Download, FolderOpen, HardDrive, MonitorDown,
  CircleCheck, UsersRound, DatabaseBackup, LoaderCircle, Palette, Percent, ReceiptText, RefreshCw, Settings2,
} from 'lucide-react'
import { call, mensaje } from './bridge'
import { CloseButton, Modal } from './Controls'
import { useTheme } from './Theme'
import Appearance from './Appearance'
import { ReceiptEditor } from './Receipts'
import './settings.css'
import { Operators } from './Operators'
import DataTools from './DataTools'

import { PosSettings } from './PosTools'
const tabs = [
  ['pos', ReceiptText, 'Caja Rápida'],
  ['brand', Palette, 'Apariencia y Marca'],
  ['ticket', ReceiptText, 'Diseño de Ticket'],
  ['operators', UsersRound, 'Perfiles y Usuarios'],
  ['general', Settings2, 'General y copias'],
  ['data', DatabaseBackup, 'Gestión de datos'],
]

function Toggle({ on, label, change, disabled }) {
  return <button type="button" role="switch" data-setting="auto-update" aria-checked={on} className="toggle"
    disabled={disabled} aria-label={label} onClick={() => change(!on)}><i /></button>
}

function SectionHeader({ icon: Icon, children }) {
  return <header><span className="icon-tile"><Icon size={17} /></span><h2>{children}</h2></header>
}

function versionDialog(version, close, install, busy, error) {
  return <Modal title="Actualización disponible" busy={busy} onClose={close}>
    <header className="form-head"><h2>Actualización disponible</h2><CloseButton disabled={busy} close={close} /></header>
    <div className="form-body">
      <p>La versión {version} está disponible. La aplicación se reiniciará al instalarla. Terminá las operaciones en curso antes de continuar.</p>
      {error && <p role="alert" className="form-error">{error}</p>}
    </div>
    <footer className="form-footer flex justify-end gap-3">
      <button className="btn" disabled={busy} onClick={close}>Más tarde</button>
      <button className="btn primary" disabled={busy} onClick={install}>{busy ? 'Instalando…' : 'Instalar y reiniciar'}</button>
    </footer>
  </Modal>
}

export function Updates({ info, children, notify }) {
  const [release, setRelease] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const checked = useRef(false)
  async function check(automatic = false) {
    setBusy(true)
    try {
      const latest = await call('buscar_actualizacion')
      if (latest) setRelease(latest)
      else if (!automatic) notify('No se encontraron versiones más recientes para v8.')
    } catch (err) {
      if (!automatic) notify(mensaje(err), true)
    } finally { setBusy(false) }
  }
  useEffect(() => {
    if (!info || checked.current) return
    checked.current = true
    if (info.empaquetada && info.actualizaciones) check(true)
  }, [info])
  async function install() {
    setBusy(true)
    try { await call('instalar_actualizacion', release) }
    catch (err) { setError(mensaje(err)); setBusy(false) }
  }
  return <>
    {children({ check, checking: busy })}
    {release && versionDialog(release, () => { setRelease(''); setError('') }, install, busy, error)}
  </>
}

export default function Settings({ info, notify, configure, restore, check, checking, active, session, changeSession, initialTab }) {
  const [tab, setTab] = useState(initialTab || 'brand')
  const container = useRef(null)
  const { saving, error: designError, retry } = useTheme()
  const [draft, setDraft] = useState(info)
  const [backup, setBackup] = useState(null)
  const [last, setLast] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const disabled = !!busy || saving
  useEffect(() => {
    if (active) call('ultima_copia').then(setLast).catch(err => notify(mensaje(err), true))
  }, [active, notify])
  async function run(key, action) {
    if (busy) return
    setBusy(key)
    setError('')
    try { await action() }
    catch (err) {
      if (key === 'restore') setBackup(null)
      setError(mensaje(err))
    } finally { setBusy('') }
  }
  function field(name) {
    return { name, value: draft[name], onChange: e => setDraft({ ...draft, [name]: e.target.value }) }
  }
  function save(e) {
    e.preventDefault()
    run('save', async () => {
      const saved = await call('guardar_precios_predeterminados', draft.iva, draft.margen)
      configure(saved)
      setDraft(saved)
      notify('Configuración guardada.')
    })
  }
  function copy() {
    run('copy', async () => {
      const file = await call('crear_copia')
      setLast(await call('ultima_copia'))
      notify('Copia guardada · ' + file)
    })
  }
  function accept() {
    run('restore', async () => {
      const result = await call('restaurar_copia', backup.id)
      restore(result.info, result.sesion)
      notify('Base restaurada. Respaldo anterior guardado en ' + result.respaldo)
    })
  }
  return <section className="workspace preferences" ref={container}>
    <header className="page-head">
      <h1>Configuración</h1>
      {tab === 'general' ? <button className="btn primary" form="settings-form" disabled={disabled} type="submit">
        <Check size={17} />{busy === 'save' ? 'Guardando…' : 'Guardar cambios'}
      </button> : ['brand', 'ticket'].includes(tab) && <div role="status" className="design-status">
        {saving ? <><LoaderCircle size={16} className="animate-spin" />Guardando…</>
          : designError ? <button onClick={retry} className="link-action">Reintentar guardado</button>
            : <><CircleCheck size={17} />Guardado localmente</>}
      </div>}
    </header>
    <div className="settings-tabs" role="group" aria-label="Secciones de configuración">
      {tabs.map(([id, Icon, title]) =>
        <button type="button" data-tab={id} key={id} aria-pressed={id === tab} disabled={!!busy}
          onClick={() => { setTab(id); setError(''); container.current.scrollTop = 0 }}>
          <Icon size={16} />{title}
        </button>)}
    </div>
    {(error || designError) && <p role="alert" className="form-error">{error || designError}</p>}
    {tab === 'brand' && <Appearance />}
    {tab === 'pos' && <PosSettings {...{info,notify,configure}}/>}
    {tab === 'ticket' && <ReceiptEditor />}
    {tab === 'operators' && <Operators {...{session, changeSession, notify}} />}
    {tab === 'data' && <DataTools {...{active, disabled, busy, run, restore, notify}} />}
    {tab === 'general' && <div className="preference-grid">
      <form id="settings-form" onSubmit={save}>
        <section className="panel">
          <SectionHeader icon={Percent}>Precios por defecto</SectionHeader>
          <div className="form-grid">
            <label className="field">IVA (%)
              <div className="input-control"><input {...field('iva')} required inputMode="decimal" /></div>
            </label>
            <label className="field">Margen de ganancia (%)
              <div className="input-control"><input {...field('margen')} required inputMode="decimal" /></div>
            </label>
          </div>
          <small>Se usan al analizar listas de proveedores. Los precios actuales se mantienen.</small>
        </section>
        <section className="panel">
          <div className="layout-row">
            <SectionHeader icon={MonitorDown}>Gestor Pro v{info.version}</SectionHeader>
            {info.empaquetada && <button type="button" className="link-action" disabled={checking} onClick={() => check()}>
              <RefreshCw size={14} className={checking ? 'animate-spin' : ''} />Buscar versión</button>}
          </div>
          {info.empaquetada ? <div className="layout-row">
            <small>Consultar actualizaciones en GitHub al iniciar</small>
            <Toggle label="Consultar actualizaciones al iniciar" on={info.actualizaciones} disabled={disabled}
              change={value => run('updates', async () => configure({ ...info, actualizaciones: await call('actualizar_al_iniciar', value) }))} />
          </div> : <small>Las actualizaciones se gestionan desde el ejecutable de Windows.</small>}
        </section>
      </form>
      <div className="preferences-side">
        <section className="panel">
          <SectionHeader icon={HardDrive}>Copias de seguridad</SectionHeader>
          <small>Se crea un respaldo al cerrar Gestor Pro y antes de restaurar otra base.</small>
          <div className="copy-status"><span>Última copia</span><strong>{last || 'Sin copias'}</strong></div>
          <div className="copy-actions">
            <button type="button" className="btn" disabled={disabled} onClick={copy} data-action="backup">
              <Download size={16} />{busy === 'copy' ? 'Guardando…' : 'Crear copia ahora'}
            </button>
            <button type="button" className="btn" disabled={disabled} onClick={() => run('choose', async () => setBackup(await call('elegir_copia')))}
              data-action="restore"><ArchiveRestore size={16} />Restaurar copia</button>
          </div>
          <button type="button" className="link-action" title={info.carpeta_copias} disabled={disabled}
            onClick={() => run('folder', () => call('abrir_copias'))}><FolderOpen size={16} />Abrir carpeta de copias</button>
        </section>
      </div>
    </div>}
    {active && backup && <Modal title="Restaurar copia" busy={disabled} onClose={() => setBackup(null)}>
      <header className="form-head"><h2>Restaurar copia</h2><CloseButton close={() => setBackup(null)} disabled={disabled} /></header>
      <div className="form-body">
        <strong className="break-words">{backup.nombre}</strong>
        <p>Se reemplazarán los datos del comercio por los de esta copia. Se vaciarán el carrito y la lista de precios en curso.</p>
        <p className="text-slate-400">Antes de continuar se guardará una copia de la base actual.</p>
      </div>
      <footer className="form-footer flex justify-end gap-3">
        <button className="btn" disabled={disabled} onClick={() => setBackup(null)}>Cancelar</button>
        <button className="btn danger" disabled={disabled} onClick={accept}>{disabled ? 'Restaurando…' : 'Restaurar base'}</button>
      </footer>
    </Modal>}
  </section>
}
