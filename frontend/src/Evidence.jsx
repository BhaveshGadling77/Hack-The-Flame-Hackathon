import { useEffect, useState } from 'react'
import { count, finished, seconds, site } from './useRun.js'
import Field from './Field.jsx'
import Icon from './Icon.jsx'
import { Words } from './Words.jsx'

const STEPS = [
  ['/find', 'Rank the sources'],
  ['/inspect', 'Locate the passage'],
  ['/open', 'Read the evidence'],
]

function Link({ result, children }) {
  if (!/^https?:\/\//i.test(result.url)) return children
  return <a href={result.url} target="_blank" rel="noreferrer">{children} <Icon size={15} name="external" /></a>
}

function Trace({ call, close }) {
  return <section className="wire">
    <div className="row">
      <h3>POST {call.path}</h3>
      <button type="button" onClick={close} aria-label="Close API details"><Icon name="close" /></button>
    </div>
    <h4>Request</h4><pre>{JSON.stringify(call.request, null, 2)}</pre>
    <h4>Response</h4><pre>{JSON.stringify(call.reply, null, 2)}</pre>
  </section>
}

function activity(e) {
  if (e.what === 'search') return `${e.name} returned ${e.count} results`
  if (e.what === 'chrome') return 'Rendering ' + site(e.url) + ' in Chrome'
  if (e.what === 'rank') return `Found ${e.found} pages and read ${e.read} before ranking`
  return (e.locked ? 'Access blocked at ' : 'Read ') + (e.title || site(e.url))
}

function Activity({ run }) {
  const reading = run.state === 'running' && !run.calls['/open']
  const log = <ol className="log">{run.progress.map((e, i) =>
    <li key={i}><time>{seconds(e.at)}</time><span>{activity(e)}</span></li>)}</ol>
  return reading ? <section className="waiting"><h2 role="status"><i className="pulse" />
    {run.asking === '/open' ? 'Opening the passage…' : run.asking === '/inspect' ? 'Inspecting the source…' : 'Checking sources…'}</h2>
    {log}</section> : run.progress.length > 0 && <details><summary>Search activity ({run.progress.length})</summary>{log}</details>
}

function EvidenceSheet({ run }) {
  const [copied, setCopied] = useState('')
  const results = run.calls['/find']?.reply.results || []
  const [source, ...others] = results
  const piece = run.calls['/open']?.reply
  const warnings = [...new Set(Object.values(run.calls).flatMap(c => (c.reply.warnings || []).map(w => w.detail || w.code)))]
  const problem = run.error || Object.values(run.calls).find(c => c.reply.error)?.reply.error.message
  const date = piece?.date || source?.date
  async function copy() {
    try {
      await navigator.clipboard.writeText(piece.content + '\n' + source.url)
      setCopied('Copied')
    } catch { setCopied('Select text to copy') }
  }
  useEffect(() => {
    if (!copied) return
    const timeout = setTimeout(() => setCopied(''), 2200)
    return () => clearTimeout(timeout)
  }, [copied])
  return <div className="report">
    {problem && <p role="alert" className="note">{problem}</p>}
    {warnings.map(w => <p key={w} className="note">{w}</p>)}
    {piece?.content && <article className="sheet">
      <div className="row">
        <h2>What the agent gets</h2>
        <button type="button" onClick={copy}><Icon name={copied === 'Copied' ? 'check' : 'copy'} size={16} />{copied || 'Copy with source'}</button>
      </div>
      <div className="quote"><Words text={piece.content} /></div>
    </article>}
    {source && <div className="origin">
      <div className="byline"><Link result={source}>{site(source.url)}</Link>
        {date && <time>{date}</time>}{Number.isFinite(source.trust) && <span title="The engine’s source rating, from 0 to 1">Trust {source.trust.toFixed(2)}</span>}</div>
      <h3>{source.title}</h3>{source.why && <p>{source.why}</p>}
    </div>}
    {!problem && !piece?.content && run.state === 'done' && <p className="note">
      {source ? 'The top source returned no readable passage.' : 'No source matched this question.'} Try adding a date, a publisher or a more specific term.</p>}
    {others.length > 0 && <details><summary>Other sources ({others.length})</summary>
      {others.map((x, i) => <div className="alternative" key={i}><Link result={x}>{x.title || site(x.url)}</Link><p>{x.why}</p></div>)}
    </details>}
    <Activity run={run} />
  </div>
}

function Roles({ readers, pick, run }) {
  const [saved, setSaved] = useState({})
  const recorded = Boolean(run.recording)
  const ids = readers.filter(x => x.recorded).map(x => x.id).join(',')
  useEffect(() => {
    if (!recorded || !ids) return
    let active = true
    for (const id of ids.split(',')) finished(id, run.query).then(r => {
      const source = r?.calls['/find']?.reply.results?.[0]
      if (active && source) setSaved(prev => ({ ...prev, [id]: source }))
    }).catch(() => {})
    return () => { active = false }
  }, [ids, recorded, run.query])
  return <section className="roles">
    <h2>{recorded ? 'One question, three sources' : 'Search the same words for another role'}</h2>
    <div>{readers.map(x => {
      const result = recorded && saved[x.id]
      return <button key={x.id} type="button" aria-pressed={run.role === x.role} onClick={() => pick(x)} disabled={recorded && !x.recorded}>
        <span>{x.role}</span>
        {result && <strong>{result.title.split(' · ')[0]}</strong>}
        <Icon name={run.role === x.role ? 'check' : 'arrow'} />
      </button>
    })}</div>
  </section>
}

export default function Evidence({ run, readers, pick, guided }) {
  const [selected, setSelected] = useState(null)
  const running = run.state === 'running'
  const call = run.calls[selected]
  const hasPage = run.source || run.usual.length > 0
  const ranked = run.progress.findLast(e => e.what === 'rank')
  return <section className="evidence wrap">
    <div className="context row">
      <span>{run.recording ? 'Recorded' : 'Live'} {run.recordedOn}{run.role && ' · ' + run.role}</span>
      {running && run.recording ? <button type="button" onClick={run.skip}><Icon name="skip" size={15}/>Skip to result</button>
        : !guided && <a href="#flow">How it works <Icon name="arrow" size={17}/></a>}
    </div>
    {readers.length > 1 && <Roles readers={readers} pick={pick} run={run} />}
    <div className="steps" aria-label="Agent API calls">
      {STEPS.map(([path, label]) => {
        const step = run.calls[path]
        return <button type="button" key={path} disabled={!step} className={run.asking === path ? 'busy' : ''}
          aria-expanded={selected === path} onClick={() => setSelected(selected === path ? null : path)}>
          <span><b>{path}</b>{step && <Icon name="code" size={17} />}</span>
          <strong>{label}</strong>
          <small>{step ? count(step.tokens) + ' tokens · ' + seconds(step.ms) : run.asking === path ? 'Running…' : running ? 'Waiting' : 'Skipped'}</small>
        </button>
      })}
    </div>
    <div className="evidence-grid">
      <EvidenceSheet run={run} />
      <aside>
        {call ? <Trace call={call} close={() => setSelected(null)} />
          : hasPage ? <Field run={run} /> : <div className="scan">
            <Icon name="document" size={36} />
            <h2>{ranked ? ranked.read + ' of ' + ranked.found + ' pages read' : 'Reading cost'}</h2>
            <p>{running ? 'When the agent gets its passage, you’ll see the matching lines in the source and the token cost of reading full pages.' : 'No page comparison available for this run.'}</p>
          </div>}
        {!call && Object.keys(run.calls).length > 0 && <p className="hint">Select any completed call to see its request and response.</p>}
      </aside>
    </div>
  </section>
}
