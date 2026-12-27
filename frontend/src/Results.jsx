export default function Results() {
  return <section className="page">
    <h1>54 of 55 practice tasks solved</h1>
    <p className="lead">Each square is one task of the public practice benchmark, in run 25. The one we miss asks about AWS Lambda through the eyes of three roles.</p>
    <div className="proof"><div><div className="squares" role="img" aria-label="54 filled squares and one empty square">{Array.from({ length: 55 }, (_, i) => <i key={i} className={i === 54 ? 'missed' : ''} />)}</div>
    <h2>Shorter replies, too</h2>
    <div className="bars"><p style={{ '--part': 1 }}><b>1,266</b> tokens for the median solved task, run 15</p><p className="now" style={{ '--part': 340 / 1266 }}><b>340</b> tokens now</p></div>
    </div>
    <div className="tables">
      <table><caption>The practice set grew, and so did we</caption>
        <thead><tr><th>Tasks in the set</th><th>First run on them</th><th>Best run</th></tr></thead>
        <tbody><tr><td>8</td><td>2</td><td>8</td></tr><tr><td>40</td><td>21</td><td>39</td></tr><tr><td>55</td><td>42</td><td>54</td></tr></tbody></table>
      <table><caption>Our own questions, which the benchmark does not list</caption>
        <thead><tr><th>Questions</th><th>Solved</th><th>Share</th></tr></thead>
        <tbody><tr><td>644 on laws, rulings, standards, tables, people and prices</td><td>575</td><td>89%</td></tr>
          <tr><td>The sealed half of these: we only ever see the total</td><td>279 of 320</td><td>87%</td></tr>
          <tr><td>220 random lines from annual reports</td><td>213</td><td>97%</td></tr></tbody></table>
    </div></div>
    <h2>What it can’t do yet</h2>
    <ul className="limits">
      <li>Read values from a chart that is only a picture, or text from a scanned PDF.</li>
      <li>Catch every possible wording of a hidden order.</li>
      <li>Read sites that refuse automated readers. It reports them as blocked.</li>
    </ul>
  </section>
}
