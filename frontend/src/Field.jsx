import { useEffect, useRef, useState } from 'react'
import { ORDINARY, count, oursTokens, site, usualTokens } from './useRun.js'

const COLUMN = 26, GAP = 6 // in row heights: the width of a column of text, and the space beside it

/** Every page as its real lines of text, all at one scale. Yellow is what the agent was sent. */
export default function Field({ run: live, sample }) {
  const showing = live.state === 'idle' && sample
  const run = showing ? sample : live
  const canvas = useRef(null)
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
    const g = c.getContext('2d')
    g.scale(dpr, dpr)
    const rows = drawn.reduce((n, p) => n + p.rows.length + 6, 0)
    if (!rows) return
    let pitch = Math.min(6, Math.sqrt((w * h) / (rows * (COLUMN + GAP))))
    const columns = p => Math.ceil(rows / Math.floor(h / p)) * (COLUMN + GAP) * p
    while (columns(pitch) > w && pitch > 0.3) pitch *= 0.985
    const per = Math.floor(h / pitch), wide = COLUMN * pitch
    const at = n => [Math.floor(n / per) * (COLUMN + GAP) * pitch, (n % per) * pitch]
    let start = 0
    const lit = []
    g.fillStyle = '#7482c8'
    for (const p of drawn) {
      p.rows.forEach((len, i) => {
        const [x, y] = at(start + i)
        g.fillRect(x, y, Math.max(1, (wide * len) / 100), pitch * 0.55)
      })
      p.lit.forEach(i => lit.push([...at(start + i), p.rows[i]]))
      start += p.rows.length + 6
    }
    const tall = Math.max(3.5, pitch * 0.9)
    g.fillStyle = '#ffe600'
    for (const [x, y, len] of lit) g.fillRect(x - 1, y - (tall - pitch * 0.55) / 2, Math.max(5, (wide * len) / 100) + 2, tall)
  }, [size, run.source, run.usual])

  return <figure className="field">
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
    {drawn.length === 0 && run.state === 'running' && <p className="hint">The full pages appear here once the answer is in.</p>}
  </figure>
}
