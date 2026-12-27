/** The source's own words: paragraphs, tables, and a visible gap where text was left out. */
export function Words({ text }) {
  const blocks = []
  for (const line of text.split('\n')) {
    if (!line.trim() || line.trim() === '```' || /^[|+]?[-=+| ]{3,}[|+]?$/.test(line.trim())) continue // lines that only draw a frame
    const row = line.trim().startsWith('|') && line.trim().endsWith('|')
    const last = blocks.at(-1)
    if (row) {
      const cells = line.trim().slice(1, -1).split('|').map(x => x.trim())
      if (cells.every(c => /^:?-*:?$/.test(c)) && cells.some(c => c.includes('-'))) continue
      if (last?.rows) last.rows.push(cells)
      else blocks.push({ rows: [cells] })
    } else blocks.push({ line: line.trim() })
  }
  return blocks.map((b, i) => b.rows
    ? <div className="scroll" key={i}><table><thead><tr>{b.rows[0].map((c, j) => <th key={j}>{c}</th>)}</tr></thead>
      <tbody>{b.rows.slice(1).map((r, k) => <tr key={k}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></div>
    : b.line === '[...]' ? <hr key={i} aria-label="Text left out here" />
      : /^(From|Source): /.test(b.line) ? <p className="from" key={i}>{b.line}</p> : <p key={i}>{b.line}</p>)
}
