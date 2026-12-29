"""The demo page for people. It asks the engine through the same three calls an agent uses, and shows what happens.

    uv run gui.py                 then open http://127.0.0.1:8790
    uv run gui.py --record        run every example once and keep the runs, for a demo without internet
"""
import argparse
import asyncio
import base64
import contextlib
import contextvars
import functools
import json
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
from bs4 import BeautifulSoup
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

import server
from flame.fetch import Blocked, Reply
from flame.text import est_tokens

HERE = Path(__file__).parent
FILES, RECORDED = HERE / "gui", HERE / "recorded"  # FILES is built from ../frontend
ROW = 100  # characters in one drawn line of a page
ORDINARY = 5  # how many full pages the usual way reads
PATIENCE = 20  # seconds for those pages
NAMES = {"you": "You.com", "you_free": "You.com", "brave": "Brave", "tavily": "Tavily", "exa": "Exa", "serper": "Google (Serper)"}
EXAMPLES = [
    {"id": "ibm", "name": "Annual report", "query": "What were IBM's inventory and total current assets at the end of 2023, per its annual report?", "role": None},
    {"id": "go", "name": "As of a past day", "query": "What was the newest Go release as of March 1, 2025?", "role": None},
    {"id": "brown", "name": "Court ruling", "query": "Brown v. Board of Education, 347 U.S. 483 (1954): can segregated public schools provide equal educational facilities?", "role": None},
    {"id": "rfc", "name": "Internet standard", "query": "In RFC 6238, what default time step is recommended for TOTP?", "role": None},
    {"id": "fed", "name": "Latest decision", "query": "What is the current federal funds target range?", "role": None},
    {"id": "workers-finance", "name": "One question, three readers", "query": "Cloudflare Workers", "role": "finance"},
    {"id": "workers-engineering", "name": "", "query": "Cloudflare Workers", "role": "engineering"},
    {"id": "workers-security", "name": "", "query": "Cloudflare Workers", "role": "security"},
]
ROLES = {None, "finance", "engineering", "security"}
tell = contextvars.ContextVar("tell", default=None)  # where this question's progress goes


def say(**event):
    if put := tell.get():
        put({"type": "progress", **event})


def watch(finder):
    """Report what the engine does while it does it. Nothing about the answer changes."""
    engine, web = finder.engine, finder.web
    ask, load, rank, render = web._ask, engine.load, finder._rank, engine.fetcher.render

    @functools.wraps(ask)
    async def asked(service, *rest, **more):
        found = await ask(service, *rest, **more)
        if found:
            say(what="search", name=NAMES.get(service.__name__.strip("_"), "A search service"), count=len(found))
        return found

    @functools.wraps(load)
    async def loaded(url, *rest, **more):
        page = await load(url, *rest, **more)
        say(what="read", url=page.url, title=page.title[:120], locked=page.locked)
        return page

    @functools.wraps(render)
    async def rendered(url, *rest, **more):
        say(what="chrome", url=url)
        return await render(url, *rest, **more)

    @functools.wraps(rank)
    def ranked(hits, pages, *rest, **more):
        say(what="rank", found=len(hits), read=len(pages))
        return rank(hits, pages, *rest, **more)
    web._ask, engine.load, finder._rank, engine.fetcher.render = asked, loaded, ranked, rendered


# ------------------------------------------------------------ drawing a page

def bare(line: str) -> str:
    """A line without table borders, so that a row reads the same in the page and in the reply."""
    return re.sub(r"\s+", " ", re.sub(r"\s*\|\s*", " | ", line.strip().strip("|"))).strip()


