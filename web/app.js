const find = selector => document.querySelector(selector)
const form = find('#settings')
const controls = form.elements
const canvas = find('#preview')
const context = canvas.getContext('2d')
const exportButton = find('#export')
const presetLabels = {test: 'Test piece', 'business-card': 'US business card', '4x6': '4 × 6 in', '5x7': '5 × 7 in', a2: 'US A2 card'}
const plateFields = {
  'male-base': 'Raised plate base', 'female-base': 'Recessed plate base',
  depth: 'Raised relief height', 'recess-depth': 'Recess depth', clearance: 'Relief clearance per side',
  'vertical-gap': 'Extra recess depth', bevel: 'Relief bevel', border: 'Plate border'
}
const trayFields = {
  'paper-clearance': 'Paper clearance per side', 'plate-clearance': 'Plate clearance per side',
  'wall-height': 'Rim height', 'wall-width': 'Rim width', notch: 'Finger notch diameter',
  'paper-gap': 'Paper thickness estimate'
}
let config
let artwork
let artworkRequest = 0
let busy = false
let feedback = ''
const mm = new Intl.NumberFormat('en-US', {maximumFractionDigits: 3})
const dimensions = (w, h) => `${mm.format(w)} × ${mm.format(h)} mm`
const length = value => `${mm.format(value)} mm`

function setup() {
  for (const [key, [w, h]] of Object.entries(config.presets)) {
    controls.size.add(new Option(`${presetLabels[key]} · ${mm.format(w)} × ${mm.format(h)} mm`, key))
  }
  controls.size.add(new Option('Custom size', 'custom'))
  controls.size.value = 'business-card'
  for (const vertical of ['top', 'middle', 'bottom']) {
    for (const horizontal of ['left', 'center', 'right']) {
      const label = vertical === 'middle' && horizontal === 'center' ? 'Center' :
        `${vertical[0].toUpperCase() + vertical.slice(1)} ${horizontal}`
      controls.align.add(new Option(label, `${vertical}-${horizontal}`))
    }
  }
  controls.align.value = 'middle-center'
  for (const [selector, fields] of [['#plate-fields', plateFields], ['#tray-fields .fields', trayFields]]) {
    for (const [key, title] of Object.entries(fields)) {
      const label = document.createElement('label')
      label.textContent = `${title} (mm)`
      const input = document.createElement('input')
      Object.assign(input, {type: 'number', name: key, min: 0, max: 1000, step: 'any', required: true})
      input.value = config.defaults[key] ?? config.defaults.base
      label.append(input)
      find(selector).append(label)
    }
  }
}

function settings() {
  const selected = {
    size: controls.size.value === 'custom' ? 'test' : controls.size.value,
    orientation: controls.orientation.value, fit: controls.fit.value, align: controls.align.value,
    'no-tray': !controls.tray.checked,
    margin: ['top', 'right', 'bottom', 'left'].map(key => controls[key].valueAsNumber)
  }
  for (const key of ['width', 'height', ...Object.keys(plateFields), ...Object.keys(trayFields)]) {
    if (!controls[key].matches(":disabled")) selected[key] = controls[key].valueAsNumber
  }
  return selected
}

