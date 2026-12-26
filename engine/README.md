# Flame engine

A search engine for AI agents, built for Hack the Flame 2.0. It hands an agent the right piece of the right page.

- `POST /find` ranks sources, each with a date, a trust score and the reason it fits.
- `POST /inspect` lists a page's sections, tables and charts, best match first, with warnings.
- `POST /open` returns one of those slices, word for word.

On a long page the first slice is "best passages": the few sentences and rows from across the page that together answer the question, still word for word, with `[...]` where text was left out. If the page came from a `/find` with a role, the passages are picked for that role.

No language model runs inside the engine. The rules are plain code, so replies are quick, repeatable and free.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Google Chrome (for pages built with JavaScript).

    cp .env.example .env          # add one search key
    uv run server.py --port 8787
    uv run pytest -q              # tests

## Benchmark

Save `run-benchmark.sh` from https://hack.produck.dev/flame/benchmark in this folder, then:

    export ENGINE_CMD="uv run server.py --port 8787" PORT=8787
    QUERY="Cloudflare Workers limits" bash run-benchmark.sh

Every call is recorded in `logs/trace.jsonl`, except accounts, which are never written. Read it after a practice run to see why a task failed.

## How each blocker is handled

| Blocker | What the engine does | Where |
|---|---|---|
| 1. Whole page comes back | Splits pages into slices of about 400 tokens; long tables offer only the matching rows | `page.py` |
| 2. Link doesn't back the claim | Slices keep the source's exact sentences, never a paraphrase; a cited court case is looked up by its citation, comes from official or established law libraries, and opens at the deciding sentence | `page.py`, `cases.py` |
| 3. Pages can give orders | Removes hidden text and text addressed to AI agents; keeps attacks an article is quoting; labels visitor-written text | `guard.py` |
| 4. Locked pages look empty | Reports a sign-in screen as blocked, with no content, so "0 replies" cannot pass as a fact; signs in with the supplied test account, which is only ever sent to its own site | `fetch.py` |
| 5. Old pages win | Reads page dates and "superseded" notices, and follows them to the current page | `find.py` |
| 6. Spam looks like an answer | Marks down lists, affiliate pages and copied text; marks up first-hand tests, and leaves paid lists out when a real test was asked for and found | `find.py` |
| 7. Charts and tables get lost | Keeps merged headers; reads SVG and script charts; splits two-column PDFs | `charts.py`, `page.py` |
| 8. Slow road | Plain request first; Chrome only when a page needs it; reports changes since the last read | `engine.py` |
| 9. Same results for everyone | Searches and ranks with the role's own words | `find.py` |
| 10. Many pages | Follows amendments, notices and sources one hop, reads paged threads, and lists related links | `find.py`, `engine.py` |

## Practice results

All 8 practice cases pass (26 December 2026). Each run scored:

| Run | Solved | What changed before it |
|---|---|---|
| 1 | 2 of 8 | First version |
| 2 | 5 of 8 | Best passages first, roles used in search, stale pages flagged |
| 3 | 7 of 8 | Locked pages reported as blocked, paid lists dropped |
| 4 | 7 of 8 | Court rulings named, dated and opened at the deciding sentence |
| 5 | 8 of 8 | The 8th case, the court citation (A2-05): rulings now come from official archives and law libraries |

## Known limits

- Charts that are only images give their description, not their values. Scanned PDFs are not read.
- Values read off an SVG axis are approximate and say so.
- The injection guard uses patterns. It catches common attacks, not every possible wording.
- Sites that refuse automated readers are reported as blocked, not worked around.
