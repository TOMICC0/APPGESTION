import { useEffect, useState } from 'react'
import { ArchiveRestore, DatabaseBackup, FolderOpen, LoaderCircle, RefreshCw, Trash2, TriangleAlert } from 'lucide-react'
import { call, mensaje } from './bridge'
import { CloseButton, Modal } from './Controls'
import './data-tools.css'

const labels = {
  cierre: 'Cierre de la aplicación', precios: 'Antes de actualizar precios',
  manual: 'Copia manual', antes_de_vaciar: 'Antes de vaciar el inventario',
  antes_de_restaurar: 'Antes de restaurar',
}

export default function DataTools({ active, disabled, busy, run, restore, notify }) {
  const [copies, setCopies] = useState([])
  const [revision, setRevision] = useState(0)
  const [intent, setIntent] = useState(null)
  const [word, setWord] = useState('')
  const [finalStep, setFinalStep] = useState(false)

  useEffect(() => {
    if (!active) return
    let live = true
    call('listar_respaldos').then(data => { if (live) setCopies(data) })
      .catch(e => { if (live) notify(mensaje(e), true) })
    return () => { live = false }
  }, [active, revision, notify])

  function prepare() {
    run('prepare', async () => {
      setWord('')
      setFinalStep(false)
      setIntent(await call('preparar_vaciado'))
    })
  }
  function perform(method, ...args) {
    run(method, async () => {
      try {
        const result = await call(method, ...args)
        restore(result.info, result.sesion, 'data')
        notify((method === 'vaciar_inventario' ? 'Inventario vacío.' : 'Copia restaurada.') +
          ' Respaldo anterior guardado en ' + result.respaldo)
      } finally { setIntent(null) }
    })
  }
  const latest = copies[0]
  return <div className="data-tools">
    <section className="panel danger-zone">
      <header><span className="icon-tile"><TriangleAlert size={18} /></span><h2>Zona de peligro</h2></header>
      <div>
        <h3>Vaciar inventario completo</h3>
        <p>Elimina productos activos y archivados, ventas, movimientos de stock e historial de precios. También se borran los presupuestos, turnos y cuentas corrientes. Se conservan las fichas de clientes sin saldo. Los tickets vuelven a empezar en 1.</p>
      </div>
      <p>Se conservan los operadores, los perfiles de proveedores, la marca y el diseño de los tickets.</p>
      <div className="backup-hint"><DatabaseBackup size={18} />Antes de borrar se crea y verifica una copia automática del comercio.</div>
      <button className="btn danger" data-action="empty-stock" disabled={disabled} onClick={prepare}>
        <Trash2 size={16} />Vaciar inventario completo
      </button>
    </section>
    <section className="panel backups">
      <header>
        <span className="icon-tile"><DatabaseBackup size={18} /></span><h2>Respaldos recientes</h2>
        <button className="icon-button ml-auto" title="Actualizar lista" aria-label="Actualizar lista" onClick={() => setRevision(n => n+1)} disabled={disabled}><RefreshCw size={15}/></button>
      </header>
      <p>Restaurar reemplaza todo el comercio, incluidos los perfiles y el diseño. Se guarda primero una copia del estado actual.</p>
      <button className="btn primary" data-action="restore-last" disabled={disabled || !latest}
        title={latest?.nombre} onClick={() => perform('restaurar_respaldo', latest.nombre)}>
        {busy === 'restaurar_respaldo' ? <LoaderCircle className="animate-spin" size={16} /> : <ArchiveRestore size={16} />}
        Restaurar último backup
      </button>
      {!copies.length && <p>Todavía no hay respaldos. Podés crear uno en General y copias.</p>}
      <ul>{copies.map((file, index) => <li key={file.nombre} title={file.nombre}>
        <div><strong>{labels[file.motivo] || 'Copia de seguridad'}</strong>
          <small>{file.fecha} · {Math.ceil(file.bytes/1024).toLocaleString('es-AR')} KB</small>
        </div>
        {index === 0 ? <span className="latest-tag">Último</span> :
          <button className="link-action" disabled={disabled} onClick={() => setIntent({ file })}>Restaurar</button>}
      </li>)}</ul>
      <button className="link-action" disabled={disabled} onClick={() => run('folder', () => call('abrir_copias'))}>
        <FolderOpen size={16}/>Abrir carpeta de copias
      </button>
    </section>
    {active && intent && <Modal title={intent.file ? 'Restaurar respaldo' : 'Vaciar inventario'} busy={disabled}
      className="reset-modal" onClose={() => setIntent(null)}>
      <header className="form-head"><h2>{intent.file ? 'Restaurar respaldo' : finalStep ? 'Confirmá el vaciado' : '¿Vaciar el inventario?'}</h2>
        <CloseButton disabled={disabled} close={() => setIntent(null)} /></header>
      <div className="form-body">
        {intent.file ? <>
          <strong className="break-words">{intent.file.nombre}</strong>
          <p>Se reemplazarán los datos actuales por los del {intent.file.fecha}. Se guardará una copia antes de restaurar.</p>
        </> : <>
          <p>Se borrarán <b>{intent.productos} productos</b>, <b>{intent.ventas} tickets</b>, {intent.movimientos_stock} movimientos de stock y {intent.historial_actualizaciones} actualizaciones de precios.</p>
          <p>Incluye {intent.presupuestos} presupuestos, {intent.sesiones_caja} turnos y {intent.movimientos_cliente} movimientos de clientes. Los saldos quedarán en cero.</p>
          {finalStep ? <label className="field">Escribí BORRAR para confirmar
            <div className="input-control"><input autoFocus autoComplete="off" name="confirmacion" value={word} disabled={disabled}
              onChange={e => setWord(e.target.value)} /></div>
          </label> : <p>Se vaciarán también el carrito y la lista en curso. Para recuperar los datos tendrás que restaurar el respaldo.</p>}
        </>}
      </div>
      <footer className="form-footer flex justify-end gap-3">
        <button className="btn" disabled={disabled} onClick={() => setIntent(null)}>Cancelar</button>
        {intent.file ? <button className="btn primary" disabled={disabled} onClick={() => perform('restaurar_respaldo', intent.file.nombre)}>Restaurar copia</button>
          : finalStep ? <button className="btn danger" data-action="empty-confirm" disabled={disabled || word !== 'BORRAR'}
            onClick={() => perform('vaciar_inventario', intent.token, word)}>{disabled ? 'Guardando respaldo…' : 'Respaldar y borrar'}</button>
          : <button className="btn danger" data-action="empty-next" disabled={disabled} onClick={() => setFinalStep(true)}>Continuar</button>}
      </footer>
    </Modal>}
  </div>
}