function layout(s) {
  let [w, h] = config.presets[s.size]
  if (s.orientation === 'landscape') [w, h] = [Math.max(w, h), Math.min(w, h)]
  if (s.orientation === 'portrait') [w, h] = [Math.min(w, h), Math.max(w, h)]
  w = s.width ?? w
  h = s.height ?? h
  const [top, right, bottom, left] = s.margin
  const area = {x: left, y: top, w: w - left - right, h: h - top - bottom}
  const border = s.border
  const tray = !s['no-tray']
  const recess = s['recess-depth'] + s['vertical-gap']
  const rim = tray ? s['wall-height'] : 0
  const floor = s['female-base']
  const bases = floor + s['male-base']
  const interference = Math.max(0, s.depth - recess)
  const empty = Math.max(floor + rim, bases + interference)
  const loaded = tray ? Math.max(floor + rim, bases + interference + s['paper-gap']) : null
  const opening = tray ? s['paper-clearance'] : 0
  const nestingInset = tray ? opening - s['plate-clearance'] : border
  let art
  if (artwork && area.w > 0 && area.h > 0) {
    const ratio = artwork.image.width / artwork.image.height
    let artWidth = area.w
    let artHeight = area.h
    if (s.fit === 'contain') {
      artWidth = Math.min(area.w, area.h * ratio)
      artHeight = artWidth / ratio
    } else if (s.fit === 'actual') {
      artWidth = artwork.width
      artHeight = artwork.height
    }
    const [vertical, horizontal] = s.align.split('-')
    art = {
      w: artWidth, h: artHeight,
      x: left + (area.w - artWidth) * {left: 0, center: .5, right: 1}[horizontal],
      y: top + (area.h - artHeight) * {top: 0, middle: .5, bottom: 1}[vertical]
    }
  }
  let error = ''
  if (!form.checkValidity()) error = 'Enter valid dimensions in the highlighted fields.'
  else if (Math.min(area.w, area.h) <= 0) error = 'Reduce the margins so there is room for artwork.'
  else if (!(recess > 0 && recess < floor && s['male-base'] > 0)) error = 'The recess must be positive and shallower than the recessed plate base. Both bases must be positive.'
  else if (!(s.depth > s.bevel && border > s.clearance)) error = 'Relief height must exceed bevel, and plate border must exceed relief clearance.'
  else if (tray && (!(opening > 0 && s['plate-clearance'] > 0 && s['wall-width'] > 0 &&
    s['paper-gap'] > 0 && rim > s['paper-gap']) || s.notch >= w ||
    border < opening + s['wall-width'] || s['plate-clearance'] >= opening + border)) {
    error = 'Check the tray settings. The rim and paper clearance must fit within the plate border, and the notch must be narrower than the paper.'
  } else if (tray && (w + 2 * nestingInset <= 0 || h + 2 * nestingInset <= 0)) {
    error = 'Reduce the plate clearance so the raised plate has room inside the tray.'
  }
  return {
    w, h, border, area, art, empty, loaded, error,
    fw: w + 2 * border, fh: h + 2 * border
  }
}

function paint(model) {
  const width = canvas.clientWidth
  const height = canvas.clientHeight
  const density = window.devicePixelRatio || 1
  canvas.width = width * density
  canvas.height = height * density
  context.scale(density, density)
  const {w, h, fw, fh, border, area, art} = model
  if (!(fw > 0 && fh > 0 && w > 0 && h > 0 && width > 32 && height > 32)) return
  const scale = Math.min((width - 38) / fw, (height - 38) / fh)
  context.translate((width - w * scale) / 2, (height - h * scale) / 2)
  const rect = (x, y, rw, rh, fill, stroke) => {
    if (fill) {
      context.fillStyle = fill
      context.fillRect(x * scale, y * scale, rw * scale, rh * scale)
    }
    context.strokeStyle = stroke
    context.strokeRect(x * scale, y * scale, rw * scale, rh * scale)
  }
  context.lineWidth = 2
  rect(-border, -border, fw, fh, '#d2d2d2', '#444444')
  rect(0, 0, w, h, '#ffffff', '#555555')
  if (art) {
    context.save()
    context.beginPath()
    context.rect(0, 0, w * scale, h * scale)
    context.clip()
    context.drawImage(artwork.image, art.x * scale, art.y * scale, art.w * scale, art.h * scale)
    context.restore()
  }
  if (area.w > 0 && area.h > 0) {
    context.setLineDash([5, 4])
    context.lineWidth = 4
    rect(area.x, area.y, area.w, area.h, null, '#ffffff')
    context.lineWidth = 2
    rect(area.x, area.y, area.w, area.h, null, '#333333')
  }
  if (!artwork) {
    context.textAlign = 'center'
    context.textBaseline = 'middle'
    context.font = '600 13px system-ui'
    context.fillStyle = '#444444'
    context.fillText('Add artwork', w * scale / 2, h * scale / 2, w * scale - 12)
  }
}

