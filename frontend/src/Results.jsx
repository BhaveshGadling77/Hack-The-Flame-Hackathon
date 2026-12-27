import './benchmarks.css'

// The sealed set is part of the 644 questions. The annual reports are a separate test.
const tests = [
  {
    title: 'Our own questions', solved: 575, total: 644, unit: 'solved',
    detail: 'We tested laws, court rulings, technical standards, product releases and prices.',
  },
  {
    title: 'Sealed subset', solved: 279, total: 320, unit: 'solved', sealed: true,
    detail: 'We kept a change only if the total on these questions held steady or improved.',
  },
  {
    title: 'Annual reports', solved: 213, total: 220, unit: 'found',
    detail: 'We also sampled lines at random and looked for each company’s exact wording.',
  },
]

function SealedEnvelope() {
  return <svg className="bench-envelope" viewBox="0 0 242 152" aria-hidden="true"
    stroke="var(--ink)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round">
    <g transform="rotate(8 122 75)">
      <rect x="27" y="26" width="180" height="102" rx="3" fill="#d19b62" />
      <path d="M27 26 117 84 207 26" fill="none" />
    </g>
    <g transform="rotate(-8 120 75)">
      <rect x="36" y="24" width="180" height="103" rx="3" fill="#f5ce92" />
      <path d="M37 126 126 59 215 126Z" fill="#ffe0a7" />
      <path d="m37 31 89 70 89-70" fill="#b97b40" stroke="none" />
      <path d="M37 26 117 89q9 7 18 0l80-63-1-2H38Z" fill="var(--paper)" />
      <path d="m51 29 68 53m14 0 68-53M50 62l17 14m-17-6 11 9m-11-1 5 4M202 62l-17 14m17-6-11 9m11-1-5 4" fill="none" strokeWidth="1.3" opacity=".6" />
      <path d="M104 88c-10-9-2-29 12-30 9-9 29-3 31 8 11 11 2 31-12 32-13 7-28 3-31-10Z" fill="#a73821" />
      <path d="M103 84c-10-9-2-28 12-29 9-9 29-3 31 8 11 11 2 31-12 32-13 7-28 3-31-11Z" fill="#dc4f32" />
      <circle cx="125" cy="75" r="18" fill="#b13420" stroke="#ff9360" strokeWidth="1.5" />
      <g transform="rotate(16 125 75)" stroke="none" fill="var(--paper)">
        <path d="M117 80q8-13 16 0c4 8-4 4-8 4s-12 4-8-4Z" />
        <ellipse cx="115" cy="73" rx="2.4" ry="3.5" transform="rotate(-25 115 73)" />
        <ellipse cx="121" cy="68" rx="2.6" ry="3.7" />
        <ellipse cx="129" cy="68" rx="2.6" ry="3.7" />
        <ellipse cx="135" cy="73" rx="2.4" ry="3.5" transform="rotate(25 135 73)" />
      </g>
    </g>
  </svg>
}

function Score({ test }) {
  const { title, solved, total, unit, sealed, detail } = test
  const share = solved / total * 100
  return <section className={'bench-score' + (sealed ? ' bench-sealed' : '')}>
    <h2>{title}</h2>
    <p className="bench-data">
      <strong>{Math.round(share)}<span>%</span></strong>
      <span>{solved} of {total} {unit}</span>
    </p>
    <div className="bench-meter" aria-hidden="true">
      <div style={{ width: share + '%' }} />
    </div>
    <p>{detail}</p>
  </section>
}

export default function Results() {
  return <section className="page benchmarks">
    <div className="bench-intro">
      <p className="bench-date">Benchmarks <span aria-hidden="true">/</span> December 27</p>
      <SealedEnvelope />
      <h1>Beyond the practice set</h1>
      <p className="lead">We wrote 644 questions specifically for Horsepower. We kept 320 sealed and checked only the total, so we couldn’t tune the engine to individual mistakes.</p>
    </div>
    <div className="bench-scores">{tests.map(test => <Score key={test.title} test={test} />)}</div>
    <section className="bench-limits">
      <h2>Where Horsepower still struggles</h2>
      <ul>
        <li>It can’t read scanned PDFs or charts saved as images.</li>
        <li>It can miss hidden instructions phrased in unusual ways.</li>
        <li>It flags sites that block automated readers and leaves their content out.</li>
      </ul>
    </section>
  </section>
}
