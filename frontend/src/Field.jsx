import { useEffect, useRef, useState } from 'react'
import { ORDINARY, count, oursTokens, site, usualTokens } from './useRun.js'

const COLUMN = 26, GAP = 6 // in row heights: the width of a column of text, and the space beside it

/** Every page as its real lines of text, all at one scale. Yellow is what the agent was sent. */
export default function Field({ run: live, sample, hidden }) {
  const showing = live.state === 'idle' && sample
  const run = showing ? sample : live
  const canvas = useRef(null)
  const swept = useRef(null) // the run whose scan has been shown
  const [size, setSize] = useState([0, 0])
  useEffect(() => {
    const seen = new ResizeObserver(([e]) => setSize([e.contentRect.width, e.contentRect.height]))
    seen.observe(canvas.current)
    return () => seen.disconnect()
  }, [])

  const { source, usual } = run
  const within = source && usual.some(p => p.url === source.url)
  const pages = usual.map(p => (source && p.url === source.url ? { ...p, lit: source.lit } : p))
  const drawn = source && !within ? [source, ...pages] : pages
  const old = usualTokens(run), ours = oursTokens(run)
  const readable = usual.filter(p => !p.failed).length

  useEffect(() => {
    const [w, h] = size, c = canvas.current, dpr = devicePixelRatio || 1
    if (!w || !h) return
    c.width = w * dpr
    c.height = h * dpr
    const rows = drawn.reduce((n, p) => n + p.rows.length + 6, 0)
    if (!rows) return c.getContext('2d').clearRect(0, 0, c.width, c.height)
    let pitch = Math.min(6, Math.sqrt((w * h) / (rows * (COLUMN + GAP))))
    const columns = p => Math.ceil(rows / Math.floor(h / p)) * (COLUMN + GAP) * p
    while (columns(pitch) > w && pitch > 0.3) pitch *= 0.985
    const per = Math.floor(h / pitch), wide = COLUMN * pitch
    const at = n => [Math.floor(n / per) * (COLUMN + GAP) * pitch, (n % per) * pitch]
    const layer = (color, light) => {
      const sheet = document.createElement('canvas')
      sheet.width = c.width
      sheet.height = c.height
      const g = sheet.getContext('2d')
      g.scale(dpr, dpr)
      g.fillStyle = color
      const lit = []
      let start = 0
      for (const p of drawn) {
        p.rows.forEach((len, i) => { const [x, y] = at(start + i); g.fillRect(x, y, Math.max(1, (wide * len) / 100), pitch * 0.55) })
        if (light) p.lit.forEach(i => lit.push([...at(start + i), p.rows[i]]))
        start += p.rows.length + 6
      }
      const tall = Math.max(4, pitch * 0.9)
      g.fillStyle = '#ffe600'
      for (const [x, y, len] of lit) g.fillRect(x - 1, y - (tall - pitch * 0.55) / 2, Math.max(6, (wide * len) / 100) + 2, tall)
      return sheet
    }
    const before = layer('#8592d6', false), after = layer('#46539a', true)
    // before the scan, and after it
    const over = c.getContext('2d')
    const done = run.state === 'done'
    const show = part => {
      const x = Math.round(part * c.width)
      over.clearRect(0, 0, c.width, c.height)
      if (x > 0) over.drawImage(after, 0, 0, x, c.height, 0, 0, x, c.height)
      if (x < c.width) over.drawImage(before, x, 0, c.width - x, c.height, x, 0, c.width - x, c.height)
      if (part > 0 && part < 1) { over.fillStyle = '#ffe600'; over.fillRect(x, 0, 2 * dpr, c.height) }
    }
    if (!done || swept.current === run.source || matchMedia('(prefers-reduced-motion: reduce)').matches) return show(done ? 1 : 0)
    let frame, began
    const step = now => {
      began ??= now
      const part = Math.min(1, (now - began) / 1300)
      show(part)
      if (part < 1) frame = requestAnimationFrame(step)
      else swept.current = run.source
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [size, run.source, run.usual, run.state])

  return <figure className="field" hidden={hidden}>
    <figcaption>
      <p className="old">{old > 0 && <><strong>{count(old)}</strong> tokens to read {readable === ORDINARY ? `the first ${ORDINARY} search results` : `${readable} of the first ${ORDINARY} search results`} in full{run.state === 'running' && ', still counting'}</>}</p>
      <p className="new">{ours > 0 && <><strong>{count(ours)}</strong> tokens from Horsepower, {run.state === 'running' && !run.calls['/open'] ? 'so far' : 'all three replies'}</>}</p>
    </figcaption>
    <canvas ref={canvas} role="img" aria-label={old ? `Search results drawn as lines of text, ${count(old)} tokens in all. The few lines Horsepower sent are lit.` : 'Nothing drawn yet'} />
    {drawn.length > 0 && <ul>
      {source && !within && <li className="lit">{site(source.url)}, {count(source.tokens)} tokens, the page Horsepower quotes from (not counted above)</li>}
      {pages.map(p => <li key={p.place} className={p.lit.length ? 'lit' : ''}>{site(p.url)}{p.failed ? ', could not be read' : `, ${count(p.tokens)} tokens`}</li>)}
    </ul>}
    {showing && <p className="hint">From a recorded run: “{sample.query}” Every line is a line of a real page. The lit ones are what the agent was sent.</p>}
    {run.recordedOn && <p className="hint">Recorded on {run.recordedOn}, played at its real speed.</p>}
  </figure>
}