function render() {
  if (!config) return
  const custom = controls.size.value === 'custom'
  find('#custom-size').hidden = !custom
  controls.width.disabled = controls.height.disabled = custom === false
  controls.orientation.disabled = custom
  find('#tray-fields').disabled = !controls.tray.checked
  find('#tray-fields').hidden = !controls.tray.checked
  const selected = settings()
  if (custom) selected.orientation = ''
  const model = layout(selected)
  paint(model)
  const show = (id, message) => { find(id).textContent = message }
  show('#paper-dimensions', Number.isFinite(model.w + model.h) ? dimensions(model.w, model.h) : '—')
  show('#folder-dimensions', Number.isFinite(model.fw + model.fh) ? dimensions(model.fw, model.fh) : '—')
  show('#art-dimensions', model.art ? `≈ ${dimensions(model.art.w, model.art.h)}` : '—')
  show('#empty-thickness', Number.isFinite(model.empty) ? length(model.empty) : '—')
  show('#loaded-thickness', model.loaded !== null && Number.isFinite(model.loaded) ? `≈ ${length(model.loaded)}` : '—')
  const status = feedback || model.error || (!config.openscad ? 'OpenSCAD is needed to export. Install it, then refresh this page.' : '')
  show('#status', status)
  find('#status').hidden = !status
  exportButton.disabled = busy || !artwork || !config.openscad || !!model.error
  exportButton.textContent = busy ? 'Rendering with OpenSCAD…' : 'Export STL pair'
  return selected
}

function svgPixels(value) {
  const parts = value?.trim().match(/^([\d.]+)(px|mm|cm|in|pt|pc)?$/)
  if (!parts) return null
  return Number(parts[1]) * {px: 1, mm: 96 / 25.4, cm: 96 / 2.54, in: 96, pt: 96 / 72, pc: 16}[parts[2] ?? 'px']
}

async function decodeArtwork(svg) {
  const root = new DOMParser().parseFromString(svg, 'image/svg+xml').documentElement
  if (root.localName !== 'svg') throw new Error('Choose a valid SVG file.')
  const box = root.getAttribute('viewBox')?.trim().split(/[ ,]+/).map(Number)
  const boxRatio = box?.length === 4 && box[2] > 0 && box[3] > 0 ? box[2] / box[3] : null
  const physicalWidth = svgPixels(root.getAttribute('width'))
  const physicalHeight = svgPixels(root.getAttribute('height'))
  const nominalWidth = physicalWidth ?? (physicalHeight && boxRatio ? physicalHeight * boxRatio : box?.[2])
  const nominalHeight = physicalHeight ?? (physicalWidth && boxRatio ? physicalWidth / boxRatio : box?.[3])
  const ratio = (nominalWidth || 300) / (nominalHeight || 150)
  const surface = document.createElement('canvas')
  surface.width = Math.max(1, Math.round(1200 * Math.min(1, ratio)))
  surface.height = Math.max(1, Math.round(1200 * Math.min(1, 1 / ratio)))
  // Give viewBox-only SVGs an explicit viewport for consistent image rendering.
  if (!boxRatio) root.setAttribute('viewBox', `0 0 ${nominalWidth || 300} ${nominalHeight || 150}`)
  root.setAttribute('width', surface.width)
  root.setAttribute('height', surface.height)
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(root)], {type: 'image/svg+xml'}))
  const image = new Image()
  image.src = url
  try {
    await image.decode()
  } finally {
    URL.revokeObjectURL(url)
  }
  const painter = surface.getContext('2d', {willReadFrequently: true})
  painter.drawImage(image, 0, 0, surface.width, surface.height)
  const pixels = painter.getImageData(0, 0, surface.width, surface.height).data
  let left = surface.width, right = -1, top = surface.height, bottom = -1
  for (let y = 0; y < surface.height; y++) {
    for (let x = 0; x < surface.width; x++) {
      if (pixels[4 * (y * surface.width + x) + 3] > 24) {
        left = Math.min(left, x)
        right = Math.max(right, x)
        top = Math.min(top, y)
        bottom = Math.max(bottom, y)
      }
    }
  }
  if (right < left) throw new Error('No visible artwork was found in this SVG.')
  const cropped = document.createElement('canvas')
  cropped.width = right - left + 1
  cropped.height = bottom - top + 1
  const silhouette = cropped.getContext('2d')
  silhouette.drawImage(surface, -left, -top)
  silhouette.globalCompositeOperation = 'source-in'
  silhouette.fillStyle = '#333333'
  silhouette.fillRect(0, 0, cropped.width, cropped.height)
  return {
    image: cropped,
    width: (nominalWidth || 300) * cropped.width / surface.width * 25.4 / 96,
    height: (nominalHeight || 150) * cropped.height / surface.height * 25.4 / 96
  }
}

