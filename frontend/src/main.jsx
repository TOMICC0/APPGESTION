import { useDeferredValue, useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowRight, Boxes, ChevronRight, LoaderCircle, Command, History,
  LayoutDashboard, PanelLeft, Plus, RefreshCw, Search, Settings2,
  ShoppingCart, Tags, TriangleAlert, X, Store, Database,
} from 'lucide-react'
import '@fontsource-variable/inter/index.css'
import './styles.css'
import { call, invalidate, inicial, mensaje } from './bridge'
import { toast } from 'sonner'
import { AnimatePresence, motion, MotionConfig } from 'framer-motion'
import { Modal } from './Controls'
import Inventory from './Inventory'
import ProductForms from './ProductForms'
import Home from './Home'
import Prices from './Prices'
import Checkout from './Checkout'
import HistoryView from './History'
import Settings, { Updates } from './Settings'
import './light.css'
import './v5.css'
import { ThemeProvider, ThemeSwitch, BrandLogo, HeaderBrand, useTheme } from './Theme'
import './surfaces.css'
import './appearance.css'
import { OperatorSwitch } from './Operators'

import { UsersRound, Wallet, FileInput, Download } from 'lucide-react'
import Customers from './Customers'
import Shift from './Shift'
import './commercial.css'

const sections = [
  ['Inicio', LayoutDashboard],
  ['Actualizar Precios', Tags],
  ['Inventario', Boxes],
  ['Caja Rápida', ShoppingCart],
  ['Historial', History],
  ['Clientes', UsersRound],
  ['Configuración', Settings2],
]
const transition = {initial:{opacity:0,y:5},animate:{opacity:1,y:0},transition:{duration:.16}}
const empty = { productos: [], resumen: null, cantidad: 0, pagina: 1, paginas: 1 }

const allowed = (session, name) => !!session?.activo && (session.admin || ['Inventario', 'Caja Rápida', 'Historial', 'Clientes'].includes(name))

function Sidebar({ active, navigate, command, summary, error, compact, session }) {
  const { design, brand } = useTheme()
  const store = design.comercio?.trim() || 'Mi comercio'
  return <aside className="sidebar">
    <div className="brand">
      <BrandLogo />
      <div className="nav-label min-w-0">
        <strong className="truncate" title={brand}>{brand}</strong>
        <span className="block truncate" title={design.subtitulo}>{design.subtitulo}</span>
      </div>
    </div>
    <button disabled={!session?.activo} className="cmd-trigger" aria-label="Buscar comandos" title="Comandos rápidos (Ctrl+K)" onClick={command}>
      <Search size={16} /><span className="nav-label">Buscar</span><kbd className="nav-label">Ctrl K</kbd>
    </button>
    <nav aria-label="Secciones">
      <p className="nav-label nav-heading">Menú principal</p>
      {sections.filter(([name]) => allowed(session, name)).map(([name, Icon]) =>
        <button key={name} title={compact ? name : undefined} aria-label={name}
          aria-current={active === name ? 'page' : undefined} onClick={() => navigate(name)}>
          {active === name && <motion.span layoutId="active-nav" className="active-nav" transition={{duration:.17}} />}
          <Icon size={18} /><span className="nav-label">{name}</span>
        </button>)}
    </nav>
    <div className="mt-auto">
      <div className="connection" title={error ? 'Sin conexión' : 'Inventario local'}>
        <Database size={15} />
        <span className="nav-label">{error ? 'Sin conexión' : summary ? 'Base local conectada' : 'Conectando…'}</span>
        <i className={error ? 'offline' : summary ? 'online' : ''} />
      </div>
      <div className="store">
        <span className="store-icon"><Store size={18} /></span>
        <div className="nav-label min-w-0"><strong className="truncate" title={store}>{store}</strong>
          <div className="sidebar-counts">
            <span>{summary ? summary.total + (summary.total === 1 ? ' producto' : ' productos') : 'Inventario local'}</span>
            {summary && <span>{summary.bajo + summary.agotado} en alerta</span>}
          </div>
        </div>
      </div>
    </div>
  </aside>
}

