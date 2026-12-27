import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import { finished, useRun } from './useRun.js'
import Ask from './Ask.jsx'
import Trick from './Trick.jsx'
import Flow from './Flow.jsx'
import Results from './Results.jsx'

const VIEWS = { ask: 'Ask', trick: 'Trick it', flow: 'How it works', results: 'Results' }
const here = () => (location.hash.slice(1) in VIEWS ? location.hash.slice(1) : 'ask')

function App() {
  const [view, setView] = useState(here)
  const [recorded, setRecorded] = useState(false)
  const run = useRun() // kept here, so a run survives a look at another page
  const [examples, setExamples] = useState([])
  const [sample, setSample] = useState(null) // a finished run to show before anybody has asked
  useEffect(() => {
    fetch('/demo/examples').then(r => r.json()).then(async all => {
      setExamples(all)
      const first = all.find(x => x.recorded)
      if (first) setSample(await finished(first.id, first.query))
    }).catch(() => {})
  }, [])
  useEffect(() => {
    const go = () => { setView(here()); scrollTo(0, 0) }
    addEventListener('hashchange', go)
    return () => removeEventListener('hashchange', go)
  }, [])
  return <div className={`app on-${view}`}>
    <header>
      <a className="brand" href="#ask">Horsepower</a>
      <nav>{Object.entries(VIEWS).map(([id, name]) => <a key={id} href={`#${id}`} aria-current={view === id ? 'page' : undefined}>{name}</a>)}</nav>
    </header>
    <main>
      {view === 'ask' && <Ask run={run} recorded={recorded} setRecorded={setRecorded} sample={sample} examples={examples} />}
      {view === 'trick' && <Trick />}
      {view === 'flow' && <Flow run={run} sample={sample} />}
      {view === 'results' && <Results />}
    </main>
  </div>
}
createRoot(document.getElementById('root')).render(<App />)
