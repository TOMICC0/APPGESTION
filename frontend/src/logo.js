// SVG se abre como imagen aislada. Solo el PNG ya rasterizado llega a SQLite.
export async function logoPng(file) {
  if (!/\.(png|jpe?g|webp|svg)$/i.test(file.name)) {
    throw new Error('Elegí una imagen PNG, JPG, SVG o WebP.')
  }
  if (file.size > 8 * 1024 * 1024) throw new Error('Elegí un logo de hasta 8 MB.')
  const url = URL.createObjectURL(file)
  try {
    const image = new Image()
    image.src = url
    await image.decode()
    const w = image.naturalWidth, h = image.naturalHeight
    if (!w || !h || w * h > 40_000_000) throw new Error()
    const scale = Math.min(640 / w, 640 / h, /\.svg$/i.test(file.name) ? Infinity : 1)
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(w * scale))
    canvas.height = Math.max(1, Math.round(h * scale))
    const context = canvas.getContext('2d')
    context.imageSmoothingQuality = 'high'
    context.drawImage(image, 0, 0, canvas.width, canvas.height)
    return canvas.toDataURL('image/png')
  } catch {
    throw new Error('No se pudo leer el logo. Revisá la imagen o probá con un archivo más chico.')
  } finally {
    URL.revokeObjectURL(url)
  }
}
