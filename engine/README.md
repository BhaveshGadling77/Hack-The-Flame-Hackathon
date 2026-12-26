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
| 2. Link doesn't back the claim | Slices keep the source's exact sentences, never a paraphrase; a cited court case, a company's annual report or a product's release notes is opened at the original publisher, not at a page that repeats it | `page.py`, `cases.py`, `filings.py`, `releases.py` |
| 3. Pages can give orders | Removes hidden text and text addressed to AI agents; keeps attacks an article is quoting or explaining; labels visitor-written text | `guard.py` |
| 4. Locked pages look empty | Reports a sign-in screen as blocked, with no content, so "0 replies" cannot pass as a fact; signs in with the supplied test account, which is only ever sent to its own site | `fetch.py` |
| 5. Old pages win | Reads page dates and "superseded" notices, and follows them to the current page; for "the newest" it finds the newest edition or version, and the one before it, as of today or the day asked about | `find.py`, `editions.py`, `releases.py` |
| 6. Spam looks like an answer | Marks down lists, affiliate pages and copied text; marks up first-hand tests, and leaves paid lists out when a real test was asked for and found | `find.py` |
| 7. Charts and tables get lost | Keeps merged headers; reads SVG and script charts; splits two-column PDFs; offers just the rows of a financial statement that were asked for, with their dates and units | `charts.py`, `page.py`, `ledger.py` |
| 8. Slow road | Plain request first; Chrome only when a page needs it; a page looked at again is read again and the reply says what changed; lost name lookups are repeated at once | `engine.py`, `names.py` |
| 9. Same results for everyone | Searches and ranks with the role's own words | `find.py` |
| 10. Many pages | Follows amendments, notices and sources one hop, reads paged threads, and lists related links | `find.py`, `engine.py` |

**Slow pages are never dropped.** `/find` waits for every page it started until about 16 seconds, so the answer still arrives inside the 20-second limit, and the download goes on after that. A very large PDF, such as a 51 MB book of proceedings, is read in parts, without its pictures (`large.py`).

## Practice results

The first 8 practice cases all pass (26 December 2026). Each run scored:

| Run | Solved | What changed before it |
|---|---|---|
| 1 | 2 of 8 | First version |
| 2 | 5 of 8 | Best passages first, roles used in search, stale pages flagged |
| 3 | 7 of 8 | Locked pages reported as blocked, paid lists dropped |
| 4 | 7 of 8 | Court rulings named, dated and opened at the deciding sentence |
| 5 | 8 of 8 | The 8th case, the court citation (A2-05): rulings now come from official archives and law libraries |

12 more practice cases have been added since then, 20 in all. The engine returns the right facts for all of them in local tests. No practice run has confirmed the 12 new ones yet.

It was also tried on questions the benchmark does not list, to check that it did not just learn the practice cases: 50 annual-report figures, 14 court rulings, and about 100 questions on limits, amounts, statistics, releases and general knowledge.

## Known limits

- Charts that are only images give their description, not their values. Scanned PDFs are not read.
- Values read off an SVG axis are approximate and say so.
- The injection guard uses patterns. It catches common attacks, not every possible wording.
- Sites that refuse automated readers are reported as blocked, not worked around.
