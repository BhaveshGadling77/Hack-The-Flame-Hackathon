import Icon from './Icon.jsx'
import { count, oursTokens, site } from './useRun.js'
import './flow.css'

const hasPassage = run => run?.calls['/find']?.reply.results?.length &&
  run.calls['/inspect']?.reply.outline?.length && run.calls['/open']?.reply.content
const duration = ms => ms >= 1000 ? (ms / 1000).toFixed(2) + ' s' : ms ? ms + ' ms' : '< 1 ms'

/** Each bundle shows how many items left the previous step. */
function Strands({ total }) {
  const strands = Math.min(total, 80)
  return <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
    {Array.from({ length: strands }, (_, i) => {
      const y = 50 + (i - (strands - 1) / 2) * Math.min(6, 82 / strands)
      return <path key={i} d={`M0 50 C28 50 24 ${y} 50 ${y} S72 50 100 50`} vectorEffect="non-scaling-stroke" />
    })}
    <path className="flow-signal" d="M0 50H100" pathLength="100" vectorEffect="non-scaling-stroke" />
  </svg>
}

function Pipeline({ run }) {
  const rank = run.progress.findLast(e => e.what === 'rank')
  const stages = [
    ...(rank ? [[rank.found, 'page', 'found'], [rank.read, 'page', 'read']] : []),
    [run.calls['/find'].reply.results.length, 'source', 'offered'],
    [run.calls['/inspect'].reply.outline.length, 'section', 'listed'],
    [1, 'passage', 'opened'],
  ]
  return <ol className="flow-pipeline" aria-label="Search stages">
    {stages.map(([n, item, verb], i) => <li key={verb}>
      {i < stages.length - 1 && <Strands total={n} />}
      <strong>{count(n)}</strong> {item}{n === 1 ? '' : 's'} {verb}
    </li>)}
  </ol>
}

function Exchange({ run }) {
  const source = run.calls['/find'].reply.results[0]
  const services = [...new Set(run.progress.filter(e => e.what === 'search').map(e => e.name))]
  const steps = [
    ['/find', 'Rank the sources', <>Horsepower checks publishers and searches the web{services.length > 0 &&
      <> via {new Intl.ListFormat('en').format(services)}</>}. It ranks pages by authority, date and role.</>],
    ['/inspect', 'Locate the passage', <>The engine checks <b>{site(source.url)}</b> for hidden instructions. It lists matching sections, tables and charts in order of relevance.</>],
    ['/open', 'Read the evidence', <>The agent picks a section by ID and gets the publisher’s exact words. Tables keep their headers and units.</>],
  ]
  return <ol className="flow-calls" aria-label="Agent API calls">
    {steps.map(([path, title, description]) => {
      const call = run.calls[path]
      return <li key={path}>
        <div><code>{path}</code><span>{duration(call.ms)} · {count(call.tokens)} tokens</span></div>
        <h2>{title}</h2>
        <p>{description}</p>
      </li>
    })}
  </ol>
}

export default function Flow({ run: current, sample }) {
  const run = hasPassage(current) ? current : hasPassage(sample) ? sample : null
  return <div className="blueprint">
    <section className="page flow">
      <div className="flow-title">
        <h1>From question to evidence</h1>
        {run && <div className="flow-cost"><strong>{count(oursTokens(run))} tokens</strong> across three replies</div>}
      </div>
      {run ? <>
        <div className="flow-context">
          <span><Icon name={run.recording ? 'play' : 'globe'} size={17} />
            {run === sample ? 'Recorded example' : run.recording ? 'Recorded search' : 'Live search'}
            {run.recordedOn && <> · {run.recordedOn}</>}{run.role && <> · {run.role}</>}
          </span>
          <p>“{run.query}”</p>
        </div>
        <Pipeline run={run} />
        <Exchange run={run} />
      </> : <p className="lead">Run a search to see which pages the engine checked and what each call returned.</p>}
      <div className="flow-foot">
        <p>Rules written in code rank pages and select passages. <b>No language model runs inside Horsepower.</b></p>
        <a href="#ask">Back to search <Icon name="arrow" /></a>
      </div>
    </section>
  </div>
}
