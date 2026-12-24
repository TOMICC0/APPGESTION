import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Moon, Sun } from 'lucide-react'
import { Toaster, toast } from 'sonner'
import { call, mensaje } from './bridge'
import { palette, swatches } from './palette'

export const defaultVisuals = {
  tema: 'dark', densidad: 'comoda', acento: swatches[0][1],
  subtitulo: 'Precios y Stock', logo: null,
}
const Theme = createContext(null)
export const useTheme = () => useContext(Theme)
const system = window.matchMedia('(prefers-color-scheme: dark)')

export function ThemeProvider({ initial, children }) {
  const [design, setDesign] = useState(initial ?? defaultVisuals)
  const [systemDark, setSystemDark] = useState(system.matches)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const pending = useRef({})
  const writing = useRef(false)
  const dark = design.tema === 'system' ? systemDark : design.tema === 'dark'
  const brand = design.comercio?.trim() && design.comercio.trim() !== 'Mi comercio'
    ? design.comercio.trim() : 'Gestor Pro'

  useEffect(() => {
    const changed = e => setSystemDark(e.matches)
    system.addEventListener('change', changed)
    return () => system.removeEventListener('change', changed)
  }, [])

  useLayoutEffect(() => {
    const root = document.documentElement
    root.dataset.theme = dark ? 'dark' : 'light'
    root.dataset.density = design.densidad
    for (const [name, value] of Object.entries(palette(design.acento, dark))) {
      root.style.setProperty(name, value)
    }
  }, [dark, design.acento, design.densidad])

  // El puente trabaja en varios hilos. Enviar un solo cambio a la vez y combinar
  // las teclas o movimientos de color que lleguen mientras SQLite responde.
  const flush = useCallback(async () => {
    if (writing.current) return
    writing.current = true
    setSaving(true)
    setError('')
    try {
      while (Object.keys(pending.current).length) {
        const patch = pending.current
        pending.current = {}
        try {
          await call('guardar_diseno', patch, false)
        } catch (e) {
          pending.current = { ...patch, ...pending.current }
          const detail = mensaje(e)
          setError(detail)
          toast.error('No se pudo guardar el diseño. ' + detail)
          break
        }
      }
    } finally {
      writing.current = false
      setSaving(false)
    }
  }, [])
  const update = useCallback(patch => {
    if (!initial) return
    setDesign(old => ({ ...old, ...patch }))
    Object.assign(pending.current, patch)
    if (patch.comercio !== undefined && !patch.comercio.trim()) pending.current.comercio = 'Mi comercio'
    return flush()
  }, [initial, flush])

  return <Theme.Provider value={{ design, brand, dark, update, saving, error, retry: flush }}>
    {children}
    <Toaster position="bottom-right" theme={dark ? 'dark' : 'light'} richColors closeButton duration={3000} />
  </Theme.Provider>
}

export function ThemeSwitch() {
  const { dark, update, design } = useTheme()
  const label = dark ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'
  const Icon = dark ? Sun : Moon
  return <button type="button" aria-label={label} title={label + (design.tema === 'system' ? ' · Sigue al sistema' : '')}
    className="icon-button quick-theme" onClick={() => update({ tema: dark ? 'light' : 'dark' })}>
    <Icon size={17} />
  </button>
}

export function HeaderBrand() {
  const { brand } = useTheme()
  return <span className="header-brand truncate" title={brand}>{brand}</span>
}

export function BrandLogo() {
  const { design, brand } = useTheme()
  return design.logo ? <img alt={'Logo de ' + brand} className="logo" src={design.logo} />
    : <span className="logo" aria-hidden="true">{Array.from(brand)[0].toLocaleUpperCase('es-AR')}</span>
}