function Commands({ importList, exportOrder, openShift, debts, session, close, navigate, create, focusSearch, lowStock, refresh, notify, edit, sell }) {
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(0)
  const term = useDeferredValue(query.trim().toLowerCase())
  const [matches,setMatches] = useState([])
  useEffect(() => {
    setSelected(0)
    setMatches([])
    if (!term) return
    let live = true
    const timer = setTimeout(() => call('listar_productos',{buscar:term, limite:8}).then(r=>{
      if(live) setMatches(r.productos)
    }).catch(e=>notify(mensaje(e),true)),100)
    return ()=>{live=false;clearTimeout(timer)}
  },[term,notify])
  async function backup(){
    close()
    try { notify('Copia guardada · '+await call('crear_copia')) } catch(e){ notify(mensaje(e),true) }
  }
  const actions = [
    ['Buscar productos', Search, focusSearch], ['Nuevo producto', Plus, create],
    ['Ver stock bajo', TriangleAlert, lowStock],
    ['Cierre / Arqueo de caja',Wallet,openShift], ['Ver clientes con saldo pendiente',UsersRound,debts],
    ...(session.admin ? [['Importar lista con stock',FileInput,importList],['Exportar pedido de reposición',Download,()=>{close();exportOrder()}],['Crear backup ahora',Database,backup]]:[]), ['Actualizar datos', RefreshCw, ()=>{close();refresh()}],
    ...sections.filter(([name]) => allowed(session, name)).map(([name, icon]) => [name==='Caja Rápida'?'Ir a Caja Rápida':name, icon, () => navigate(name)]),
  ].filter(([name]) => (session.admin || !['Nuevo producto'].includes(name)) && name.toLowerCase().includes(term)).concat(matches.flatMap(p=>[
    ...(session.admin ? [[p.codigo+' · '+p.producto+' · Editar', Boxes, ()=>edit(p)]] : []),
    ...(p.stock_actual ? [[p.codigo+' · '+p.producto+' · Agregar a caja',ShoppingCart,()=>sell(p)]] : [])
  ]))
  function keys(e) {
    const count = actions.length
    if (!count) return
    if (e.key === 'Enter') {
      e.preventDefault()
      actions[selected]?.[2]()
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const next = (selected + (e.key === 'ArrowUp' ? -1 : 1) + count) % count
      setSelected(next)
      document.getElementById('command-' + next)?.scrollIntoView({ block: 'nearest' })
    }
  }
  return <Modal title="Comandos rápidos" onClose={close} className="command-panel">
    <div className="command-input"><Command size={18} />
      <input data-initial="" placeholder="Buscar una acción o sección…" aria-label="Comandos rápidos" value={query}
        onChange={e => { setQuery(e.target.value); setSelected(0) }} onKeyDown={keys} />
      <button onClick={close} aria-label="Cerrar" className="icon-button"><X size={18} /></button>
    </div>
    <div className="commands">
      {actions.map(([title, Icon, run], i) =>
        <button id={'command-' + i} className={i === selected ? 'focused' : ''} key={title}
          onMouseMove={() => setSelected(i)} onClick={run}>
          <Icon size={17} />{title}{i === selected && <ArrowRight className="ml-auto" size={16} />}
        </button>)}
      {!actions.length && <p className="p-4 text-slate-400">Sin coincidencias</p>}
    </div>
  </Modal>
}

