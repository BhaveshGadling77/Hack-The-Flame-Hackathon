import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import { finished, useRun } from './useRun.js'
import Ask from './Ask.jsx'
import Trick from './Trick.jsx'
import Flow from './Flow.jsx'
import Results from './Results.jsx'
import Icon from './Icon.jsx'

const VIEWS = { ask: 'Search', trick: 'Trick it', flow: 'How it works', results: 'Benchmarks' }
const here = () => Object.hasOwn(VIEWS, location.hash.slice(1)) ? location.hash.slice(1) : 'ask'
const DEMO = [
  ['ask', 'The annual report', 'ibm'],
  ['flow', 'How it works', 'ibm'],
  ['ask', 'One search, three roles', 'workers-finance'],
  ['trick', 'Hidden instructions'],
  ['results', 'Testing the engine'],
]

function App() {
  const [page, setPage] = useState(here)
  const [recorded, setRecorded] = useState(false)
  const [examples, setExamples] = useState(null)
  const [sample, setSample] = useState(null)
  const [slide, setSlide] = useState(null)
  const run = useRun()
  const guided = slide !== null
  const view = guided ? DEMO[slide][0] : page
  useEffect(() => {
    fetch('/demo/examples').then(r => {
      if (!r.ok) throw new Error()
      return r.json()
    }).then(all => {
      setExamples(all)
      const first = all.find(x => x.recorded)
      if (first) finished(first.id, first.query).then(setSample).catch(() => {})
    }).catch(() => setExamples([]))
  }, [])
  useEffect(() => {
    const go = () => { setPage(here()); setSlide(null); scrollTo(0, 0) }
    addEventListener('hashchange', go)
    return () => removeEventListener('hashchange', go)
  }, [])
  function exit() {
    setSlide(null)
    run.reset()
    scrollTo(0, 0)
  }
  function present(index) {
    if (index < 0 || index >= DEMO.length) return exit()
    const wanted = DEMO[index][2]
    if (wanted && run.recording !== wanted) {
      const x = examples.find(x => x.id === wanted)
      run.start(x.query, x.role, x.id)
    }
    if (wanted) run.skip()
    setSlide(index)
    scrollTo(0, 0)
  }
  useEffect(() => {
    if (!guided) return
    function key(e) {
      if (e.target.matches('textarea, input, select') || e.metaKey || e.ctrlKey || e.altKey || e.repeat) return
      if (e.key === 'Escape') exit()
      if (e.key === 'ArrowRight') present(slide + 1)
      if (e.key === 'ArrowLeft' && slide > 0) present(slide - 1)
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  })
  const ready = ['ibm', 'workers-finance', 'workers-engineering', 'workers-security']
    .every(id => examples?.some(x => x.id === id && x.recorded))
  return <>
    <header className={'mast' + (guided ? ' presenting' : '')}>
      <div className="wrap">
        <a className="brand" href="#ask" onClick={exit}>
          <img src={import.meta.env.BASE_URL + 'paw.svg'} alt="" /> Schrödinger’s Cats
        </a>
        {guided ? <>
          <div className="chapter" aria-live="polite"><small>{slide + 1} / {DEMO.length}</small>{DEMO[slide][1]}</div>
          <div className="controls">
            <button onClick={() => present(slide - 1)} disabled={slide === 0} aria-label="Previous step" title="Previous step (←)"><Icon name="back" /></button>
            <button className="action" onClick={() => present(slide + 1)} title="Advance (→)">{slide === DEMO.length - 1 ? 'Finish' : 'Next'}<Icon name="arrow" /></button>
            <button onClick={exit} aria-label="Exit demo" title="Exit demo (Esc)"><Icon name="close" /></button>
          </div>
        </> : <>
          <nav aria-label="Main">{Object.entries(VIEWS).map(([id, name]) =>
            <a key={id} href={'#' + id} aria-current={view === id ? 'page' : undefined}>{name}</a>)}</nav>
          <div className="mode" role="group" aria-label="Search mode">
            <button aria-pressed={!recorded} onClick={() => { setRecorded(false); location.hash = 'ask' }} title="Search the live web"><i />Live</button>
            <button aria-pressed={recorded} onClick={() => { setRecorded(true); location.hash = 'ask' }} title="Use recorded runs of the examples"><Icon name="play" size={14} />Recorded</button>
          </div>
        </>}
      </div>
    </header>
    <main>
      <div hidden={view !== 'ask'}>
        <Ask run={run} recorded={guided || recorded} active={view === 'ask'} setRecorded={setRecorded}
          examples={examples} guided={guided} startDemo={ready ? () => present(0) : null} />
      </div>
      {view === 'trick' && <Trick />}
      {view === 'flow' && <Flow run={run} sample={sample} />}
      {view === 'results' && <Results />}
    </main>
  </>
}
createRoot(document.getElementById('root')).render(<App />)