async function loadArtwork(read, name, applyPreset) {
  const request = ++artworkRequest
  try {
    const svg = await read()
    const preview = await decodeArtwork(svg)
    if (request !== artworkRequest) return
    artwork = {svg, name, ...preview}
    find('#file-name').textContent = name
    find('#file-label').textContent = 'Replace SVG'
    if (applyPreset) {
      controls.size.value = 'business-card'
      controls.orientation.value = ''
      controls.fit.value = 'stretch'
      controls.align.value = 'middle-center'
      controls.top.value = controls.bottom.value = 10.335
      controls.left.value = controls.right.value = 15.875
      controls.tray.checked = true
    }
    feedback = ''
  } catch (error) {
    if (request !== artworkRequest) return
    feedback = error.message || 'This SVG could not be previewed.'
  }
  render()
}

function loadFile(file) {
  if (!file) return
  loadArtwork(() => {
    if (file.size > 4 * 1024 * 1024) throw new Error('Choose an SVG under 4 MB.')
    return file.text()
  }, file.name, false)
}

try {
  const response = await fetch('/api/config')
  if (!response.ok) throw new Error()
  config = await response.json()
  setup()
  form.addEventListener('input', () => { feedback = ''; render() })
  find('#upload').addEventListener('change', event => {
    loadFile(event.target.files[0])
    event.target.value = ''
  })
  const drop = find('#drop')
  drop.addEventListener('dragover', event => { event.preventDefault(); drop.classList.add('dragging') })
  drop.addEventListener('dragleave', () => drop.classList.remove('dragging'))
  drop.addEventListener('drop', event => {
    event.preventDefault()
    drop.classList.remove('dragging')
    loadFile(event.dataTransfer.files[0])
  })
  find('#sample').addEventListener('click', () => loadArtwork(async () => {
    const sample = await fetch('/sample.svg')
    if (!sample.ok) throw new Error('The sample SVG could not be loaded.')
    return sample.text()
  }, 'ice9-ai-logo.svg', true))
  form.addEventListener('submit', async event => {
    event.preventDefault()
    if (exportButton.disabled) return
    const current = artwork
    busy = true
    feedback = ''
    try {
      const selected = render()
      const result = await fetch('/api/export', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({svg: current.svg, settings: selected})
      })
      if (!result.ok) throw new Error((await result.json()).error)
      const url = URL.createObjectURL(await result.blob())
      const link = document.createElement('a')
      link.href = url
      link.download = `${current.name.replace(/\.svg$/i, '')}-embossing.zip`
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      feedback = 'Export ready. Check your downloads for the ZIP.'
    } catch (error) {
      feedback = error.message || 'Export failed.'
    } finally {
      busy = false
      render()
    }
  })
  new ResizeObserver(render).observe(canvas)
  render()
} catch {
  find('#status').textContent = 'The local embossing server could not load. Restart emboss_web.py and refresh this page.'
  find('#status').hidden = false
}