function App() {
  const [active, setActive] = useState('Inicio')
  const [importMode,setImportMode] = useState('mantener')
  const [debts,setDebts] = useState(false)
  const [compact, setCompact] = useState(false)
  const [filters, setFilters] = useState(inicial)
  const deferredFilters = useDeferredValue(filters)
  const [session, setSession] = useState(null)
  const [info, setInfo] = useState(null)
  const [initialTab, setInitialTab] = useState('brand')
  const [databaseKey, setDatabaseKey] = useState(0)
  const [retry, setRetry] = useState(0)
  const [data, setData] = useState(empty)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [revision, setRevision] = useState(0)
  const [dialog, setDialog] = useState(null)
  const [pending,setPending] = useState(null)
  function setNotice(item) {
    if (!item) return toast.dismiss()
    if(item.error) toast.error(item.text)
    else toast.success(item.text)
  }
  const [exporting, setExporting] = useState(false)
  const search = useRef(null)
  const posSearch = useRef(null)
  const ticketSearch = useRef(null)
  const notify = useCallback((text, error = false) => setNotice({ text, error }), [])
  const refresh = useCallback(() => setRevision(x => x + 1), [])
  const reload = useCallback(()=>{invalidate();refresh()},[refresh])
  const update = useCallback(values => setFilters(old => ({ ...old, pagina: 1, ...values })), [])

  useEffect(() => {
    let stale = false
    Promise.all([call('informacion'), call('sesion')]).then(([meta, current]) => {
      if (!stale) {
        setSession(current)
        setInfo(meta)
        if (!current.admin) setActive('Caja Rápida')
        setError('')
      }
    }).catch(err => { if (!stale) setError(mensaje(err)) })
    return () => { stale = true }
  }, [retry])

  useEffect(() => {
    if (!info || !session?.activo) return
    let stale = false
    const timer = setTimeout(async () => {
      setLoading(true)
      try {
        const response = active === 'Inventario'
          ? await call('listar_productos', deferredFilters)
          : { ...empty, resumen: await call('resumen') }
        if (stale) return
        setData(response)
        setError('')
        if (deferredFilters.categoria && !response.resumen.categorias.includes(deferredFilters.categoria)) {
          update({ categoria: '' })
        }
      } catch (err) {
        if (!stale) { setData(empty); setError(mensaje(err)) }
      } finally {
        if (!stale) setLoading(false)
      }
    }, active === 'Inventario' && deferredFilters.buscar ? 100 : 0)
    return () => { stale = true; clearTimeout(timer) }
  }, [deferredFilters, revision, active, info, session, update])

  useEffect(() => {
    if (!info) return
    const timer = setInterval(() => {
      const today = new Date().toLocaleDateString('sv-SE')
      if (today !== info.hoy) {
        invalidate()
        setInfo(old => ({ ...old, hoy: today }))
        refresh()
      }
    }, 30000)
    return () => clearInterval(timer)
  }, [info?.hoy, refresh])


  useEffect(() => {
    function keydown(e) {
      if (!session?.activo) return
      if (/^F[1-6]$/.test(e.key) && !document.querySelector('dialog[open]')) {
        e.preventDefault()
        if(active==='Caja Rápida' && ['F2','F4'].includes(e.key)) return
        navigate(e.key==='F6'?'Configuración':sections[Number(e.key.slice(1))-1][0])
        return
      }
      if (!(e.ctrlKey || e.metaKey)) return
      if (dialog?.action !== 'commands' && document.querySelector('dialog[open]')) return
      if (e.key.toLowerCase() === 'k') {
        e.preventDefault()
        if (!dialog) setDialog({ action: 'commands' })
        else if (dialog.action === 'commands') setDialog(null)
      }
      if (e.key.toLowerCase() === 'f' && !dialog) {
        e.preventDefault()
        const target = active === 'Inventario' ? search.current
          : active === 'Caja Rápida' ? posSearch.current
          : active === 'Historial' ? ticketSearch.current
          : active === 'Actualizar Precios' ? document.querySelector('.price-toolbar input') : null
        if (target) { target.focus(); target.select() }
        else setDialog({action:'commands'})
      }
    }
    window.addEventListener('keydown', keydown)
    return () => window.removeEventListener('keydown', keydown)
  }, [dialog, active, session])

  const openShift = () => setDialog({action:'shift'})
  const importList = () => navigate('Actualizar Precios',true)
  function navigate(name, quick=false) {
    if (!allowed(session, name)) return
    setDialog(null)
    if (name==='Actualizar Precios') setImportMode(quick ? (data.resumen?.total>5?'sumar':'reemplazar') : 'mantener')
    setDebts(quick && name==='Clientes')
    setActive(name)
    if (name === active) reload()
  }
  function alertas(code = '') {
    update({ ...inicial, buscar: code, estado: 'critico' })
    navigate('Inventario')
  }
  function changeSession(next) {
    invalidate()
    if (next.activo?.id !== session?.activo?.id || session?.admin !== next.admin) {
      toast.dismiss()
      setDialog(null)
      setFilters(inicial)
      setData(empty)
      setPending(null)
      setError('')
      if (!allowed(next, active)) setActive('Caja Rápida')
    }
    setSession(next)
    refresh()
  }
  function restore(meta, next, tab = 'brand') {
    setInitialTab(tab)
    toast.dismiss()
    changeSession(next)
    setInfo(meta)
    setFilters(inicial)
    setDialog(null)
    setData(empty)
    setPending(null)
    setDatabaseKey(key => key + 1)
    refresh()
  }
  function open(action, product) {
    if (!session?.admin) return
    if (!info || error) {
      setDialog(null)
      setNotice({ text: error || 'Conectando al inventario…', error: true })
      return
    }
    setDialog({ action, product })
  }
  function undo(text, token) {
    if (!token) return notify(text)
    toast.success(text, {
      duration: 6000,
      action: { label: 'Deshacer', onClick: async () => {
        try {
          await call('deshacer_accion', token)
          refresh()
          notify('Acción deshecha.')
        } catch (err) { notify(mensaje(err), true) }
      } },
    })
  }
  function saved(text, created, token) {
    setDialog(null)
    undo(text, token)
    if (created) update({ ...inicial, buscar: created.codigo })
    else refresh()
  }
  async function exportOrder() {
    setExporting(true)
    try {
      const name = await call('exportar_pedido')
      if (name) setNotice({ text: 'Pedido guardado en ' + name })
    } catch (err) {
      setNotice({ text: mensaje(err), error: true })
    } finally {
      setExporting(false)
    }
  }
  const optimistic = (codigo,delta) => {
    const previous = data
    setData(old=>({...old,productos:old.productos.map(p=>{
      if(p.codigo!==codigo) return p
      const stock_actual=p.stock_actual+delta
      return {...p,stock_actual,estado:!stock_actual?'agotado':stock_actual<=p.stock_minimo?'bajo':'disponible'}
    })}))
    return ()=>setData(previous)
  }
  const shared = { info, revision, onChange: refresh, notify, session }
  return <ThemeProvider key={info ? databaseKey : "loading"} initial={info?.diseno}>
    <MotionConfig reducedMotion="user"><div className={'app ' + (compact ? 'collapsed' : '')}>
    <Sidebar {...{ session, active, navigate, error, compact }} summary={data.resumen}
      command={() => setDialog({ action: 'commands' })} />
    <main>
      <div className="topbar">
        <button className="icon-button" onClick={() => setCompact(!compact)} title={compact ? 'Expandir menú' : 'Contraer menú'}
          aria-label="Alternar menú lateral" aria-expanded={!compact}><PanelLeft size={17} /></button>
        <span className="divider" />
        <HeaderBrand /><ChevronRight size={14} className="text-slate-600" /><strong>{active}</strong>
        {info && active !== 'Configuración' && <button className="refresh" disabled={loading} onClick={reload}
          title="Actualizar desde la base local"><RefreshCw className={loading ? 'animate-spin' : ''} size={14} />Actualizar</button>}
        {session?.admin && <ThemeSwitch />}
        {session && <OperatorSwitch {...{ session, changeSession, notify }} />}
      </div>
      {info && !session?.activo ? <div className="empty">Elegí un perfil para comenzar.</div> : !info ? <div className="empty">
        {error ? <><TriangleAlert />{error}<button className="btn" onClick={() => setRetry(x => x + 1)}>Reintentar</button></>
          : <div className="skeleton" aria-label="Cargando comercio" />}
      </div> : <Updates key={databaseKey} info={info} notify={notify}>{version => <>
        <AnimatePresence initial={false}>
        {session.admin && active === 'Inicio' && <motion.div className="view" key="home" {...transition}><Home {...shared} replenish={p=>open('adjust',p)} navigate={navigate} alertas={alertas} /></motion.div>}
        </AnimatePresence>
        {session.admin && <motion.div key={'prices-' + session.activo.id} className="view" {...transition} animate={active === 'Actualizar Precios' ? transition.animate : transition.initial} hidden={active !== 'Actualizar Precios'}>
          <Prices importMode={importMode} {...shared} active={active === 'Actualizar Precios'} />
        </motion.div>}
        {active === 'Clientes' && <Customers key={session.activo.id+':'+debts} initialDebt={debts} {...shared}/>}
        {active === 'Inventario' && <motion.div className="view" {...transition}><Inventory key={session.activo.id} {...{ importList, undo, notify, refresh, session, filters, data, loading, error, open, update, search, exportOrder, exporting }} reload={reload} /></motion.div>}
        <motion.div className="view" {...transition} animate={active === 'Caja Rápida' ? transition.animate : transition.initial} hidden={active !== 'Caja Rápida'}>
          <Checkout openShift={openShift} key={session.activo.id} {...shared} pending={pending} consume={setPending} active={active === 'Caja Rápida'} search={posSearch} />
        </motion.div>
        <HistoryView key={'history-' + session.activo.id} {...shared} undo={undo}
          redo={ticket => { setPending(ticket); navigate('Caja Rápida') }} active={active === 'Historial'} search={ticketSearch} />
        {session.admin && <motion.div className="view" {...transition} animate={active === 'Configuración' ? transition.animate : transition.initial} hidden={active !== 'Configuración'}>
          <Settings initialTab={initialTab} {...shared} {...version} active={active === 'Configuración'} configure={setInfo} restore={restore} changeSession={changeSession} />
        </motion.div>}
      </>}</Updates>}
    </main>
    {dialog?.action === 'shift' ? <Shift close={()=>setDialog(null)} {...shared}/> :
      dialog?.action === 'commands' ? <Commands {...{openShift,exportOrder,importList}} debts={()=>navigate('Clientes',true)} session={session} close={() => setDialog(null)} navigate={navigate}
      edit={p=>open('edit',p)} sell={p=>{setPending(p.codigo);navigate('Caja Rápida')}} refresh={reload} notify={notify}
      focusSearch={() => { navigate('Inventario'); requestAnimationFrame(() => search.current?.focus()) }}
      lowStock={() => alertas()}
      create={() => { navigate('Inventario'); open('new') }} /> :
      dialog && <ProductForms margin={info.margen} again={text=>{notify(text);refresh()}} optimistic={optimistic} {...dialog} close={() => setDialog(null)} saved={saved}
        categories={data.resumen?.categorias ?? []} reasons={info.motivos} />}
  </div></MotionConfig></ThemeProvider>
}

createRoot(document.getElementById('root')).render(<App />)