def drawing(page, reply: dict | None = None) -> dict:
    """The page as line lengths, and which of those lines the agent was sent. Its words stay on the server."""
    lines = [(s.id, bare(x)) for s in page.slices for x in s.content.split("\n")]
    lines = [(i, x) for i, x in lines if x]
    lit: dict[int, list[tuple[int, int]]] = {}
    if reply:
        parts = re.findall(r"(?:^|\.)([a-z]\d+)(?=[:.-]|$)", reply["slice_id"])
        near = [n for n, (i, _) in enumerate(lines) if any(re.match(rf"{p}(?!\d)", i) for p in parts)]
        order = near or range(len(lines))  # a heading can stand in many places, but only this one was sent
        for said in filter(None, map(bare, reply["content"].split("\n"))):
            if len(said) < 8 or said == "[...]" or said.startswith("From: ") or set(said) <= set("-| "):
                continue
            if (at := next((n for n in order if said in lines[n][1]), None)) is not None:
                start = lines[at][1].index(said)
                lit.setdefault(at, []).append((start, start + len(said)))
    rows, marks = [], []
    for n, (_, x) in enumerate(lines):
        for a in range(0, len(x), ROW):
            if any(s < a + ROW and e > a for s, e in lit.get(n, ())):
                marks.append(len(rows))
            rows.append(min(ROW, len(x) - a))
    return {"url": page.url, "site": urlsplit(page.url).hostname or "", "title": page.title[:160], "tokens": sum(s.tokens for s in page.slices),
            "rows": rows, "lit": marks, "locked": page.locked}


# ------------------------------------------------------------ one question

async def one_question(app, query: str, role: str | None):
    """Every step of one question, as it happens."""
    queue: asyncio.Queue = asyncio.Queue()
    start = time.monotonic()

    def put(event):
        queue.put_nowait({"at": round((time.monotonic() - start) * 1000), **event})

    async def work():
        tell.set(put)
        engine, finder = app.state.engine, app.state.finder
        # the app itself, without a network in between: the very same endpoints, checks and limits an agent meets
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.state.contract), base_url="http://engine", timeout=70) as agent:
            async def call(path, **fields):
                body = {"contract": "agent-search/1", **fields}
                put({"type": "asking", "path": path, "request": body})
                began = time.monotonic()
                reply = (await agent.post(path, json=body)).json()
                put({"type": "call", "path": path, "request": body, "reply": reply, "ms": round((time.monotonic() - began) * 1000),
                     "tokens": est_tokens(json.dumps(reply, ensure_ascii=False, separators=(",", ":")))})
                return reply
            found = await call("/find", query=query, role=role, freshness=None)
            if not found.get("results"):
                return
            url = found["results"][0]["url"]
            listed = await call("/inspect", url=url, query=query)
            if not listed.get("outline"):
                return
            piece = await call("/open", url=url, slice_id=listed["outline"][0]["slice_id"])
        tell.set(None)
        if "content" not in piece:
            return
        source = await engine.load(url, max_age=180, full=True)
        put({"type": "page", "part": "source", **await asyncio.to_thread(drawing, source, piece)})

        # The usual way: the first pages an ordinary search gives, read in full.
        hits = finder.web.memo.get((query, None)) or await finder.web.search(query)
        urls = list(dict.fromkeys(h.url for h in hits))[:ORDINARY]

        async def whole(i, u):
            try:
                page = await asyncio.wait_for(engine.load(u, max_age=180, full=True), PATIENCE)
                if not any(s.content.strip() for s in page.slices):
                    raise ValueError("nothing to read")
                put({"type": "page", "part": "usual", "place": i, **await asyncio.to_thread(drawing, page)})
            except Exception:
                put({"type": "page", "part": "usual", "place": i, "url": u, "site": urlsplit(u).hostname or "", "title": "", "tokens": 0, "rows": [], "lit": [], "failed": True})
        await asyncio.gather(*(whole(i, u) for i, u in enumerate(urls)))

    async def guarded():
        try:
            await work()
        except Exception as e:
            put({"type": "failed", "message": f"The run stopped: {type(e).__name__}."})
        put({"type": "done"})
    task = asyncio.create_task(guarded())
    try:
        while True:
            event = await queue.get()
            yield event
            if event["type"] == "done":
                return
    finally:
        task.cancel()


