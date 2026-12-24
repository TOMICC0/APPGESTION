import test from 'node:test'
import assert from 'node:assert/strict'
import { contrast, palette, swatches } from '../src/palette.js'

for (const dark of [true, false]) {
  test('Contraste de acentos en modo ' + (dark ? 'oscuro' : 'claro'), () => {
    const colors = swatches.map(([, hex]) => hex)
    for (let i = 0; i < 4096; i++) {
      colors.push('#' + i.toString(16).padStart(3, '0').replace(/./g, byte => byte + byte))
    }
    for (const color of colors) {
      const p = palette(color, dark)
      for (const bg of [p['--accent'], p['--accent-hover']]) {
        assert.ok(contrast(bg, p['--accent-foreground']) >= 4.5, color + ' en botón')
      }
      for (const bg of [dark ? '#202b3e' : '#e8eef7', p['--accent-soft']]) {
        assert.ok(contrast(bg, p['--accent-text']) >= 4.5, color + ' en texto')
        assert.ok(contrast(bg, p['--accent-border']) >= 3, color + ' en borde')
      }
    }
  })
}
