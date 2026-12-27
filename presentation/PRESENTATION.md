# Presenting Horsepower in two minutes

Launch `./start-gui.command` from the repository root and open [the site](http://127.0.0.1:8790/). Leave the server running. The first setup downloads dependencies, so do this before going on stage. Click **Start demo** beside Case files. Use **Next** or the right arrow to advance, the left arrow to go back, and Escape to exit.

The walkthrough uses recorded searches so the numbers stay consistent. The hidden-instruction check runs locally against the engine. Switch to **Live** after the walkthrough for a judge’s own question.

| Time | Show | Say |
|---|---|---|
| 0:00 | Home screen | “Hi, I’m Yuvraj. Our agent needs two numbers from an annual report. How much text should it have to read?” |
| 0:10 | Start demo, then point at IBM’s two rows | “Here’s a recorded search. We found both figures in IBM’s own filing, with the dates and units. Reading the three accessible pages would take about 155,000 tokens. The agent received 199 across three replies.” |
| 0:30 | Select **/open**, then **Next** | “The first call ranked sources. The second gave the agent a section ID. The third brought back the exact rows. Thirty-five candidates led us to one filing. We do this with rules, without running a language model.” |
| 0:55 | Next, then **Engineering** and **Security** | “The question stays the same. Finance needs prices. An engineer needs limits. Security needs to know how customers are isolated. Watch the source change.” |
| 1:15 | Next, then **Invisible block** | “Someone hid an instruction in this review telling the agent to ignore a leak. The basic reader passes it on. Horsepower keeps the complaint and warns the agent.” |
| 1:35 | Next, then **Benchmarks** | “We wrote 644 questions for Horsepower. We kept 320 sealed and checked only the total. That way we couldn’t tune for an individual answer. What would you like to ask it?” |
| 1:55 | Finish | Select **Live** for questions from the judges. |

## If there’s time for another question

- **Case 2** asks which Go release was newest on a specific day. Check the date in the returned announcement.
- **Case 3** uses the citation to locate a Supreme Court opinion. **Case 4** opens a technical standard. **Case 5** looks up the federal funds target range. Call out the recording date when replaying time-sensitive questions.
- **Cases from the film** shows the correction on the second page of the test forum, the Apple balance sheet row and the cleaned release notes.
- **Trick it** lets a judge edit a test page. Pick **An honest warning** to see how an article discussing an attack differs from an instruction aimed at an agent.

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

The [IBM result](demo.png) and [pipeline](flow.png) are stills from the guided demo.

## Questions the judges may ask

**Does every agent read five pages?** No. The comparison uses the cleaned text of the readable pages among the first five results. Two pages were unavailable in the saved IBM run. The 199 tokens include the three response bodies. The comparison measures the text an agent would receive, not all the work the search engine does internally.

**How do you count tokens?** The engine estimates one token per four characters, rounding up. Actual token counts depend on the agent’s tokenizer.

**How did you test it?** The December 27 evaluation counted 575 solved questions out of 644. That includes 279 of 320 sealed questions. In a separate test, the engine found 213 of 220 randomly sampled annual report lines. See the [evaluation notes](../engine/README.md#results) for the scoring method.

**What can it miss?** Scanned PDFs and image-only charts still need OCR. New ways to hide instructions can slip through the rules. Some sites block automated readers.

**What if Wi-Fi fails?** Keep the local server running. The guided walkthrough, saved case files and HTML parser still work. Live questions and the login-page check need network access.
