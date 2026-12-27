import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import CaseArt from './CaseArt.jsx'
import Icon from './Icon.jsx'
import Evidence from './Evidence.jsx'
import Film from './Film.jsx'

const FILES = {
  ibm: ['Annual report', 'What were IBM’s inventory and current assets at the end of 2023?'],
  go: ['Release history', 'Which Go release was newest on March 1, 2025?'],
  brown: ['Court ruling', 'What did the Court decide in Brown v. Board of Education?'],
  rfc: ['Internet standard', 'What time step does RFC 6238 recommend for TOTP?'],
  fed: ['Federal Reserve', 'What is the current federal funds target range?'],
  'workers-finance': ['One search, three roles', 'Compare Cloudflare Workers for finance, engineering and security.'],
}
const ROLES = { '': 'General', finance: 'Finance', engineering: 'Engineering', security: 'Security' }
const base = import.meta.env.BASE_URL
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)')

function Office({ active }) {
  const movie = useRef(null)
  const [motion, setMotion] = useState(!reduceMotion.matches)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const onChange = () => setMotion(!reduceMotion.matches)
    reduceMotion.addEventListener('change', onChange)
    return () => reduceMotion.removeEventListener('change', onChange)
  }, [])
  useEffect(() => {
    const video = movie.current
    if (!video || failed) return
    if (motion && active) video.play().catch(e => { if (e.name !== 'AbortError') setMotion(false) })
    else video.pause()
  }, [motion, active, failed])
  return <>
    <div className="office" aria-hidden="true">
      {!failed && <video ref={movie} muted loop playsInline preload="none" onError={() => setFailed(true)}
        poster={base + 'office.webp'} src={base + 'office.mp4'} />}
    </div>
    {!failed && <button className="motion" aria-label={motion ? 'Pause animation' : 'Play animation'}
      onClick={() => setMotion(!motion)}><Icon size={15} name={motion ? 'pause' : 'play'} /></button>}
  </>
}

function Files({ examples, pick, recorded, startDemo }) {
  const files = examples?.filter(x => x.name)
  return <section className="files wrap" aria-labelledby="case-heading">
    <div className="files-title">
      <Icon name="folder" size={28} /><h2 id="case-heading">Case files</h2>
      <span className="rule" />
      <span className="keys"><Icon name="keyboard" size={19} />Press 1–6 to {recorded ? 'replay' : 'search'}</span>
      {startDemo && <button type="button" className="start-demo" onClick={startDemo} title="Present five steps with recorded searches"><Icon name="play" size={15} />Start demo</button>}
    </div>
    {!files ? <p role="status">Loading case files…</p> : !files.length ?
      <p role="alert">Couldn’t load the examples. Check the engine connection and <button className="link" onClick={() => location.reload()}>reload</button>.</p> :
      <ol className="folders">{files.map((x, i) => {
        const [name, prompt] = FILES[x.id] || [x.name, x.query]
        return <li key={x.id}><button className="folder" title={x.query} type="button" onClick={() => pick(x)}
          aria-keyshortcuts={String(i + 1)} disabled={recorded && !x.recorded}>
          <span className="folder-tab">Case {String(i + 1).padStart(2, '0')}</span>
          <span className="folder-face">
            <span className="folder-copy"><strong>{name}</strong><span>{prompt}</span></span>
            <CaseArt id={x.id} />
          </span>
        </button></li>
      })}</ol>}
  </section>
}

function Recents({ items, choose, clear }) {
  const panel = useRef(null)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return
    const outside = e => { if (!panel.current.contains(e.target)) setOpen(false) }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [open])
  return <div className="recents" ref={panel} onKeyDown={e => {
    if (e.key === 'Escape') { setOpen(false); panel.current.querySelector('button').focus() }
  }}>
    <button type="button" className="picker" aria-expanded={open} onClick={() => setOpen(!open)}>
      <Icon name="history" size={17} />Recent searches<Icon name="down" size={14} />
    </button>
    {open && <div className="recent-menu">
      {!items.length ? <p>No searches yet in this tab.</p> :
        <><p>Choose a question to edit</p>{items.map(x =>
          <button type="button" key={x.role + ':' + x.query} onClick={() => { choose(x); setOpen(false) }}>
            <small>{ROLES[x.role]}</small>{x.query}
          </button>)}
          <button type="button" className="clear-history" onClick={() => { clear(); setOpen(false) }}>Clear history</button></>}
    </div>}
  </div>
}

