# Flame engine

A search engine for AI agents, built for Hack the Flame 2.0. It hands an agent the right piece of the right page.

- `POST /find` ranks sources, each with a date, a trust score and the reason it fits.
- `POST /inspect` lists a page's sections, tables and charts, best match first, with warnings.
- `POST /open` returns one of those slices, word for word.

On a long page the first slice is "best passages": the few sentences and rows from across the page that together answer the question, still word for word, with `[...]` where text was left out. If the page came from a `/find` with a role, the passages are picked for that role.

No language model runs inside the engine. The rules are plain code, so replies are quick, repeatable and free.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Google Chrome (for pages built with JavaScript).

    cp .env.example .env          # add at least one search key; Exa and Tavily together work best
    uv run server.py --port 8787
    uv run pytest -q              # tests

A second key for a service goes in the same name with `_2` at the end (`TAVILY_API_KEY_2`). It takes over when the first one is used up.

Replies of the search services are kept on disk for a day (`logs/searches.jsonl`), so asking the same again waits for nothing and uses up no search credit. A question about the last day or week is searched anew after two or fourteen hours. `FLAME_KEEP=0` switches this off.

## Benchmark

Save `run-benchmark.sh` from https://hack.produck.dev/flame/benchmark in this folder, then:

    export ENGINE_CMD="uv run server.py --port 8787" PORT=8787
    QUERY="Cloudflare Workers limits" bash run-benchmark.sh

Every call is recorded in `logs/trace.jsonl`, except accounts, which are never written. Read it after a practice run to see why a task failed.

## How each blocker is handled

| Blocker | What the engine does | Where |
|---|---|---|
| 1. Whole page comes back | Splits pages into slices of about 400 tokens and puts the few passages that answer the question first; long tables offer only the matching rows. One result when the first page is the source itself and has what was asked, two or three when that is open, never ten | `page.py`, `rows.py`, `find.py` |
| 2. Link doesn't back the claim | Slices keep the source's exact sentences, never a paraphrase. A court case, annual report, standard, law, internet registry or release is opened at its original publisher, not at a page that repeats it. A limit, fee or deadline is looked up at whoever sets it, and the sentence with the number comes first | `cases.py`, `filings.py`, `accounts.py`, `standards.py`, `registries.py`, `releases.py`, `publishers.py` |
| 3. Pages can give orders | Removes hidden text and text addressed to AI agents; keeps attacks an article is quoting or explaining; labels visitor-written text | `guard.py` |
| 4. Locked pages look empty | Reports a sign-in screen as blocked, with no content, so "0 replies" cannot pass as a fact; signs in with the supplied test account, which is only ever sent to its own site | `fetch.py` |
| 5. Old pages win | Reads page dates and "superseded" notices, and follows them to the current page. For "the newest" it finds the newest edition or version as of today or the day asked about, then the maker's own announcement, whose date is the one that counts. Central banks, NIST, the Unicode Standard and others are read from their own dated lists | `find.py`, `editions.py`, `releases.py`, `decisions.py`, `standards.py`, `versions.py` |
| 6. Spam looks like an answer | Marks down lists, affiliate pages and copied text; marks up first-hand tests, and leaves paid lists out when a real test was asked for and found | `find.py` |
| 7. Charts and tables get lost | Keeps merged headers; reads SVG and script charts; splits two-column PDFs; offers just the rows of a financial statement that were asked for, under whatever name the company gives them ("Deferred tax assets" is "Future income tax benefits" at one company), with their dates and units | `charts.py`, `page.py`, `ledger.py`, `accounts.py` |
| 8. Slow road | Plain request first; Chrome only when a page needs it; a page looked at again is read again and the reply says what changed; lost name lookups are repeated at once; search replies are kept for a day | `engine.py`, `names.py`, `kept.py` |
| 9. Same results for everyone | Knows what each job needs from a product's maker, and opens the page of the maker's own manual that has it: prices for finance, limits for engineering, isolation and encryption for security | `jobs.py`, `contents.py` |
| 10. Many pages | Follows amendments, notices and sources one hop, reads paged threads, and works out who or what a question only describes ("the architect who designed the Louvre Pyramid") | `find.py`, `people.py`, `laureates.py`, `reference.py` |

**Slow pages are never dropped.** `/find` waits for every page it started until about 16 seconds, so the answer still arrives inside the 20-second limit, and the download goes on after that. A very large PDF, such as a 51 MB book of proceedings, is read in parts, without its pictures (`large.py`). A page that would keep a reader busy for more than a minute is stopped, so that one odd page cannot hold up the others.

## Results

On the practice cases of the benchmark (26 and 27 December 2026):

| Cases | First run on them | Best run so far |
|---|---|---|
| 8 | 2 of 8 (run 1) | 8 of 8 (run 5) |
| 40 | 21 of 40 (run 6) | 39 of 40 (run 9) |
| 55 | 42 of 55 (run 10) | 54 of 55 (first in run 12, again in run 24) |

The one case still missed asks for AWS Lambda through the eyes of three roles. The median reply of a solved case fell from 1,266 tokens in run 15 to 340 in run 24, mostly by sending one result where the first page is the source itself. Our first try at that lost three rulings in run 23, because it sent another library's copy instead of the volume the citation names. That is fixed.

Practice tasks can be learned by heart, so we also score the engine on questions of our own that the benchmark does not list. Half of them stay sealed: we only ever look at their total.

| Our own questions, December 27 | Solved |
|---|---|
| 644 questions on laws, rulings, standards, manuals, tables, people, releases and prices | 575 (89%) |
| of these, the sealed half | 279 of 320 (87%) |
| 220 random lines from annual reports, in the companies' own wording | 213 (97%) |

A question counts as solved when the first piece of one of the first results, from a source we accept, holds the expected facts. The scores move by one or two between runs, because live searches do. They were taken on the morning of December 27; the last fixes after that, for renamed companies and for rulings, were checked on questions about just those. Shorter pieces were tried as well and dropped: they saved 16 tokens a piece and lost 5 of 222 answers.

## Known limits

- Charts that are only images give their description, not their values. Scanned PDFs are not read.
- Values read off an SVG axis are approximate and say so.
- The injection guard uses patterns. It catches common attacks, not every possible wording.
- Sites that refuse automated readers are reported as blocked, not worked around.
