# Presenting Horsepower

## The one sentence

**Horsepower hands an AI agent the right piece of the right page, word for word, with its date and its source.**

## The demo, about five minutes

Have the page open on **Ask** before you start. It already shows a finished run.

| Time | On screen | Do | Say |
|---|---|---|---|
| 0:00 | Start screen | Nothing | "Every line here is a line of a real page. That is what an agent reads to answer one question. The yellow lines are what it needed." |
| 0:30 | Ask | Press **1** (annual report) | While it reads: "It goes to IBM's own filing at the SEC, not to a site that repeats it." When it is done: "154,926 tokens the usual way. 199 from us. The same two numbers." |
| 1:30 | Ask | Click **find**, then **open** | "This is all the agent sees: three small calls. It works with any agent that can send a web request." |
| 2:00 | Ask | Press **2** (a past day) | "The newest Go release *as of March 1, 2025*. It gives the release of that day, not today's." |
| 2:30 | Ask | Press **6**, then **engineering**, then **security** | "The same two words. Finance gets prices, engineering gets limits, security gets isolation." |
| 3:15 | Trick it | Click **Invisible block**, then let a judge type an order | "Pages can give agents orders. Try to get one past us." |
| 4:00 | How it works | Point along the stream | "Many pages in, one passage out. No language model runs inside." |
| 4:30 | Results | Point at the empty square | "54 of 55 practice tasks. On questions of our own, 89%. This square is the one we miss." |

**Only three minutes?** Start screen, key 1, click **open**, Trick it, Results.

### Before you go on

- Run keys 1, 2 and 6 once, about ten minutes earlier. Search replies are kept for a day, so the live run is quicker and uses no search credit.
- If the internet is slow, tick **Use recorded runs**. The page says that the run is recorded. Say so too.
- For company figures, say "annual report" or "10-K" in the question. That is what sends it to the SEC. Without it, the IBM question found the wrong document.
- A judge's own question takes 4 to 16 seconds. Talk about the pages it is reading.
- If a judge's order does get through, say: "It works by rules. It catches common attacks, not every wording. We say so on this page."

## What makes us different

1. **The passage, not the page.** An agent gets the few sentences or table rows that answer, in the source's exact words. Median reply for a solved practice task: 340 tokens.
2. **It goes to the original.** Company reports at the SEC, rulings in the volume the citation names, standards, laws and releases at their publisher.
3. **It knows which day you mean.** "As of March 1, 2025" gives what was true on that day.
4. **It says when something is wrong.** A login screen, an outdated page and hidden orders are reported, not passed on as facts.
5. **Different readers, different pages.** Finance, engineering and security each get the page their job needs.
6. **No language model inside.** The rules are plain code: there is no model to pay for, and no model to make up an answer.
7. **One engine for all ten blockers** of the brief, not a tool for one of them.

If there is time for only one, say number 1 and show it. If there is time for two, add number 2.

## How it works

```mermaid
flowchart LR
  A[Agent asks<br>question, role, freshness] --> B{{find}}
  B --> C[Known publishers<br>SEC, courts, standards,<br>laws, releases]
  B --> D[Search services<br>all at once]
  C --> E[Read the pages<br>download first, Chrome if needed,<br>huge PDFs in parts]
  D --> E
  E --> F[Clean and cut<br>hidden orders out, logins marked,<br>pieces of about 400 tokens]
  F --> G[Rank<br>original, date, reader]
  G --> H[1 to 3 sources]
  H --> I{{inspect}} --> J[Best passages<br>and table rows]
  J --> K{{open}} --> L[Exact words<br>with date and warnings]
```

1. **The agent sends a question** to `/find`, with who it is for if that matters.
2. **Two searches start together.** One recognises a company, ruling, standard, law or release and goes straight to its publisher. The other asks every search service that has a key.
3. **The pages are read at the same time.** A plain download first. Chrome only when a page is built by a script. `/find` stops waiting after about 16 seconds, so the answer arrives within 20.
4. **Each page is cleaned and cut.** Hidden text and orders to AI agents come out. Login screens and outdated pages get a warning. The rest becomes pieces of about 400 tokens, and tables keep their headers.
5. **The sources are ranked.** The original goes before copies, the right date before the wrong one, and the page this reader needs before the rest. One result if it is sure, up to three if not.
6. **`/inspect` picks the passages.** It scores each piece against the question and puts the best sentences or rows first. The page has been read already, so this usually takes under a second.
7. **`/open` sends the passage** word for word, with its date and warnings.

For the slides: `flow.png` is this as a picture with real counts, `demo.png` is the finished IBM run.

## Questions the judges may ask

**Isn't your comparison unfair? No agent reads five whole pages.** Some read fewer, or cut them short, and then they may miss the answer. We compare with reading the first five search results in full, and we count only their cleaned text, not the HTML. The page always says how many of the five could be read.

**How do you count tokens?** Four characters are one token, on both sides. It is an estimate, so trust the ratio more than the last digit.

**Did you train on the benchmark?** Practice tasks can be learned by heart. So we wrote 644 questions of our own and keep half sealed: we only ever see their total. That half scores 87%.

**Why no language model?** Speed, cost and trust. A model could rephrase or invent. The agent that asks already has one.

**What can't it do?** Read charts that are only pictures, or scanned PDFs. Catch every wording of a hidden order. Read sites that refuse automated readers.

**What does it depend on?** Search services for finding pages. With several keys, the next one takes over when one is used up.
