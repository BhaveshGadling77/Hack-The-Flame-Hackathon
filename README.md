# Horsepower

**A search engine for AI agents. It hands an agent the right piece of the right page, with its date and its source.**

An agent that searches the web usually gets ten links and ten whole pages. It pays for all of that text, and the answer may still be old, second-hand or missing. Horsepower gives it the few lines that answer the question, word for word, from the place that published them.

Asked for IBM's inventory and total current assets at the end of 2023, it opens IBM's own annual report at the SEC and returns this:

| ($ in millions except per share amounts) At December 31: Notes | 2023 | 2022 |
|---|---|---|
| Inventory K | 1,161 | 1,552 |
| Total current assets | 32,908 | 29,118 |

The K is IBM's own pointer to a note. The whole exchange, from question to answer, costs the agent about 200 tokens.

## Results

| Public practice benchmark | Before | Now (run 25) |
|---|---|---|
| Tasks solved | 2 of 8 (run 1) | **54 of 55** |
| Reply for a solved task, median | 1,266 tokens (run 15) | **340 tokens** |

Practice tasks can be learned by heart, so we also score the engine on questions of our own that the benchmark does not list. Half of them stay sealed: we only ever look at their total.

| Our own questions, December 27 | Solved |
|---|---|
| 644 questions on laws, rulings, standards, manuals, tables, people, releases and prices | 575 (89%) |
| of these, the sealed half | 279 of 320 (87%) |
| 220 random lines from annual reports, in the companies' own wording | 213 (97%) |

## What makes it different

- **One engine for all ten blockers** of the brief, instead of a tool for one of them.
- **It goes to the source.** An annual report, standard, law, register or release is opened at its original publisher, and a ruling in the volume its citation names, not at a page that repeats them.
- **It knows what day it is asked about.** "The newest Go release as of March 1, 2025" gives the release of that day, not today's.
- **It says when something is wrong:** a locked page, an outdated page, or orders to AI agents hidden in the text.
- **No language model inside.** The rules are plain code, so a reply is quick and there is no model to pay for.

## Read on

- [WRITEUP.md](WRITEUP.md): what it does, how we tested it, and how we used Produck
- [presentation/PRESENTATION.md](presentation/PRESENTATION.md): the demo script, what makes it different, and how it works
- [engine/README.md](engine/README.md): how to run it, and how each blocker is handled

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Google Chrome.

    cd engine
    cp .env.example .env          # add at least one search key
    uv run server.py --port 8787

## Put it on AWS

    python3 deploy/deploy.py up      # needs Docker and a signed-in AWS CLI
    python3 deploy/deploy.py down    # deletes it all again, so that it costs nothing

It runs as one container on ECS Express Mode, behind an HTTPS address. The page is open to everybody, with 15 live questions an hour per visitor and 300 a day in all, because each one uses search credit. The engine's own calls need the password in `deploy/.password`.

## See it work

    ./start-gui.command           # on a Mac you can also double-click it

This opens a demo page at http://127.0.0.1:8790. It asks the engine through the same three calls an agent uses, and shows what each one sent, what it cost, and where the lines stood in the full pages.

- Keys 1 to 6 start the examples.
- "Use recorded runs" plays the examples back without internet. `uv run gui.py --record`, in `engine`, records them again.
- `GUI_PASSWORD=...` asks visitors for a password.
- The page is a React app in `frontend`. Its built files are in `engine/gui`, so Node is only needed to change it: `npm install`, then `npm run build`.

Built by team Schrodinger's Cats for Hack the Flame 2.0.
