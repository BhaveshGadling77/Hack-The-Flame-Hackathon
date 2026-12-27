import { count, oursTokens, seconds } from './useRun.js'

export default function Flow({ run }) {
  const find = run.calls['/find'], ranked = run.progress.findLast(e => e.what === 'rank')
  const services = [...new Set(run.progress.filter(e => e.what === 'search').map(e => e.name))]
  const chrome = new Set(run.progress.filter(e => e.what === 'chrome').map(e => e.url)).size
  const done = run.calls['/open']
  const seen = text => done && text ? <p className="seen">{text}</p> : null
  return <section className="page">
    <h1>How a question is answered</h1>
    <p className="lead">Every step is plain code. No language model runs inside, so there is no model to pay for.{done && <> The yellow notes are from your last question: “{run.query}”</>}</p>
    <div className="flow">
      <div className="lane"><h2>find</h2><ol>
        <Step title="Understand the question">Which company, law, version or day is it about, and who is asking?</Step>
        <li className="fork">
          <div><h3>Go straight to the publisher</h3><p>Company reports at the SEC, court volumes, standards, laws, release lists, central banks.</p></div>
          <div><h3>Search the web</h3><p>Every search service with a key, all at once. Replies are kept for a day.</p>{seen(services.join(', '))}</div>
        </li>
        <Step title="Read the pages">Plain download first. Chrome only if a page needs it. Huge PDFs in parts.{seen(ranked && `${ranked.read} pages read, ${chrome} of them tried in Chrome`)}</Step>
        <Step title="Clean and cut">Hidden text and orders to agents come out. Login screens are marked. The rest becomes pieces of about 400 tokens; tables keep their headers.</Step>
        <Step title="Rank the sources">The original before copies, the right date before the newest-looking, and what this reader needs. One result if it is sure, up to three if not.{seen(find?.reply.results && `${ranked ? `${ranked.found} candidates, ` : ''}${find.reply.results.length} sent, ${seconds(find.ms)}`)}</Step>
      </ol></div>
      <div className="lane"><h2>inspect</h2><ol>
        <Step title="Pick the passages">Scores every piece against the question, then joins the few sentences and table rows that answer it.{seen(run.calls['/inspect'] && `${seconds(run.calls['/inspect'].ms)}, the page was already read`)}</Step>
      </ol></div>
      <div className="lane"><h2>open</h2><ol>
        <Step title="Send it word for word">With its source, its date and any warning. Nothing is rephrased.{seen(done && `${count(oursTokens(run))} tokens for all three replies`)}</Step>
      </ol></div>
    </div>
  </section>
}
const Step = ({ title, children }) => <li><h3>{title}</h3><div className="body">{children}</div></li>
