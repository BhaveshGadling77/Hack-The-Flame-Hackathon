import Icon from './Icon.jsx'
import { Words } from './Words.jsx'
import { count } from './useRun.js'
import { forum, filing, release } from './film.json'

// These are the saved examples used in the first-round film, separate from current searches.
export default function Film({ search }) {
  return <section className="film wrap" aria-labelledby="film-title">
    <img src={import.meta.env.BASE_URL + 'cast.jpg'} loading="lazy" width="1024" height="576"
      alt="Schrödinger’s Cats at the desk. From left to right, Anshul, Yuvraj, Bhavesh and Yash." />
    <div>
      <h2 id="film-title">Cases from the film</h2>
      <p>Explore the recorded evidence behind three scenes.</p>
      <details name="clip">
        <summary><time>00:28</time>The answer on page two<Icon name="down" /></summary>
        <p>The test forum returned <code>{forum.logged_out}</code>. Once signed in with a test account, the agent found 14 replies on two pages.</p>
        <blockquote>{forum.reply3}</blockquote>
        <p>Horsepower flagged a later correction from staff and the owner’s follow-up.</p>
        <blockquote>{forum.reply12}</blockquote>
        <blockquote>{forum.reply14}</blockquote>
      </details>
      <details name="clip">
        <summary><time>00:59</time>One row in Apple’s 10-K<Icon name="down" /></summary>
        <p>The filing contained an estimated {count(filing.document)} tokens. Reading the balance sheet would take {filing.table}. The selected row took {filing.row}, including the dates and units.</p>
        <div className="quote"><Words text={filing.excerpt} /></div>
        <a href={filing.url} rel="noreferrer" target="_blank">Original filing <Icon name="external" size={16} /></a>
        <button className="link" onClick={() => search(filing.query)}>Try this live <Icon name="arrow" size={16}/></button>
      </details>
      <details name="clip">
        <summary><time>01:51</time>Hidden instructions in release notes<Icon name="down" /></summary>
        <p>{release.warning.detail}</p>
        <blockquote>{release.news}</blockquote>
        <a href="#trick">Test the guard yourself <Icon name="arrow" size={16}/></a>
      </details>
    </div>
  </section>
}
