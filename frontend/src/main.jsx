import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import { useRun } from './useRun.js'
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
  useEffect(() => {
    const go = () => { setView(here()); scrollTo(0, 0) }
    addEventListener('hashchange', go)
    return () => removeEventListener('hashchange', go)
  }, [])
  return <>
    <header>
      <a className="brand" href="#ask">Horsepower</a>
      <nav>{Object.entries(VIEWS).map(([id, name]) => <a key={id} href={`#${id}`} aria-current={view === id ? 'page' : undefined}>{name}</a>)}</nav>
      <label className="switch"><input type="checkbox" checked={recorded} onChange={e => setRecorded(e.target.checked)} />Use recorded runs</label>
    </header>
    <main>
      {view === 'ask' && <Ask run={run} recorded={recorded} />}
      {view === 'trick' && <Trick />}
      {view === 'flow' && <Flow run={run} />}
      {view === 'results' && <Results />}
    </main>
  </>
}
createRoot(document.getElementById('root')).render(<App />)
