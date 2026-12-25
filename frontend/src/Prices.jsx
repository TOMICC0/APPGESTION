import { useDeferredValue, useEffect, useId, useMemo, useRef, useState } from 'react'
import {
  ArrowDown, ArrowUp, ArrowUpDown, Check, ChevronLeft, ChevronRight, Columns3, FileCheck2,
  FileSpreadsheet, FolderOpen, ListFilter, LoaderCircle, PackagePlus, Percent, RefreshCw,
  Save, Search, Tags, Undo2, Upload, X,
} from 'lucide-react'
import { call, mensaje, moneda } from './bridge'
import { CloseButton, Dropdown, Modal } from './Controls'
import './prices.css'

const modes = { mantener: 'No modificar stock', sumar: 'Sumar al stock actual', reemplazar: 'Reemplazar stock actual' }
const estados = { 'Subió': 'bajo', 'Bajó': 'disponible', 'Sin cambios': 'archivado', 'Producto Nuevo': 'todos' }
const porcentaje = new Intl.NumberFormat('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const variacion = valor => valor == null ? '—' : porcentaje.format(valor) + ' %'
const campos = [
  ['Producto', 'Producto'], ['Costo anterior', 'Costo anterior', 'Anterior'], ['Costo nuevo', 'Costo nuevo', 'Nuevo'],
  ['Precio de venta', 'Precio de venta', 'Venta'], ['Diferencia_%', 'Variación'], ['Estado', 'Estado'],
]

function mapear(archivo, perfiles, nombre) {
  const perfil = Object.entries(perfiles).find(([p]) => p.toLowerCase() === nombre.trim().toLowerCase())?.[1]
  const columnas = { ...archivo.automatico }
  for (const campo of Object.keys(columnas)) {
    const valor = perfil?.[campo]
    if (valor === '' || archivo.columnas.includes(valor)) columnas[campo] = valor
  }
  return columnas
}

function validar(mapeo) {
  if (!mapeo.codigo || !mapeo.costo) return 'Elegí las columnas de código y costo.'
  const usadas = Object.values(mapeo).filter(Boolean)
  return usadas.length !== new Set(usadas).size ? 'Usá una columna distinta para cada campo.' : ''
}

function PriceStats({ quantity, summary }) {
  const stats = [
    ['Seleccionados', quantity, Tags, 'todos'],
    ['Actualizados', summary?.actualizados, RefreshCw, 'todos'],
    ['Variación media', variacion(summary?.aumento_promedio), Percent, 'bajo'],
    ['Productos nuevos', summary?.nuevos, PackagePlus, 'disponible'],
  ]
  return <div className="grid grid-cols-4 gap-3.5 stats">
    {stats.map(([label, value, Icon, color]) => <div key={label} className={'stat ' + color}>
      <span className="stat-info"><span>{label}</span><strong title={value?.toLocaleString('es-AR')}>{value?.toLocaleString('es-AR') ?? '—'}</strong></span>
      <span className="stat-icon"><Icon size={20} /></span>
    </div>)}
  </div>
}

function Supplier({ name, change, profiles }) {
  const list = useId()
  return <label className="field min-w-0">
    Proveedor
    <input type="text" className="input-control" list={list} placeholder="Elegí o escribí uno"
      value={name} onChange={e => change(e.target.value)} autoComplete="off" name="proveedor" />
    <datalist id={list}>{Object.keys(profiles).map(p => <option key={p} value={p} />)}</datalist>
  </label>
}

function Mapping({ file, profiles, supplier, columns, done, close }) {
  const [name, setName] = useState(supplier)
  const [mapping, setMapping] = useState(columns)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  function change(value) {
    setName(value)
    setError('')
    if (Object.keys(profiles).some(p => p.toLowerCase() === value.trim().toLowerCase())) {
      setMapping(mapear(file, profiles, value))
    }
  }
  async function accept(save) {
    const issue = validar(mapping)
    if (issue) return setError(issue)
    if (save && !name.trim()) return setError('Escribí el nombre del proveedor para guardar su perfil.')
    setSaving(true)
    try {
      const updated = save ? await call('guardar_perfil_precios', file.id, name, mapping) : null
      done(name, mapping, updated)
    } catch (err) {
      setError(mensaje(err))
      setSaving(false)
    }
  }
  return <Modal title="Opciones avanzadas" onClose={close} busy={saving} className="price-mapping">
    <header className="form-head"><h2>Opciones avanzadas</h2><CloseButton close={close} disabled={saving} /></header>
    <div className="form-body">
      <p className="field-note">Elegí las columnas del archivo para cada campo. Podés guardar el perfil para la próxima lista del proveedor.</p>
      <Supplier name={name} change={change} profiles={profiles} />
      <div className="form-grid">
        {Object.entries(file.campos).map(([key, label]) => {
          const required = key === 'codigo' || key === 'costo'
          return <label key={key} className="field min-w-0">{required ? label + ' *' : 'Columna ' + label + ' (opcional)'}
            <select className="input-control" value={mapping[key]} required={required} name={key}
              onChange={e => { setMapping({ ...mapping, [key]: e.target.value }); setError('') }}>
              <option value="">{required ? 'Elegir columna' : 'Sin asignar'}</option>
              {file.columnas.map(column => <option key={column}>{column}</option>)}
            </select>
          </label>
        })}
      </div>
    </div>
    <footer className="form-footer">
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="flex justify-between gap-2">
        <button className="btn" disabled={saving} data-action="save-profile" onClick={() => accept(true)}>
          <Save size={16} />Guardar perfil
        </button>
        <button className="btn primary" disabled={saving} data-action="use-mapping" onClick={() => accept(false)}>
          <Check size={16} />Usar columnas
        </button>
      </div>
    </footer>
  </Modal>
}

function Confirmation({ mode, undo, quantity, confirm, busy, error, close }) {
  const title = undo ? 'Deshacer última actualización' : 'Aplicar cambios'
  return <Modal title={title} onClose={close} busy={busy}>
    <header className="form-head"><h2>{title}</h2><CloseButton close={close} disabled={busy} /></header>
    <div className="form-body">
      {undo ? <p>Se revertirá el último lote de precios. Los productos nuevos con movimientos se archivarán. Se revertirán las cantidades y mínimos del lote, respetando las ventas posteriores.</p> :
        <p>Vas a aplicar los precios de <strong>{quantity} {quantity === 1 ? 'producto' : 'productos'}</strong>. Se creará un respaldo y un reporte de Excel. <strong>{modes[mode]}.</strong></p>}
    </div>
    <footer className="form-footer">
      {error && <p role="alert" className="form-error">{error}</p>}
      <div className="flex gap-2 justify-end">
        <button className="btn" disabled={busy} onClick={close}>Cancelar</button>
        <button className={'btn ' + (undo ? 'danger' : 'primary')} disabled={busy} onClick={confirm} data-action="confirm">
          {busy && <LoaderCircle className="animate-spin" size={16} />}{undo ? 'Deshacer' : title}
        </button>
      </div>
    </footer>
  </Modal>
}

function PriceTable({ link, stock, preview, selection, changeSelection, applied, busy }) {
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [sort, setSort] = useState({ key: '', desc: false })
  const term = useDeferredValue(search)
  const filtered = useMemo(() => {
    const query = term.trim().toLowerCase()
    const result = preview.filas.filter(r => (!status || r.Estado === status) &&
      (!query || r.Producto.toLowerCase().includes(query) || r.Codigo.toLowerCase().includes(query) || r.Origen.toLowerCase().includes(query)))
    if (sort.key) {
      result.sort((a, b) => {
        const x = a[sort.key], y = b[sort.key]
        if (x == null || y == null) return Number(x == null) - Number(y == null)
        return (sort.desc ? -1 : 1) * (typeof x === 'string' ? x.localeCompare(y, 'es') : x - y)
      })
    }
    return result
  }, [preview, status, term, sort])
  const pages = Math.max(1, Math.ceil(filtered.length / 50))
  const count = filtered.reduce((n, r) => n + Number(selection.has(r.Origen)), 0)
  function sortBy(key, title, short) {
    const active = sort.key === key
    const Icon = active ? sort.desc ? ArrowDown : ArrowUp : ArrowUpDown
    return <button className={active ? 'sorted' : ''} title={'Ordenar por ' + title.toLowerCase()} aria-label={title}
      onClick={() => {
        setPage(1)
        setSort({ key, desc: active && !sort.desc })
      }}>
      {short ? <><span className="price-full">{title}</span><span className="price-short">{short}</span></> : title}
      <Icon size={12} />
    </button>
  }
  function select(rows, include) {
    if (applied || busy) return
    const next = new Set(selection)
    for (const r of rows) include ? next.add(r.Origen) : next.delete(r.Origen)
    changeSelection(next)
  }
  return <div className="panel price-preview">
    <div className="price-toolbar">
      <h2>{applied ? 'Resultados' : 'Vista previa'}</h2>
      <div className="search ml-auto">
        <Search size={16} />
        <input placeholder="Buscar por nombre o código…" aria-label="Buscar en la lista" value={search}
          onChange={e => { setSearch(e.target.value); setPage(1) }} />
        {search && <button className="icon-button" aria-label="Limpiar búsqueda" onClick={() => { setSearch(''); setPage(1) }}><X size={15} /></button>}
      </div>
      <div className="v5-chips">{['',...Object.keys(estados)].map(v=><button key={v} aria-pressed={status===v} onClick={()=>{setStatus(v);setPage(1)}}>{v==='Producto Nuevo'?'Nuevo':v||'Todos'}</button>)}</div>
    </div>
    <div className="table-scroll" key={JSON.stringify([page, sort, search, status])}>
      <table className={stock ? "with-stock" : ""} aria-label="Cambios de precios">
        <colgroup><col className="price-check" /><col /><col /><col /><col /><col /><col />{stock && <><col/><col/><col/></>}</colgroup>
        <thead><tr>
          <th><input type="checkbox" aria-label="Incluir todos los resultados del filtro"
            title="Incluir o excluir todos los productos filtrados" disabled={!!applied || busy || !filtered.length}
            checked={!!count && count === filtered.length}
            ref={el => { if (el) el.indeterminate = count > 0 && count < filtered.length }}
            onChange={e => select(filtered, e.target.checked)} /></th>
          {campos.map(([key, title, short]) => {
            const active = sort.key === key || (key === 'Producto' && sort.key === 'Codigo')
            return <th key={key} aria-sort={active ? sort.desc ? 'descending' : 'ascending' : 'none'}>
              {key === 'Producto' ? <div className="price-product-sort">{sortBy(key, title)}{sortBy('Codigo', 'Código')}</div> :
                sortBy(key, title, short)}
            </th>
          })}
          {stock && <><th>Stock actual</th><th>Stock nuevo</th><th>Cambio</th></>}
        </tr></thead>
        <tbody>
          {filtered.slice((page - 1) * 50, page * 50).map(row => {
            const included = selection.has(row.Origen)
            return <tr key={row.Origen} className={included ? '' : 'excluded'}
              onDoubleClick={() => select([row], !included)}>
              <td><input type="checkbox" disabled={!!applied || busy} checked={included}
                aria-label={'Incluir ' + row.Codigo} onDoubleClick={e => e.stopPropagation()}
                onChange={e => select([row], e.target.checked)} /></td>
              <td title={row.Producto + ' · ' + row.Codigo}>
                <span className="font-medium">{row.Producto}</span><span className="code">{row.Origen}{row.Codigo !== row.Origen && ' → ' + row.Codigo}</span>
                {row.Sugerencia && !applied && <div className="match" onDoubleClick={e=>e.stopPropagation()}>
                  <span className="status bajo">{row.Pendiente ? 'Posible coincidencia' : row.Codigo === row.Origen ? 'Alta nueva' : 'Vinculado'}</span>
                  <small>{row.Sugerencia} · {row.Relacionado}</small>
                  <div className="flex gap-3"><button className="link-action" disabled={busy} onClick={()=>link(row,row.Sugerencia)}>Vincular</button>
                  <button className="link-action" disabled={busy} onClick={()=>link(row,'')}>Crear nuevo</button></div>
                </div>}
              </td>
              {['Costo anterior', 'Costo nuevo', 'Precio de venta'].map(key => {
                const value = row[key] == null ? '—' : moneda(row[key])
                return <td key={key} className="numeric" title={value}>{value}</td>
              })}
              <td className="numeric" title={variacion(row['Diferencia_%'])}>{variacion(row['Diferencia_%'])}</td>
              <td><span className={'status ' + estados[row.Estado]}><i />{row.Estado}</span></td>
              {stock && <><td className="numeric">{row['Stock actual']}</td><td className="numeric">{row['Stock nuevo']}<small className="code">Mín. {row.Mínimo}</small></td>
              <td className="numeric"><span className={'status '+(row['Variación stock']>0?'disponible':row['Variación stock']<0?'bajo':'archivado')}>{row['Variación stock']>0?'+':''}{row['Variación stock']||'='}</span></td></>}
            </tr>
          })}
        </tbody>
      </table>
      {!filtered.length && <p className="price-no-results">No hay productos que coincidan con esos filtros.</p>}
    </div>
    <div className="price-footer">
      <span title="Si hay códigos duplicados, se usa la última fila válida.">
        {filtered.length} {filtered.length === 1 ? 'resultado' : 'resultados'} · {preview.invalidas} inválidas · {preview.duplicadas} duplicadas
      </span>
      {pages > 1 && <div className="flex gap-2 items-center">
        <button className="icon-button" aria-label="Página anterior" disabled={page === 1} onClick={() => setPage(page - 1)}><ChevronLeft size={16} /></button>
        {page} de {pages}
        <button className="icon-button" aria-label="Página siguiente" disabled={page === pages} onClick={() => setPage(page + 1)}><ChevronRight size={16} /></button>
      </div>}
    </div>
  </div>
}

export default function Prices({ importMode, info, active, revision, onChange, notify }) {
  const [file, setFile] = useState(null)
  const [profiles, setProfiles] = useState({})
  const [supplier, setSupplier] = useState('')
  const [columns, setColumns] = useState({})
  const [vat, setVat] = useState(false)
  const [margin, setMargin] = useState(info?.margen ?? '35')
  const [preview, setPreview] = useState(null)
  const [selection, setSelection] = useState(new Set())
  const [summary, setSummary] = useState(null)
  const [applied, setApplied] = useState(null)
  const [dialog, setDialog] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [mode,setMode] = useState('mantener')
  const [links,setLinks] = useState({})
  const stock = !!(columns.stock || columns.minimo)
  const pending = preview?.filas.filter(row => row.Pendiente && selection.has(row.Origen)).length
  const summarySeq = useRef(0)

  function reset() {
    summarySeq.current++
    setLinks({})
    setPreview(null)
    setSummary(null)
    setApplied(null)
    setError('')
  }
  useEffect(() => {
    if (info?.margen != null) setMargin(info.margen)
    reset()
  }, [info?.margen, info?.iva])

  useEffect(() => {
    if (!active) return
    let stale = false
    call('perfiles_precios').then(data => {
      if (!stale) setProfiles(data)
    }).catch(err => { if (!stale) notify(mensaje(err), true) })
    return () => { stale = true }
  }, [active, revision])

  async function run(action, task) {
    if (busy) return
    setBusy(action)
    setError('')
    try {
      await task()
    } catch (err) {
      if (dialog) setError(mensaje(err))
      else notify(mensaje(err), true)
    } finally {
      setBusy('')
    }
  }
  const [drag,setDrag] = useState(false)
  useEffect(()=>{
    if(!active) return
    const drop = e=>{setDrag(false);choose(e.detail)}
    window.addEventListener('lista-local',drop)
    return ()=>window.removeEventListener('lista-local',drop)
  })
  function choose(token) {
    run('choose', async () => {
      const next = token===undefined ? await call('elegir_lista_precios') : await call('leer_archivo_soltado',token)
      if (!next) return
      reset()
      const mapping = mapear(next, profiles, supplier)
      setMode(importMode)
      setFile(next)
      setColumns(mapping)
      if (validar(mapping)) setDialog('mapping')
    })
  }
  useEffect(() => {
    if (active && mode !== importMode) { reset(); setMode(importMode) }
  }, [active,importMode])
  function changeSupplier(value) {
    reset()
    setSupplier(value)
    if (file && Object.keys(profiles).some(p => p.toLowerCase() === value.trim().toLowerCase())) {
      setColumns(mapear(file, profiles, value))
    }
  }
  function analyze() {
    if (!file) return
    if (validar(columns)) return setDialog('mapping')
    run('analyze', async () => {
      reset()
      const next = await call('analizar_precios', file.id, supplier, columns, vat, margin, stock ? mode : 'mantener')
      setPreview(next)
      setSummary(next.resumen)
      setSelection(new Set(next.filas.map(r => r.Origen)))
    })
  }
  function link(row, target) {
    run('link', async () => {
      const choices = { ...links, [row.Origen]: target }
      const next = await call('analizar_precios', file.id, supplier, columns, vat, margin, stock ? mode : 'mantener', choices)
      setPreview(next)
      setLinks(choices)
      setSummary(await call('resumir_precios', next.id, Array.from(selection)))
    })
  }
  async function select(next) {
    const request = ++summarySeq.current
    setSelection(next)
    setSummary(null)
    try {
      const result = await call('resumir_precios', preview.id, Array.from(next))
      if (request === summarySeq.current) setSummary(result)
    } catch (err) {
      if (request === summarySeq.current) {
        reset()
        notify(mensaje(err), true)
      }
    }
  }
  function confirm() {
    run(dialog, async () => {
      if (dialog === 'undo') {
        const lote = await call('deshacer_precios')
        reset()
        notify('Se revirtió el lote ' + lote + '.')
      } else {
        const result = await call('aplicar_precios', preview.id, Array.from(selection))
        setApplied(result)
        notify('Precios actualizados. Se guardó el reporte de Excel.')
      }
      setDialog('')
      onChange()
    })
  }
  const close = () => { setDialog(''); setError('') }
  const loading = !!busy
  return <section className={'workspace prices'+(drag?' dragging':'')} onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={e=>{if(!(e.relatedTarget instanceof Node) || !e.currentTarget.contains(e.relatedTarget))setDrag(false)}} onDrop={e=>{e.preventDefault();setDrag(false)}}>
    <header className="page-head">
      <div><h1>Actualizar precios</h1><p>Compará los costos y elegí qué cambios aplicar.</p></div>
      <div className="flex gap-2">
        <button className="btn" disabled={loading} data-action="undo" onClick={() => setDialog('undo')} title="Deshacer última actualización">
          <Undo2 size={16} /><span>Deshacer<span className="price-wide"> última actualización</span></span>
        </button>
        <button className="btn" disabled={loading} data-action="reports" onClick={() => run('reports', () => call('abrir_reportes'))}>
          <FolderOpen size={16} />Abrir reportes
        </button>
      </div>
    </header>
    <PriceStats quantity={preview ? selection.size : null} summary={summary} />
    <div className="panel price-settings">
      <fieldset disabled={loading}>
        <button className={'price-file ' + (file ? 'loaded' : '')} onClick={()=>choose()} data-action="choose"
          title={file ? 'Cambiar archivo · ' + file.nombre : 'Elegir archivo'}>
          {busy === 'choose' ? <LoaderCircle className="animate-spin" size={21} /> :
            file ? <FileSpreadsheet size={21} /> : <Upload size={20} />}
          <span className="min-w-0">
            <strong className="block truncate">{file?.nombre || 'Elegir archivo'}</strong>
            <span>{file ? file.cantidad + ' filas · Cambiar archivo' : 'Excel, CSV o PDF'}</span>
          </span>
        </button>
        <Supplier name={supplier} change={changeSupplier} profiles={profiles} />
        <label className="field min-w-0">Margen
          <div className="input-control"><input inputMode="decimal" name="margen" value={margin}
            onChange={e => { reset(); setMargin(e.target.value) }} />%</div>
        </label>
        <label className="field price-tax">
          Sumar IVA
          <span><input type="checkbox" name="iva" checked={vat}
            onChange={e => { reset(); setVat(e.target.checked) }} />{info?.iva ?? '21'} %</span>
        </label>
      </fieldset>
      <div className="price-actions">
        <button className="btn" disabled={!file || loading} data-action="mapping" onClick={() => setDialog('mapping')}>
          <Columns3 size={16} />Opciones avanzadas
        </button>
        {stock && !applied && <Dropdown label="Modo de stock" options={Object.entries(modes)} value={mode}
          active={mode !== 'mantener'} onChange={value=>{if(!loading){reset();setMode(value)}}} />}
        {!!pending && !applied && <span className="status bajo">{pending} por resolver</span>}
        {file && !stock && !pending && !applied && <span className="price-hint truncate">{validar(columns) || 'Columnas asignadas'}</span>}
        {applied && <span className="price-hint truncate" title={applied.reporte}>Lote {applied.lote} · {applied.reporte}</span>}
        <button className={'btn ml-auto ' + (preview && !applied ? '' : 'primary')} disabled={!file || loading}
          data-action="analyze" onClick={analyze}>
          {busy === 'analyze' ? <LoaderCircle className="animate-spin" size={16} /> : <Search size={16} />}
          {preview ? 'Volver a analizar' : 'Analizar lista'}
        </button>
        <button className={'btn ' + (preview && !applied ? 'primary' : '')} disabled={loading || !!pending || !summary || !selection.size || !!applied}
          data-action="apply" onClick={() => setDialog('apply')}>
          <Check size={16} />{applied ? 'Lote aplicado' : 'Aplicar cambios'}
        </button>
      </div>
    </div>
    {loading && ["choose","analyze"].includes(busy) ? <div className="skeleton" /> : preview ? <PriceTable key={file.id} {...{ stock, link, preview, selection, applied }} busy={loading} changeSelection={select} /> :
      <div className="panel price-empty">
        <span className="empty-icon"><FileCheck2 size={25} /></span>
        <h2>{file ? 'Archivo cargado' : 'Vista previa de precios'}</h2>
        <p>{file ? 'Revisá las columnas, el margen y el IVA antes de analizar.' : 'Arrastrá un Excel, CSV o PDF acá para comparar los precios.'}</p>
        <button className="btn primary" disabled={loading} onClick={()=>file?analyze():choose()}>{file?'Analizar lista':'Elegir archivo'}</button>
      </div>}
    {active && dialog === 'mapping' && <Mapping {...{ file, profiles, supplier, columns, close }}
      done={(name, mapping, updated) => {
        if (supplier !== name || Object.keys(mapping).some(key => mapping[key] !== columns[key])) reset()
        setSupplier(name)
        setColumns(mapping)
        if (updated) { setProfiles(updated); notify('Perfil del proveedor guardado.') }
        close()
      }} />}
    {active && (dialog === 'apply' || dialog === 'undo') &&
      <Confirmation mode={stock?mode:"mantener"} undo={dialog === 'undo'} quantity={selection.size} busy={loading} {...{ confirm, error, close }} />}
  </section>
}