export default function Ask({ run, recorded, setRecorded, examples, active, guided, startDemo }) {
  const [query, setQuery] = useState('')
  const [role, setRole] = useState('')
  const [recents, setRecents] = useState([])
  const [note, setNote] = useState('')
  const box = useRef(null)
  const idle = run.state === 'idle'
  const running = run.state === 'running'
  useLayoutEffect(() => {
    if (!active || guided) return
    const fit = () => {
      box.current.style.height = 'auto'
      box.current.style.height = box.current.scrollHeight + 'px'
    }
    fit()
    addEventListener('resize', fit)
    return () => removeEventListener('resize', fit)
  }, [query, active, guided, idle])
  useEffect(() => { setNote('') }, [recorded])
  useEffect(() => {
    if (idle) { setQuery(''); setRole(''); setNote('') }
  }, [idle])

  function ask(q, r, replay = recorded) {
    q = q.trim()
    if (!q) return box.current.focus()
    const known = examples?.find(x => x.query === q && (x.role || '') === r)
    if (replay && !known?.recorded) {
      setNote('This question and role have no recording. Choose a case file or switch to live search.')
      return
    }
    setNote('')
    setRecents(list => [{ query: q, role: r }, ...list.filter(x => x.query !== q || x.role !== r)].slice(0, 8))
    run.start(q, r || null, replay ? known.id : null)
    scrollTo(0, 0)
  }
  function pick(x, replay = recorded) {
    if (guided) {
      run.start(x.query, x.role, x.id)
      run.skip()
      scrollTo(0, 0)
      return
    }
    setQuery(x.query)
    setRole(x.role || '')
    ask(x.query, x.role || '', replay)
  }
  useEffect(() => {
    if (!active || guided) return
    function key(e) {
      if (e.target.matches('input, textarea, select') || e.metaKey || e.ctrlKey || e.altKey || e.repeat) return
      const x = examples?.filter(x => x.name)[Number(e.key) - 1]
      if (x) pick(x)
      if (e.key === '/') { e.preventDefault(); box.current.focus(); box.current.select() }
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  })

  const readers = examples?.filter(x => x.role && x.query === run.query) || []
  if (guided) return <div className="guided">
    <h1 className="question wrap">{run.query}</h1>
    <Evidence key={run.startedAt} run={run} readers={readers} pick={pick} guided />
  </div>
  return <div className={idle ? 'desk' : 'investigation'}>
    <section className="hero">
      {idle && <Office active={active} />}
      <div className="wrap hero-contents">
        {idle ? <h1>
          <img className="logotype" alt="Horsepower" src={base + 'horsepower.png'} />
          <span>Search engine for AI agents</span>
        </h1> : <button className="back" type="button" onClick={run.reset}><Icon name="back" />All case files</button>}
        <form role="search" onSubmit={e => { e.preventDefault(); ask(query, role) }}>
          <div className="search-box">
            <Icon size={24} name="search" />
            <textarea ref={box} rows={1} maxLength={1000} aria-label="Question" value={query} enterKeyHint="search"
              placeholder={recorded ? 'Choose a recorded case below…' : 'What do you want to find?'}
              onChange={e => { setNote(''); setQuery(e.target.value) }} onKeyDown={e => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  ask(query, role)
                }
              }} />
            {query && <button type="button" className="clear" aria-label="Clear question" onClick={() => { setNote(''); setQuery(''); box.current.focus() }}><Icon name="close" /></button>}
            <button className="action" type="submit">{recorded ? 'Replay' : 'Search'}<Icon name={recorded ? 'play' : 'arrow'} size={19} /></button>
          </div>
          <div className="options">
            <label className="picker">
              <Icon name="reader" size={17} /><span>Search as</span><b>{ROLES[role]}</b><Icon name="down" size={14} />
              <select aria-label="Search as" value={role} onChange={e => { setNote(''); setRole(e.target.value) }}>
                {Object.entries(ROLES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
              </select>
            </label>
            <Recents items={recents} choose={x => { setNote(''); setQuery(x.query); setRole(x.role); box.current.focus() }} clear={() => setRecents([])} />
            {running && <button className="picker cancel" type="button" onClick={run.cancel}><Icon name="stop" size={15} />Cancel</button>}
          </div>
          {note && <p className="note" role="alert">{note} <button type="button" className="link" onClick={() => setRecorded(false)}>Use live search</button></p>}
        </form>
      </div>
    </section>
    {!idle && query.trim() !== run.query && <p className="wrap prior">Showing results for “{run.query}”</p>}
    {!idle && <Evidence key={run.startedAt} run={run} readers={readers} pick={pick} />}
    <Files examples={examples} pick={pick} recorded={recorded} startDemo={startDemo} />
    {idle && <Film search={q => { setRecorded(false); pick({ query: q }, false) }} />}
  </div>
}
