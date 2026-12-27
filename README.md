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

## Run the demo page on your computer

The demo page shows the engine at work: what each of its three calls sent, what it cost, and where the lines stood in the full pages. One command starts the page and the engine together.

**You need** [uv](https://docs.astral.sh/uv/getting-started/installation/) and Google Chrome. Node is only needed to change the page.

1. Get the code:

        git clone https://github.com/BhaveshGadling77/Hack-The-Flame-Hackathon.git
        cd Hack-The-Flame-Hackathon
        git switch cat-theme-gui

2. For live web searches, add a search key to `engine/.env`. If you already have that file, keep it. You can skip this step for the guided presentation.

        cp -n engine/.env.example engine/.env

3. Start it. On a Mac you can also double-click the file:

        ./start-gui.command

It opens http://127.0.0.1:8790 by itself. The first start takes longer, because uv downloads what the engine needs. Ctrl+C stops it.

To start it by hand instead: `cd engine`, then `uv run gui.py`, and open the address yourself. `--port 9000` picks another port.

### Using it

- Select **Start demo** beside Case files for the [two-minute finals walkthrough](presentation/PRESENTATION.md). Use the arrow keys to move between steps and Escape to finish. The searches in the walkthrough use local recordings. The hidden-instruction test runs through the local parser.
- Select **Live** to search the web. Pick a role, type a question, and press Enter. **Recorded** replays saved questions at their original pace. **Skip to result** jumps to the end.
- Keys **1–6** open case files, and **/** focuses the search box. Try case 6 to compare the same question across finance, engineering and security.
- Select **/find**, **/inspect** or **/open** to see the request and response. **How it works** shows the search counts from the latest completed result or a clearly labeled example.
- **Cases from the film** revisits the test forum, Apple’s filing and the release notes using saved excerpts. The Apple case also offers a new live search.
- To replace the saved runs, run `uv run gui.py --record` in `engine` with live search configured.
- `GUI_PASSWORD=... ./start-gui.command` asks visitors for a password.

### Changing the page

The page is a React app in `frontend`. Its built files are in `engine/gui`, and those are what the engine shows. You need Node 22.12 or newer.

1. Start the engine as above and leave it running.
2. In a second terminal:

        cd frontend
        npm install
        npm run dev

3. Open http://localhost:5173/gui/. It shows your changes as you save them.
4. When you are done, run `npm run build` and commit `engine/gui` too. Without that, others still see the old page.

### If something goes wrong

| What you see | What to do |
|---|---|
| "uv is missing" | Install uv, then open a new terminal |
| "address already in use" | It is running already: open http://127.0.0.1:8790. Or start it with `PORT=9000 ./start-gui.command` |
| "The engine can't be reached" | The terminal with `start-gui.command` was closed. Start it again |
| Live questions fail, recorded ones work | `engine/.env` is missing, or its keys are used up |
| A Mac refuses to open the file | Run `./start-gui.command` in the terminal |

Built by team Schrodinger's Cats for Hack the Flame 2.0.

## Put it on AWS

    python3 deploy/deploy.py up      # needs Docker and a signed-in AWS CLI
    python3 deploy/deploy.py down    # deletes it all again, so that it costs nothing

It runs as one container on ECS Express Mode, behind an HTTPS address. The page is open to everybody, with 15 live questions an hour per visitor and 300 a day in all, because each one uses search credit. The engine's own calls need the password in `deploy/.password`.
