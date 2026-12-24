export const swatches = [
  ['Índigo', '#6366f1'], ['Esmeralda', '#10b981'], ['Azul', '#2580ed'],
  ['Violeta', '#9458ef'], ['Ámbar', '#f59e0b'], ['Grafito', '#64748b'],
]

function channels(hex) {
  return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
}

function mix(color, target, amount) {
  const to = channels(target)
  return '#' + channels(color).map((from, i) =>
    Math.round(from + amount * (to[i] - from)).toString(16).padStart(2, '0')).join('')
}

function luminance(color) {
  const [r, g, b] = channels(color).map(channel => {
    const n = channel / 255
    return n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export function contrast(a, b) {
  const x = luminance(a), y = luminance(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

const black = '#000000', white = '#ffffff'
export function foreground(color) {
  return contrast(color, white) >= 4.5 ? white : black
}

// Aclarar u oscurecer solo lo necesario para que se lea sobre todas las superficies.
function legible(color, target, backgrounds, ratio) {
  for (let i = 0; i < 100; i += 2) {
    const candidate = mix(color, target, i / 100)
    if (backgrounds.every(bg => contrast(candidate, bg) >= ratio)) return candidate
  }
  return target
}

export function palette(color, dark) {
  const selected = /^#[a-f\d]{6}$/i.test(color) ? color : swatches[0][1]
  const accent = selected.toLowerCase() === '#6366f1' ? '#6264ef' : selected
  const ink = foreground(accent)
  const toward = ink === white ? black : white
  let hover = mix(accent, toward, 0.13)
  if (contrast(accent, hover) < 1.08) {
    const alternate = mix(accent, ink, 0.12)
    if (contrast(alternate, ink) >= 4.5) hover = alternate
  }
  const tint = dark ? white : black
  const base = dark ? '#111827' : white
  const soft = mix(base, accent, dark ? 0.15 : 0.10)
  const surfaces = [soft, base, dark ? '#202b3e' : '#e8eef7']
  return {
    '--accent': accent, '--accent-foreground': ink,
    '--accent-hover': hover, '--accent-soft': soft,
    '--accent-text': legible(accent, tint, surfaces, 4.6),
    '--accent-border': legible(accent, tint, surfaces, 3.1),
  }
}