# ------------------------------------------------------------ routes

async def read_body(request, limit: int) -> dict:
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > limit:
            raise ValueError("That is too long.")
    body = json.loads(raw)
    if not isinstance(body, dict):
        raise ValueError("Expected an object.")
    return body


def problem(message: str, status: int = 400):
    return JSONResponse({"error": message}, status)


async def ask(request):
    try:
        body = await read_body(request, 8000)
        query, role = str(body.get("query") or "").strip(), body.get("role") or None
        if not query or len(query) > 1000 or role not in ROLES:
            raise ValueError("Type a question of up to 1,000 characters.")
    except ValueError as e:
        return problem(str(e))
    if no := request.app.state.allowance.refuses(request):
        return problem(no, 429)

    async def lines():
        async for event in one_question(request.app, query, role):
            yield json.dumps(event, ensure_ascii=False) + "\n"
    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


async def trap(request):
    """A page somebody made up, read exactly as a page from the web is."""
    try:
        html = str((await read_body(request, 60_000)).get("html") or "")
    except ValueError as e:
        return problem(str(e))
    reply = Reply("https://your-page.example/", 200, {"content-type": "text/html; charset=utf-8"}, html.encode())
    try:
        page = await asyncio.wait_for(request.app.state.engine._parse(reply), 10)
    except Exception:
        return problem("This page could not be read. Check its HTML.")
    everything = BeautifulSoup(html, "lxml")
    for x in everything(["style", "script"]):
        x.decompose()
    return JSONResponse({"usual": re.sub(r"\n\s*\n+", "\n", everything.get_text("\n")).strip(), "clean": "\n".join(s.content for s in page.slices), "warnings": page.warnings})


async def locked(request):
    """What a plain download says about an address, beside what the engine says."""
    if no := request.app.state.allowance.refuses(request):
        return problem(no, 429)
    try:
        url = str((await read_body(request, 4000)).get("url") or "").strip()
        engine = request.app.state.engine
        plain = await asyncio.wait_for(engine.fetcher.get(url), 15)
        said = await asyncio.wait_for(engine.inspect(url, ""), 25)
        return JSONResponse({"status": plain.status, "address": plain.url, "reply": said})
    except Blocked as e:
        return JSONResponse({"status": None, "address": url, "reply": {"error": {"code": "blocked", "message": str(e)}}})
    except ValueError as e:
        return problem(str(e))
    except Exception:
        return problem("That address could not be reached.", 502)


async def examples(request):
    kept = {p.stem for p in RECORDED.glob("*.json")}
    return JSONResponse([{**x, "recorded": x["id"] in kept} for x in EXAMPLES])


async def recorded(request):
    if request.path_params["id"] not in {x["id"] for x in EXAMPLES} or not (path := RECORDED / f"{request.path_params['id']}.json").exists():
        return problem("There is no recorded run of this question.", 404)
    return FileResponse(path, media_type="application/json")


class Allowance:
    """On a public page (GUI_OPEN=1) everybody may ask, but nobody can use up all the search credit."""
    EACH, ALL = (15, 3600), (300, 24 * 3600)  # so many questions in so many seconds: per visitor, and together

    def __init__(self):
        self.asked: dict[str, list[float]] = {}
        if "GUI_HOURLY_LIMIT" in os.environ:
            self.EACH = int(os.environ["GUI_HOURLY_LIMIT"]), 3600
        if "GUI_DAILY_LIMIT" in os.environ:
            self.ALL = int(os.environ["GUI_DAILY_LIMIT"]), 24 * 3600

    def refuses(self, request) -> str:
        if os.environ.get("GUI_OPEN") != "1":
            return ""
        # the load balancer adds the visitor's address at the end; whatever stands before it, the visitor may have made up
        who = request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or (request.client.host if request.client else "")
        now = time.monotonic()
        self.asked = {k: left for k, times in self.asked.items() if (left := [t for t in times if now - t < self.ALL[1]])}
        if sum(map(len, self.asked.values())) >= self.ALL[0]:
            return "Today's live questions are used up. Choose Recorded to see the examples."
        mine = self.asked.setdefault(who, [])
        if sum(now - t < self.EACH[1] for t in mine) >= self.EACH[0]:
            return "You have reached the hourly limit. Choose Recorded or try again later."
        mine.append(now)
        return ""


