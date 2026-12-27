# Horsepower: a search engine for agents

**Team:** Schrodinger's Cats · **Event:** Hack the Flame 2.0

## What it does

An AI agent that searches the web usually gets ten links and ten whole pages. It pays for all of that text, and the answer may still be old, second-hand or missing. Horsepower hands it the right piece of the right page instead.

It answers three calls:

- **find** ranks sources, each with a date, a trust score and the reason it fits.
- **inspect** lists the sections, tables and charts of a page, best match first, with warnings.
- **open** returns one piece, word for word.

We did not pick one of the ten blockers. One engine deals with all of them. It opens an annual report, standard or release at its original publisher, and a ruling in the volume its citation names. It finds the edition that was current on the day asked about. It gives finance, engineering and security different pages. It reports a locked page as locked, and it removes orders to AI agents that are hidden in a page.

No language model runs inside. The rules are plain code, so a reply is quick and there is no model to pay for.

## How well it works

| Public practice benchmark | Before | Now (run 25) |
|---|---|---|
| Tasks solved | 2 of 8 (run 1) | **54 of 55** |
| Reply for a solved task, median | 1,266 tokens (run 15) | **340 tokens** |

| Our own questions, December 27 | Solved |
|---|---|
| 644 questions on laws, rulings, standards, manuals, tables, people, releases and prices | 575 (89%) |
| of these, the sealed half | 279 of 320 (87%) |
| 220 random lines from annual reports, in the companies' own wording | 213 (97%) |

## How we kept ourselves honest

Practice cases can be learned by heart. So we also scored the engine on questions of our own that the benchmark does not list, and half of those stay sealed: we only ever look at their total. A change stayed only if it helped there too, or at least did no harm. Shorter texts, for example, would have saved more tokens, but they lost answers, so we dropped that idea.

## How we used Produck

Produck was our starting line and our referee.

- **The brief.** We opened it through the Produck plugin in Claude Code. Its ten blockers became our work list, and each one has its own rules and tests in the engine.
- **The feedback loop.** Produck's benchmark does not only give a score. It says why a task failed: a missing fact, a stale value, the wrong source, the same results for two readers. We fixed the causes, not the single cases. 25 practice runs took us from 2 of 8 tasks to 54 of 55.
- **The board.** It showed us what was still possible. When other teams answered with far fewer tokens, we measured where ours went and cut them by more than half. The next practice run told us that three rulings now came from a copy it does not accept. We found out why, fixed it, and got them back.
