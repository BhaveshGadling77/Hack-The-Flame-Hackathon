import { useCallback, useRef, useState } from 'react'

const EMPTY = { state: 'idle', query: '', calls: {}, asking: null, progress: [], source: null, usual: [], error: '', recordedOn: '' }

function apply(run, e) {
  switch (e.type) {
    case 'asking': return { ...run, asking: e.path }
    case 'call': return { ...run, asking: null, calls: { ...run.calls, [e.path]: e } }
    case 'progress': return { ...run, progress: [...run.progress, e] }
    case 'page': return e.part === 'source' ? { ...run, source: e } : { ...run, usual: [...run.usual, e].sort((a, b) => a.place - b.place) }
    case 'failed': return { ...run, error: e.message }
    case 'done': return { ...run, state: 'done', asking: null }
    default: return run
  }
}

export const ORDINARY = 5 // full pages read the usual way, as in gui.py

/** A whole recorded run at once, for the first screen. */
export async function finished(id, query) {
  const reply = await fetch(`/demo/recorded/${id}`)
  if (!reply.ok) return null
  return (await reply.json()).events.reduce(apply, { ...EMPTY, query })
}

/** One question at a time: live from the engine, or played back from a recording at its real pace. */
export function useRun() {
  const [run, setRun] = useState(EMPTY)
  const stop = useRef(null)

  const start = useCallback(async (query, role, recording) => {
    stop.current?.abort()
    const mine = (stop.current = new AbortController())
    const put = e => { if (!mine.signal.aborted) setRun(r => apply(r, e)) }
    setRun({ ...EMPTY, state: 'running', query, role })
    try {
      if (recording) {
        const reply = await fetch(`/demo/recorded/${recording}`, { signal: mine.signal })
        if (!reply.ok) throw new Error((await reply.json()).error)
        const { on, events } = await reply.json()
        setRun(r => ({ ...r, recordedOn: on }))
        const began = performance.now()
        for (const e of events) {
          const wait = e.at - (performance.now() - began)
          if (wait > 0) await new Promise(ok => setTimeout(ok, wait))
          if (mine.signal.aborted) return
          put(e)
        }
        return
      }
      const reply = await fetch('/demo/ask', { method: 'POST', body: JSON.stringify({ query, role }), signal: mine.signal })
      if (!reply.ok) throw new Error((await reply.json()).error)
      const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader()
      let rest = ''
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        const lines = (rest + value).split('\n')
        rest = lines.pop()
        lines.filter(Boolean).forEach(x => put(JSON.parse(x)))
      }
      setRun(r => (mine.signal.aborted || r.state === 'done' ? r : { ...r, state: 'done', asking: null, error: 'The connection was cut before the run ended.' }))
    } catch (e) {
      if (!mine.signal.aborted) {
        const lost = e instanceof TypeError
        setRun(r => ({ ...r, state: 'done', asking: null, error: lost ? 'The engine can’t be reached. Check that it is running, or tick “Use recorded runs”.' : e.message }))
      }
    }
  }, [])
  return { ...run, start }
}

export const oursTokens = run => Object.values(run.calls).reduce((n, c) => n + c.tokens, 0)
export const usualTokens = run => run.usual.reduce((n, p) => n + p.tokens, 0)
export const count = n => n.toLocaleString('en-US')
export const seconds = ms => (ms < 100 ? 'under 0.1 s' : `${(ms / 1000).toFixed(1)} s`)
export const site = url => { try { return new URL(url).hostname.replace(/^www\./, '') } catch { return url } }
