import { useCallback, useEffect, useRef, useState } from 'react'

const EMPTY = {
  state: 'idle', query: '', role: null, calls: {}, asking: null, progress: [], source: null, usual: [], error: '',
  recording: null, recordedOn: '', skipped: false, startedAt: null, elapsedMs: 0,
}

function apply(run, e) {
  if (!e?.type || (e.type === 'call' && (!e.path || !e.reply))) throw new SyntaxError('Missing search data')
  if (Number.isFinite(e.at)) run = { ...run, elapsedMs: e.at }
  switch (e.type) {
    case 'asking': return { ...run, asking: e.path }
    case 'call': return { ...run, asking: null, calls: { ...run.calls, [e.path]: e } }
    case 'progress': return { ...run, progress: [...run.progress, e] }
    case 'page': return e.part === 'source' ? { ...run, source: e } : { ...run, usual: [...run.usual, e].sort((a, b) => a.place - b.place) }
    case 'failed': return { ...run, error: e.message || 'The search failed. Try another question.' }
    case 'done': return {
      ...run, state: 'done', asking: null,
      error: run.error || (run.calls['/find'] ? '' : 'No search data arrived. Try another case or run it again.'),
    }
    default: return run
  }
}

export const ORDINARY = 5 // full pages read the usual way, as in gui.py

/** Load a recording in full for the role comparison or pipeline. */
export async function finished(id, query) {
  const reply = await fetch(`/demo/recorded/${id}`)
  if (!reply.ok) return null
  const { on, events } = await reply.json()
  if (!Array.isArray(events)) return null
  const run = events.reduce(apply, { ...EMPTY, query, recording: id, recordedOn: on })
  return run.state === 'done' && !run.error ? run : null
}

async function* liveEvents(body) {
  if (!body) return
  let rest = ''
  const reader = body.pipeThrough(new TextDecoderStream()).getReader()
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    const lines = (rest + value).split('\n')
    rest = lines.pop()
    for (const line of lines) if (line.trim()) yield JSON.parse(line)
  }
  if (rest.trim()) yield JSON.parse(rest)
}

/** One question at a time: live from the engine, or played back from a recording at its real pace. */
export function useRun() {
  const [run, setRun] = useState(EMPTY)
  const active = useRef(null)
  useEffect(() => () => active.current?.abort(), [])
  const reset = useCallback(() => {
    active.current?.abort()
    active.current = null
    setRun(EMPTY)
  }, [])
  const skip = useCallback(() => active.current?.skip(), [])

  const start = useCallback(async (query, role, recording = null) => {
    active.current?.abort()
    const controller = new AbortController()
    const { signal } = controller
    let next = { ...EMPTY, state: 'running', query, role, recording, startedAt: performance.now() }
    let wake
    active.current = {
      abort() { controller.abort(); wake?.() },
      skip() {
        if (!recording) return
        next = { ...next, skipped: true }
        wake?.()
      },
    }
    setRun(next)
    try {
      const reply = recording
        ? await fetch(`/demo/recorded/${recording}`, { signal })
        : await fetch('/demo/ask', { method: 'POST', body: JSON.stringify({ query, role }), signal })
      if (signal.aborted) return
      if (!reply.ok) {
        const reason = await reply.json().catch(() => null)
        throw new Error(reason?.error?.message || reason?.error || `The server returned ${reply.status}. Please try again.`)
      }
      if (recording) {
        const { on, events } = await reply.json()
        if (signal.aborted) return
        if (!Array.isArray(events) || !events.length) throw new Error('This recording is empty. Choose another case or try live search.')
        next = { ...next, recordedOn: on, startedAt: performance.now() }
        setRun(next)
        for (const e of events) {
          const wait = e.at - (performance.now() - next.startedAt)
          if (wait > 0 && !next.skipped) await new Promise(resolve => {
            const timer = setTimeout(resolve, wait)
            wake = () => { clearTimeout(timer); resolve() }
          })
          if (signal.aborted) return
          next = apply(next, e)
          if (!next.skipped || next.state === 'done') setRun(next)
          if (next.state === 'done') return
        }
      } else {
        for await (const e of liveEvents(reply.body)) {
          if (signal.aborted) return
          next = apply(next, e)
          setRun(next)
          if (next.state === 'done') return
        }
      }
      throw new Error(recording ? 'This recording is incomplete. Try another case.' : 'The connection closed before the search finished. Please retry.')
    } catch (e) {
      if (signal.aborted) return
      const error = e instanceof SyntaxError ? 'The server sent unreadable data. Please try again.'
        : e instanceof TypeError ? 'The engine can’t be reached. Check the connection and try again.'
        : e.message
      setRun({ ...next, state: 'done', asking: null, error: next.error || error })
    } finally {
      if (!signal.aborted) active.current = null
    }
  }, [])
  return { ...run, start, reset, cancel: reset, skip }
}

export const oursTokens = run => Object.values(run.calls).reduce((n, c) => n + c.tokens, 0)
export const usualTokens = run => run.usual.reduce((n, p) => n + p.tokens, 0)
export const count = n => n.toLocaleString('en-US')
export const seconds = ms => (ms < 100 ? '< 0.1 s' : `${(ms / 1000).toFixed(1)} s`)
export const site = url => { try { return new URL(url).hostname.replace(/^www\./, '') } catch { return url } }
