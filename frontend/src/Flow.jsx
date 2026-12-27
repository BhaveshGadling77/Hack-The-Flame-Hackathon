import { count, oursTokens, seconds } from './useRun.js'

const W = 1300, TALL = 190, STEP = W / 5

/** The question's way through the engine. The stream is as thick as the number of pages still in it. */
export default function Flow({ run: live, sample }) {
  const run = live.calls['/open']?.reply.content ? live : sample
  if (!run) return <section className="page"><h1>How a question is answered</h1><p className="lead">Ask a question first, and its way through the engine appears here.</p></section>
  const find = run.calls['/find'], ranked = run.progress.findLast(e => e.what === 'rank') || { found: 1, read: 1 }
  const services = [...new Set(run.progress.filter(e => e.what === 'search').map(e => e.name))]
  const counts = [ranked.found, ranked.read, ranked.read, find.reply.results.length, 1]
  const thick = n => Math.max(5, (n / Math.max(...counts)) * TALL)
  const middle = TALL / 2 + 4
  const edge = side => counts.map((n, i) => {
    const y = middle + (side * thick(n)) / 2, x = i * STEP, last = i ? middle + (side * thick(counts[i - 1])) / 2 : y
    return i ? `C ${x - 5} ${last} ${x + 5} ${y} ${x + 45} ${y} L ${x + STEP - 55} ${y}` : `M 0 ${y} L ${STEP - 55} ${y}`
  }).join(' ')
  const back = [...counts].map((n, i) => [i, middle + thick(n) / 2]).reverse()
  const shape = `${edge(-1)} L ${W} ${middle - thick(1) / 2} L ${W} ${middle + thick(1) / 2} ` + back.map(([i, y]) => {
    const before = i ? middle + thick(counts[i - 1]) / 2 : y
    return i ? `L ${i * STEP + 45} ${y} C ${i * STEP + 5} ${y} ${i * STEP - 5} ${before} ${i * STEP - 55} ${before}` : `L 0 ${y}`
  }).join(' ') + ' Z'
  const pages = n => `${n} ${n === 1 ? 'page' : 'pages'}`
  const steps = [
    [`${pages(ranked.found)} found`, 'Look in two places at once', <>Straight at the publisher: company reports at the SEC, court volumes, standards, laws, release lists. And on the web{services.length > 0 && <>, here with {new Intl.ListFormat('en').format(services)}</>}.</>],
    [`${ranked.read} read`, 'Read them properly', 'A plain download first, Chrome only for pages that need it, and huge PDFs in parts.'],
    ['Cleaned', 'Take out the traps', 'Hidden text and orders to AI agents come out. Login screens are marked. The rest becomes small pieces, and tables keep their headers.'],
    [`${find.reply.results.length} offered`, 'Rank the sources', 'The original before copies, the right date before the newest, and what this reader needs.'],
    [`${count(oursTokens(run))} tokens sent`, 'Quote the passage', 'The few sentences or rows that answer, word for word, with source, date and warnings.'],
  ]
  return <section className="page flow">
    <h1>How a question is answered</h1>
    <p className="lead">The stream is as thick as the number of pages still in it. These are the real counts for “{run.query}”{run.role && `, asked for ${run.role}`}{run === sample && ', from a recorded run'}.</p>
    <div className="stream">
      <svg viewBox={`0 0 ${W} ${TALL + 8}`} preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="g"><stop offset=".77" stopColor="#17204d" /><stop offset=".83" stopColor="#ffe600" /></linearGradient></defs>
        <path d={shape} fill="url(#g)" />
      </svg>
      <ol>{steps.map(([number, title, text]) => <li key={title}><strong>{number}</strong><h2>{title}</h2><p>{text}</p></li>)}</ol>
      <div className="spans"><p><b>find</b> {seconds(find.ms)}</p><p><b>inspect, open</b> {seconds(run.calls['/inspect'].ms + run.calls['/open'].ms)}</p></div>
    </div>
    <p className="lead">Every step is plain code. No language model runs inside, so there is no model to pay for.</p>
  </section>
}
