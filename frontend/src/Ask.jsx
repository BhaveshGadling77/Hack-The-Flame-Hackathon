import { useEffect, useRef, useState } from 'react'
import Field from './Field.jsx'
import { Words } from './Words.jsx'
import { count, seconds, site } from './useRun.js'

const CALLS = [['/find', 'find', 'which page?'], ['/inspect', 'inspect', 'which part?'], ['/open', 'open', 'send it']]

export default function Ask({ run, recorded, setRecorded, sample, examples }) {
  const [query, setQuery] = useState(run.query)
  const [role, setRole] = useState(run.role || '')
  const [shown, setShown] = useState(null)
  const box = useRef(null)
  useEffect(() => { // the box grows with the question, and again when the window changes
    const fit = () => {
      box.current.style.height = 'auto'
      box.current.style.height = `${box.current.scrollHeight}px`
    }
    fit()
    addEventListener('resize', fit)
    return () => removeEventListener('resize', fit)
  }, [query, run.state])

  const same = (q, r) => examples.find(x => x.query === q.trim() && (x.role || '') === r)
  const [note, setNote] = useState('')
  function ask(q, r) {
    if (!q.trim()) return box.current.focus()
    const known = same(q, r)
    if (recorded && !known?.recorded) return setNote('There is no recorded run of this question. Pick an example, or untick “Use recorded runs”.')
    setNote('')
    setShown(null)
    run.start(q.trim(), r || null, recorded ? known.id : null)
  }
  function pick(x) {
    setQuery(x.query)
    setRole(x.role || '')
    ask(x.query, x.role || '')
  }
  useEffect(() => { // 1 to 6 start an example, so the presenter needn't aim
    const key = e => {
      if (e.target.matches('input, textarea, select') || e.metaKey || e.ctrlKey || e.altKey) return
      const x = examples.filter(x => x.name)[Number(e.key) - 1]
      if (x) pick(x)
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  })
  const readers = examples.filter(x => x.role && x.query === run.query)
  const wire = shown && run.calls[shown]
  const searching = run.state === 'running' && !run.source
  const idle = run.state === 'idle'
  return <section className="ask">
    <div className="near">
      <form onSubmit={e => { e.preventDefault(); ask(query, role) }}>
        <textarea ref={box} rows={1} maxLength={1000} aria-label="Question" placeholder="What does your agent need to know?" value={query}
          onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(query, role) } }} />
        <div className="send">
          <label>Asked for <select value={role} onChange={e => setRole(e.target.value)}>
            <option value="">anyone</option><option>finance</option><option>engineering</option><option>security</option>
          </select></label>
          <label className="switch"><input type="checkbox" checked={recorded} onChange={e => setRecorded(e.target.checked)} />Use recorded runs</label>
          <button>Ask</button>
        </div>
      </form>
      {(note || run.error) && <p className="note" role="alert">{note || run.error}</p>}
      {idle ? <ul className="starts">{examples.filter(x => x.name).map(x => <li key={x.id}><button type="button" onClick={() => pick(x)}>
          <b>{x.name}</b><span>{x.role ? `“${x.query}”, asked for finance, engineering and security` : x.query}</span></button></li>)}</ul>
        : <>
          <div className="examples">
            {examples.filter(x => x.name).map(x => <button key={x.id} type="button" aria-pressed={run.query === x.query} onClick={() => pick(x)}>{x.name}</button>)}
            {readers.length > 1 && <span className="readers">for {readers.map(x => <button key={x.id} type="button" aria-pressed={(run.role || '') === x.role} onClick={() => pick(x)}>{x.role}</button>)}</span>}
          </div>
          <ol className="calls">{CALLS.map(([path, name, what]) => {
            const call = run.calls[path]
            return <li key={path}><button type="button" disabled={!call} aria-expanded={shown === path} className={run.asking === path ? 'busy' : call ? 'did' : ''}
              onClick={() => setShown(shown === path ? null : path)}>
              <b>{name}</b><span>{call ? `${count(call.tokens)} tokens` : what}</span><span>{call ? seconds(call.ms) : run.asking === path ? 'working' : ''}</span>
            </button></li>
          })}</ol>
          <Answer run={run} />
        </>}
    </div>
    <div className="web">
      {wire && <div className="wire">
        <button type="button" className="back" onClick={() => setShown(null)}>Back to the pages</button>
        <h2>The agent sends</h2><pre tabIndex={0}>POST {shown}{'\n'}{JSON.stringify(wire.request, null, 2)}</pre>
        <h2>Horsepower replies</h2><pre tabIndex={0}>{JSON.stringify(wire.reply, null, 2)}</pre>
      </div>}
      {searching && !wire && <Progress run={run} />}
      <Field run={run} sample={sample} hidden={Boolean(wire) || searching} />
    </div>
  </section>
}

function Answer({ run }) {
  const found = run.calls['/find']?.reply, piece = run.calls['/open']?.reply, first = found?.results?.[0]
  const wrong = [found, run.calls['/inspect']?.reply, piece].find(r => r?.error)?.error
  if (wrong) return <article className="answer"><h2>Horsepower says it could not read this</h2><p>{wrong.message}</p></article>
  if (found && !first) return <article className="answer"><h2>No source found</h2><p>It says so instead of guessing. Try naming the document, company or product.</p></article>
  if (!piece) return <article className="answer" />
  return <article className="answer" aria-live="polite">
    <a className="source" href={first.url} target="_blank" rel="noreferrer">{first.title}</a>
    <p className="facts"><span>{site(first.url)}</span><span>{first.date ? `dated ${first.date}` : 'no date given'}</span><span>trust {Math.round(first.trust * 100)} of 100</span></p>
    <p className="why">Why this page: {first.why}</p>
    <blockquote tabIndex={0}><Words text={piece.content} /></blockquote>
    {piece.warnings?.map(w => <p key={w.code + w.detail} className="note">{w.detail}</p>)}
    {found.results.length > 1 && <div className="also"><h3>Also offered</h3><ul>{found.results.slice(1).map(r => <li key={r.url}><a href={r.url} target="_blank" rel="noreferrer">{r.title}</a> {site(r.url)}</li>)}</ul></div>}
  </article>
}

function Progress({ run }) {
  const searches = {}
  run.progress.filter(e => e.what === 'search').forEach(e => { searches[e.name] = (searches[e.name] || 0) + e.count })
  const read = [...new Map(run.progress.filter(e => e.what === 'read').map(e => [e.url, e])).values()]
  const ranked = run.progress.findLast(e => e.what === 'rank')
  return <div className="progress" aria-live="off">
    <h2>{ranked ? 'Choosing the best source' : read.length ? 'Reading pages' : 'Looking for sources'}</h2>
    {Object.keys(searches).length > 0 && <p>{Object.entries(searches).map(([n, c]) => `${n}: ${c} results`).join(', ')}</p>}
    <ul>{read.slice(-12).map(e => <li key={e.url}><b>{site(e.url)}</b> {e.title}</li>)}</ul>
    {read.length > 0 && <p>{read.length} {read.length === 1 ? 'page' : 'pages'} read so far. The agent pays for none of this.</p>}
  </div>
}