class Gate:
    """Asks for a password if GUI_PASSWORD is set, because every question uses up search credit.
    With GUI_OPEN=1 the page itself is open to everybody, and only the engine's own calls need it."""

    def __init__(self, app):
        self.app, self.word, self.open = app, os.environ.get("GUI_PASSWORD", ""), os.environ.get("GUI_OPEN") == "1"
        small = os.environ.get("FLAME_LOW_MEMORY") == "1"
        self.limited = {"/demo/ask", "/demo/trap", "/demo/locked"} if small else {"/demo/ask"}
        self.busy = asyncio.Semaphore(1 if small else 3)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        # Never expose the unmetered engine API if the public site's password is missing.
        if self.open and path in server.LIMITS and not self.word:
            return await Response("API disabled.", 403)(scope, receive, send)
        if self.word and path != "/health" and (not self.open or path in server.LIMITS):
            given = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
            with contextlib.suppress(ValueError):
                given = base64.b64decode(given.removeprefix("Basic ")).decode("utf-8", "replace").partition(":")[2]
            if not secrets.compare_digest(given.encode(), self.word.encode()):
                return await Response("Password needed.", 401, {"WWW-Authenticate": 'Basic realm="Horsepower"'})(scope, receive, send)
        # Hold the slot for the entire response stream, including disconnects.
        if path in self.limited:
            if self.busy.locked():
                return await problem("The engine is busy. Try again in a few seconds.", 429)(scope, receive, send)
            async with self.busy:
                return await self.app(scope, receive, send)
        await self.app(scope, receive, send)


def make_app():
    app = server.make_app()
    app.state.contract, app.state.allowance = app, Allowance()
    engine_life = app.router.lifespan_context

    @contextlib.asynccontextmanager
    async def life(a):
        async with engine_life(a):
            watch(a.state.finder)
            yield
    app.router.lifespan_context = life
    app.router.routes += [
        Route("/", lambda r: FileResponse(FILES / "index.html", headers={"Cache-Control": "no-cache"})),
        Route("/health", lambda r: PlainTextResponse("ok")),
        Route("/demo/examples", examples), Route("/demo/recorded/{id}", recorded),
        Route("/demo/ask", ask, methods=["POST"]), Route("/demo/trap", trap, methods=["POST"]), Route("/demo/locked", locked, methods=["POST"]),
        Mount("/gui", StaticFiles(directory=FILES, check_dir=False)),
    ]
    return app


async def record():
    app = make_app()
    RECORDED.mkdir(exist_ok=True)
    async with app.router.lifespan_context(app):
        two = asyncio.Semaphore(2)

        async def one(x):
            async with two:
                events = [e async for e in one_question(app, x["query"], x["role"])]
            good = any(e["type"] == "call" and e["path"] == "/open" and "content" in e["reply"] for e in events)
            if good:
                (RECORDED / f"{x['id']}.json").write_text(json.dumps({"on": time.strftime("%Y-%m-%d"), "events": events}, ensure_ascii=False, separators=(",", ":")))
            print(x["id"], "kept" if good else "FAILED, the older recording stays", flush=True)
        await asyncio.gather(*map(one, EXAMPLES))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    server.allow_open_files()
    if args.record:
        asyncio.run(record())
    else:
        print(f"Horsepower is at http://{args.host}:{args.port}", flush=True)
        uvicorn.run(Gate(make_app()), host=args.host, port=args.port, log_level="warning")
