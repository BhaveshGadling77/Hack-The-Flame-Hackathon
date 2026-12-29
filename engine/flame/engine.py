"""Loads pages the cheapest way that works, and answers inspect and open."""
import asyncio
import hashlib
import json
import os
import re
import signal
import sys
import threading
import time
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urldefrag, urljoin

from .fetch import TEST_SITES, PRICES_IN, Blocked, Fetcher, Reply, host, netloc
from .guard import scrub
from .large import LargePdf
from .page import PRICED, RELATED, Page, Slice, as_tables, best_passages, fill_in, parse_plain_copy, focused_rows, item_rows, get_slice, is_pdf, moved_to, parse, rank_slices, stamped, thread_note
from .reference import ENCYCLOPEDIA
from .jobs import subject
from .text import clip, coverage, est_tokens, find_date, steady, words

CHALLENGE = re.compile(r"just a moment|attention required|verify(?:ing)? (?:that )?you are (?:a )?human|are you a robot|unusual traffic|captcha", re.I)
MAX_OUTLINE = 24  # without a question: what is on the page
CONFIRMS = 130  # tokens for a second source that says the same as the first
SMALL = 8  # a page with no more slices than this is listed in full
NEXT_BEST = 1  # with one: this many slices after the answer. Everything an agent is sent costs it tokens, and the last entry leads to the rest.
SAME_MOMENT = 1.5  # seconds
FILL_BY = 15  # seconds a page may take altogether when a browser has to put its prices in. Callers wait 20
# Official documents that never change once published. They are kept on disk, so a slow archive is only waited for once.
PERMANENT = re.compile(r"^https://(?:www\.)?(?:sec\.gov/Archives/|govinfo\.gov/content/pkg/|static\.case\.law/|aclanthology\.org/[^?]+\.pdf$)")
SHELF = Path(__file__).parent.parent / "logs" / "documents"
sys.setrecursionlimit(max(sys.getrecursionlimit(), 10_000))  # a page can be nested thousands of levels deep
WORKERS = max(2, min(6, (os.cpu_count() or 4) // 2))
PASSING = re.compile(r"\b\d+ (?:seconds?|minutes?|hours?|days?) ago\b|\b(?:just now|visitors? online|page views?|generated (?:at|in|on)|server time)\b", re.I)  # different on every visit
SIGNED = re.compile(r"\b(?:signed|logged) in\b|\b(?:sign|log) ?(?:in|out)\b", re.I)


def _follow_parent():
    """Run in each helper process: quit when the engine does, even if it was killed."""
    parent = os.getppid()

    def watch():
        while os.getppid() == parent:
            time.sleep(1)
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


def read_in_time(reply, css="", quick=False, limit: float = 60) -> Page:
    """Read a page in a helper process. No page may keep one busy for good, however oddly it is written."""
    def stop(*_):
        raise TimeoutError("This page takes too long to read.")
    signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, limit)
    try:
        return parse(reply, css, quick)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


class Engine:
    def __init__(self):
        self.fetcher = Fetcher()
        # One visitor question can start dozens of reads before any page is parsed.
        self.read_slots = asyncio.Semaphore(3) if self.fetcher.low_memory else None
        self.page_limit = 32 if self.fetcher.low_memory else 400
        self.reply_limit = 12_000_000 if self.fetcher.low_memory else 150_000_000
        self.pages: dict[tuple, tuple[float, Page]] = {}
        self.loading: dict[tuple, asyncio.Task] = {}
        self.getting: dict[tuple, asyncio.Task] = {}
        self.kept: dict[tuple, tuple[float, Reply]] = {}  # large downloads of the last few minutes
        self.large: dict[tuple, LargePdf] = {}  # PDFs that are read in place
        self.seen: dict[tuple, list[str]] = {}
        self.css: dict[str, str] = {}
        self.finishing: set[asyncio.Task] = set()
        self.given: dict[tuple, float] = {}  # when /inspect or /open last handed out this page
        self.beside: set[tuple] = set()  # (url, query) of results listed after a page that has the very rows asked about
        self.following: set[tuple] = set()  # (url, query) of results that only confirm a first one from the source itself
        self.alone: set[tuple] = set()  # (url, query) of a page that was given as the only result, because it is the source and has what is asked
        self.leading: set[tuple] = set()  # (url, query) of first results for a role. The others are second choices, so they are kept short
        self.who: dict[str, str] = {}  # question -> the person it describes, once found
        self.dated: dict[str, tuple] = {}  # question -> the releases it is about, as (version, day), once found
        self.asked: dict[tuple, list[str]] = {}  # (url, query) -> what the role that was given this result cares about
        # Reading a page is pure computation. In other processes it can't stall the requests that arrive meanwhile.
        self.workers = ProcessPoolExecutor(1 if self.fetcher.low_memory else WORKERS, initializer=_follow_parent)

    async def warm(self):
        """Start the helper processes before the first request needs them."""
        loop = asyncio.get_running_loop()
        await asyncio.gather(*(loop.run_in_executor(self.workers, time.sleep, 0.2) for _ in range(WORKERS)))

    async def close(self):
        await self.fetcher.close()
        if self.fetcher.low_memory:
            await asyncio.to_thread(self.workers.shutdown, cancel_futures=True)
        else:
            self.workers.shutdown(wait=False, cancel_futures=True)

    async def _parse(self, reply, css="", quick=False) -> Page:
        if is_pdf(reply) or len(reply.body) > 15_000:
            return await asyncio.get_running_loop().run_in_executor(self.workers, read_in_time, reply, css, quick)
        return await asyncio.to_thread(parse, reply, css)

    def _recheck(self, account, url: str, part: str) -> bool:
        """Is somebody coming back to a page they were given before? Then they want it as it is now, not our copy.
        Calls that arrive together belong to one question and may share a copy."""
        url = urldefrag(url.strip())[0]
        session = self.fetcher.session(account, url)
        key, now = (url, session.key if session and session.allows(url) else "", part), time.monotonic()
        before, self.given[key] = self.given.get(key), now
        while len(self.given) > 3000:
            del self.given[next(iter(self.given))]
        return before is not None and now - before > SAME_MOMENT and not PERMANENT.match(url)

    async def load(self, url: str, account: dict | None = None, max_age: float = 30, render: bool = True, full: bool = False) -> Page:
        url = urldefrag(url.strip())[0]
        session = self.fetcher.session(account, url)
        key = (url, session.key if session and session.allows(url) else "", render, full)
        for k in ((*key[:2], r, f) for f in ((True, False) if not full else (True,)) for r in (True, False)):
            hit = self.pages.get(k)
            if hit and time.monotonic() - hit[0] <= max_age and (k[2] or not render or not hit[1].needs_js):
                return hit[1]
        task = self.loading.get(key)
        if task is None:
            base = None
            if full and max_age > SAME_MOMENT:  # /find usually read this page a moment ago, so build on that
                hits = [h for r in (True, False) if (h := self.pages.get((*key[:2], r, False))) and time.monotonic() - h[0] <= 60]
                base = next((p for _, p in hits if not p.quick and not p.locked and (p.rendered or not p.needs_js)), None)
            task = self.loading[key] = asyncio.create_task(self._load(url, session, render, full, base, max_age <= SAME_MOMENT))
            task.add_done_callback(lambda t: (self.loading.pop(key, None), t.cancelled() or t.exception()))
        page = await asyncio.shield(task)  # a caller that gives up still leaves the page cached for its retry
        self.pages[key] = (time.monotonic(), page)
        if session is None and (at := urldefrag(page.url)[0]) != url:  # it was forwarded: the same page under its own address
            self.pages[(at, *key[1:])] = (time.monotonic(), page)
        if len(self.pages) > self.page_limit:
            for k in sorted(self.pages, key=lambda k: self.pages[k][0])[:self.page_limit // 4]:
                del self.pages[k]
        return page

    async def _load(self, url, session, render, full, base=None, again=False) -> Page:
        begun = time.monotonic()
        page = replace(base, slices=list(base.slices), warnings=list(base.warnings), links=list(base.links)) if base else await self._read(url, session, render, not full, again)
        for way in ("form", "browser"):
            if (page.locked or page.part_locked) and session and session.allows(url) and await self.fetcher.login(session, way):
                page = await self._read(url, session, render, not full, again=True)
        if (page.locked or page.part_locked) and session and session.state and render:  # signed in, but only the browser knows it
            drawn = await self._parse(await self.fetcher.render(url, session))
            page = page if drawn.locked else drawn
        if full:
            await self._append_next_pages(page, session)
            if note := thread_note(page):
                page.warn("other", note)
            self._note_changes((url, session.key if session else ""), page)
            if page.unpriced and not page.rendered and not self.fetcher.low_memory and (left := FILL_BY - (time.monotonic() - begun)) > 3:
                await self._fill(page, session, left)
        return page

    async def _fill(self, page: Page, session, left: float):
        """A script puts the prices into this page, so take them from a browser. The text we have is kept: a browser hides the parts that are folded up."""
        have = sum(len(PRICED.findall(s.content)) for s in page.slices if s.kind == "table")
        try:
            drawn = await asyncio.wait_for(self.fetcher.render(page.url, session, budget=left - 1, until=PRICES_IN % have), left)
            if fill_in(page, await self._parse(drawn), drawn.meta.get("region") or ""):
                return
        except Exception:
            pass
        if not PRICED.search(page.text):
            page.warn("partial", "A script puts the prices into this page and that failed, so they are missing here.")

    async def _get(self, url: str, session=None) -> Reply:
        """One download serves everyone who wants the document at that moment, and a large one is kept for a few minutes."""
        key = (url, session.key if session and session.allows(url) else "")
        if (kept := self.kept.get(key)) and time.monotonic() - kept[0] < 300:
            return kept[1]
        task = self.getting.get(key)
        if task is None:
            task = self.getting[key] = asyncio.create_task(self._download(url, session))
            task.add_done_callback(lambda t: (self.getting.pop(key, None), t.cancelled() or t.exception()))
        reply = await asyncio.shield(task)
        if reply.status == 200 and (len(reply.body) > 200_000 or reply.large):
            self.kept[key] = (time.monotonic(), reply)
            while sum(len(r.body) for _, r in self.kept.values()) > self.reply_limit:
                del self.kept[next(iter(self.kept))]
        return reply

    async def _download(self, url: str, session=None) -> Reply:
        if not PERMANENT.match(url):
            return await self.fetcher.get(url, session)
        file = SHELF / hashlib.sha256(url.encode()).hexdigest()[:32]
        try:
            if time.time() - file.stat().st_mtime < 30 * 86400:
                head, _, body = (await asyncio.to_thread(file.read_bytes)).partition(b"\n")
                about = json.loads(head)
                if about["url"] == url and about["size"] == len(body):
                    return Reply(url, 200, {"content-type": about["type"]}, body)
        except (OSError, ValueError, KeyError):
            pass
        reply = await self.fetcher.get(url, session)
        if reply.status == 200 and reply.body and not reply.large:
            def keep():
                SHELF.mkdir(parents=True, exist_ok=True)
                part = file.with_suffix(f".{os.getpid()}")
                part.write_bytes(json.dumps({"url": url, "type": reply.ctype, "size": len(reply.body)}).encode() + b"\n" + reply.body)
                part.replace(file)
            try:
                await asyncio.to_thread(keep)
            except OSError:
                pass
        return reply

    async def _read(self, url, session, render, quick=False, again=False) -> Page:
        if self.read_slots is not None:
            async with self.read_slots:
                return await self._read_page(url, session, False, quick, again)
        return await self._read_page(url, session, render, quick, again)

    async def _read_page(self, url, session, render, quick, again) -> Page:
        for _ in range(3):
            reply = await (self.fetcher.get(url, session) if again else self._get(url, session))
            if not (url := moved_to(reply)):
                break
        if reply.status in (403, 429, 503) and (reply.status != 503 or CHALLENGE.search(reply.text()[:4000])):
            page = await self._parse(reply)
            if not page.locked:
                raise Blocked(f"The site refused this request (HTTP {reply.status}).")
            return page
        if reply.status >= 500:
            raise RuntimeError(f"The site had an error (HTTP {reply.status}).")
        if reply.large:
            return await self._read_in_place(reply, session, quick)
        css = await self._styles(reply) if "html" in reply.ctype else ""
        page = await self._parse(reply, css, quick)
        if CHALLENGE.search(page.title) and len(page.text) < 1500:
            raise Blocked("The site asked for a human check, which this engine does not bypass.")
        if page.needs_js and page.plain and not session:  # many manuals offer the whole text to programs, which is quicker and surer than a browser
            try:
                copy = await asyncio.wait_for(self._get(page.plain), 6)
                if copy.status == 200 and not copy.body.lstrip().startswith(b"<"):
                    whole = await asyncio.to_thread(parse_plain_copy, copy, page)
                    if len(whole.text) > max(300, len(page.text)):
                        return whole
            except Exception:
                pass  # a browser can still read it
        if page.needs_js and render:
            try:
                drawn = await self.fetcher.render(reply.url, session)
                better = await self._parse(drawn)
                better.status = page.status if page.status != 200 else better.status
                if len(better.text) >= len(page.text) * 0.5 or better.locked:
                    return better
            except Blocked:
                raise
            except Exception:
                page.warn("partial", "This page needs a browser to load fully and that failed, so content may be missing.")
        elif page.needs_js:
            page.warn("partial", "This page builds its content with JavaScript.")
        return page

    async def _read_in_place(self, reply: Reply, session, quick: bool) -> Page:
        """A PDF too large to download: read as many of its pages as there is time for, and go on with the rest afterwards."""
        key = (reply.url, session.key if session and session.allows(reply.url) else "")
        pdf = self.large.get(key)
        if pdf is None:
            pdf = self.large[key] = LargePdf(self.fetcher.piece(reply, session), reply.large, reply.body)
            while len(self.large) > 8:
                del self.large[next(iter(self.large))]
        whole = await pdf.read(60 if quick else 1500, 13 if quick else 15)
        if not pdf.texts:
            raise asyncio.TimeoutError
        page = await self._parse(replace(reply, body=b"%PDF-", texts=list(pdf.texts), count=pdf.count, meta=pdf.meta), "", quick)
        if not whole and not quick:
            async def rest():
                if await pdf.read(1500, 45):  # the next call gets all of it
                    for k in [k for k in self.pages if k[0] == reply.url]:
                        del self.pages[k]
            task = asyncio.create_task(rest())
            self.finishing.add(task)
            task.add_done_callback(lambda t: (self.finishing.discard(t), t.cancelled() or t.exception()))
        return page

    async def _styles(self, reply) -> str:
        """Same-host stylesheets can hide text, so read them. Usually one small request, cached."""
        tags = re.findall(r"<link\b[^>]*>", reply.text()[:60000], re.I)
        urls = [urljoin(reply.url, m[1].replace("&amp;", "&")) for t in tags if re.search(r"rel\s*=\s*[\"']?[^\"'>]*stylesheet", t, re.I) and (m := re.search(r"href\s*=\s*[\"']?([^\"'\s>]+)", t, re.I))]
        urls = [u for u in urls if netloc(u) == netloc(reply.url)][:3]

        async def one(u):
            if u not in self.css:
                try:
                    r = await self.fetcher.request("GET", u, timeout=2.5)
                    if self.fetcher.low_memory and len(self.css) >= 16:
                        del self.css[next(iter(self.css))]
                    self.css[u] = r.text()[:300_000] if r.status == 200 else ""
                except Exception:
                    return ""
            return self.css[u]
        return "\n".join(await asyncio.gather(*map(one, urls)))

    async def _append_next_pages(self, page: Page, session):
        visited, nxt = {page.url}, page.next_page
        for n in range(2, 7):
            if not nxt or nxt in visited:
                return
            visited.add(nxt)
            try:
                more = await self._read(nxt, session, True)
            except Exception:
                break
            known = {s.content for s in page.slices}
            for s in more.slices:
                if s.content not in known:
                    page.slices.append(Slice(f"p{n}.{s.id}", s.kind, clip(f"{s.title} (page {n})", 140), s.content, s.ugc))
            page.links += more.links
            for w in more.warnings:
                page.warn(w["code"], w["detail"])
            nxt = more.next_page
        if nxt and nxt not in visited:
            page.warn("partial", f"This continues over more pages. The next one is {nxt}")

    def _note_changes(self, url, page: Page):
        """Somebody who watches a page wants to hear what is different, so say which lines changed."""
        lines = [x for x in page.text.split("\n") if x.strip() and not SIGNED.search(x) and not PASSING.search(x)]
        before = self.seen.get(url)
        self.seen[url] = lines
        if self.fetcher.low_memory and len(self.seen) > self.page_limit:
            del self.seen[next(iter(self.seen))]
        if not before or before == lines:
            return
        old, new = set(before), set(lines)
        added, gone = [x for x in lines if x not in old], [x for x in before if x not in new]
        added.sort(key=lambda x: not re.search(r"\d", x))  # a new number or date matters most
        said = []
        for x in added[:2]:  # its old version is the removed line that shares the most words
            was = max(gone, key=lambda g: coverage(words(x), words(g)), default="")
            if was and coverage(words(x), words(was)) >= 0.4:
                gone.remove(was)
                said.append(f'"{clip(was, 90)}" is now "{clip(x, 90)}"')
            else:
                said.append(f'new: "{clip(x, 110)}"')
        said += [f'gone: "{clip(x, 90)}"' for x in gone[:1]] if len(said) < 2 else []
        if said:
            page.warn("other", "Changed since this engine last read it: " + "; ".join(said) + ".")

    # ------------------------------------------------------------ endpoints

    async def inspect(self, url: str, query: str, account=None) -> dict:
        page = await self.load(url, account, max_age=SAME_MOMENT if self._recheck(account, url, "") else 30, full=True)
        if page.status in (404, 410) and not any(w["code"] == "not_found" for w in page.warnings):
            page.warn("not_found", "The page says this address does not exist.")
        also = self.asked.get((page.url, query)) or self.asked.get((urldefrag(url.strip())[0], query)) or []
        beside, who = (page.url, query) in self.beside, self.who.get(query, "")
        asked, query = query, subject(query, also)
        ranked = [s for _, s in rank_slices(page, query, also)]
        second = also and not {(page.url, asked), (urldefrag(url.strip())[0], asked)} & self.leading
        best = steady(best_passages, page, query, also, 90 if beside else 400 if second else CONFIRMS if (page.url, asked) in self.following else 0, who, self.dated.get(asked, ()))
        chosen = ranked[:MAX_OUTLINE]
        outline = []
        for s in chosen:
            if focus := steady(focused_rows, s, query):
                outline.append(focus)
            outline.append(s)
        if best:  # after an exact table match, before everything else
            outline = [s for s in outline if s.id != best.id] or [best]
            outline.insert(1 if ".rows." in outline[0].id and not also and not fact_box(page, outline[0]) and not self.dated.get(asked) else 0, best)
            outline = list({s.id: s for s in outline}.values())
        if not self.dated.get(asked) and (items := steady(item_rows, page, query)):
            outline = [items] + [s for s in outline if s.id != items.id]
        if outline and (dated := self.dated.get(asked)):
            outline[0] = steady(stamped, page, outline[0], [day for _, day in dated], otherwise=outline[0])
        if asked and not also and outline and not host(page.url).endswith(TEST_SITES) and not page.successor and self._says_it_all(page, asked, query, outline[0]):
            return listed(outline[:1], page, query)  # the first piece has it all. Without a question, the outline has the whole page
        if words(query) and outline and len(page.slices) > SMALL:
            enough = not also and coverage(words(query), words(f"{page.title} {outline[0].content}")) >= 0.85
            outline = steady(nearest, page, outline, 2 * NEXT_BEST if also else 0 if enough else NEXT_BEST, otherwise=outline)
        if links := steady(related_links, page, query):
            outline.append(links)
        if len({s.id for s in ranked} - {s.id for s in outline}):
            outline.append(rest_of(page, outline))
        return listed(outline, page, query)

    def _says_it_all(self, page: Page, asked: str, query: str, first: Slice) -> bool:
        """Whether the first piece leaves nothing open, so that listing others would only be more to read."""
        if ".rows." in first.id or self.dated.get(asked):
            return True
        has, alone = coverage(words(query), words(f"{page.title} {first.content}")), (page.url, asked) in self.alone
        if not alone and (len(set(words(query))) < 3 or (links := steady(related_links, page, query)) and CHANGED_BY.search(links.content)):
            return False  # an amendment or a correction can change the answer
        return has >= (0.6 if alone else 0.85)

    async def open(self, url: str, slice_id: str, account=None) -> dict:
        page = await self.load(url, account, max_age=SAME_MOMENT if self._recheck(account, url, slice_id) else 180, full=True)
        s = related_links(page, "") if slice_id == "links" else rest_of(page, []) if slice_id == "contents" else get_slice(page, slice_id)
        if s is None:
            if page.locked:
                return {"error": {"code": "blocked", "message": "This page needs a login."}}
            return {"error": {"code": "not_found", "message": "No such slice. Inspect the page again for current ids."}}
        said = f"From: {page.title}\n" if find_date(page.title) and not find_date(s.content) else ""  # "Release 3.50.0 On 2025-05-29" is said nowhere else
        content = (said + as_tables(s.content)).encode()[:250_000].decode("utf-8", "ignore")
        return {"slice_id": slice_id, "kind": s.kind, "content": content, "date": page.date, "warnings": _warnings(page, slice_id)}


CHANGED_BY = re.compile(r"\b(?:amend|supersed|replac|repeal|suspen|correct|errat|recall|obsolet)\w*", re.I)


def listed(outline: list[Slice], page: Page, query: str) -> dict:
    size = lambda s: est_tokens(as_tables(s.content)) if " | " in s.content else s.tokens
    return {"outline": [{"slice_id": s.id, "kind": s.kind, "title": clip(s.title, (64 if not i else 56) if words(query) else 110), "tokens": size(s)} for i, s in enumerate(outline)], "warnings": _warnings(page, outline[0].id if len(outline) == 1 else "")}


def _warnings(page: Page, slice_id: str) -> list[dict]:
    """The rows of a table are complete, even if a chart somewhere in the same report is only an image."""
    return [w for w in page.warnings if not (".rows." in slice_id and w["code"] == "partial" and w["detail"].startswith("A chart "))]


def fact_box(page: Page, rows: Slice) -> bool:
    """The box beside an encyclopedia article has a caption where a table has its column names. Rows of it out of context say little."""
    origin = next((s for s in page.slices if s.id.split("-")[0] == rows.id.split(".rows.")[0]), None)
    head = next((x for x in origin.content.split("\n") if " | " in x), "") if origin else ""
    return len({c.strip() for c in head.split(" | ")}) < 2


def nearest(page: Page, outline: list[Slice], more: int) -> list[Slice]:
    """The slice that answers, then only what an agent would open next: the whole table its rows came from, and the next best parts."""
    first, rest = outline[0], [s for s in outline[1:] if s.kind != "table" or ".rows." not in s.id]
    if ".rows." in first.id:
        origin = [s for s in page.slices if s.id.split("-")[0] in {x.split(".rows.")[0] for x in first.id.split("+")}]
        return [first, *origin[:2]]
    return [first, *rest[:more]]


def rest_of(page: Page, shown: list[Slice]) -> Slice:
    """A long page has more slices than an outline should list, so the last entry leads to all of them."""
    lines = [f"{s.id} | {clip(s.title, 90)}" for s in page.slices]
    return Slice("contents", "section", f"All {len(lines)} slices: ids and titles", "\n".join(lines[:1500]))


def related_links(page: Page, query: str) -> Slice | None:
    """Pages this one points to that could change or complete the answer: amendments, sources, newer versions."""
    q, best = words(query), {}
    for url, text in page.links:
        if url == page.url or len(text) < 3:
            continue
        text, _ = scrub(text)
        shared = coverage(q, words(text)) if q else 1
        score = 2 * bool(RELATED.search(text)) + 2 * shared + (url == page.successor) * 3
        if RELATED.search(text) and (shared or not ENCYCLOPEDIA.search(host(page.url))) or url == page.successor:  # an encyclopedia links to thousands of things
            best[url] = max(best.get(url, (0, ""))[0], score), text
    if not best:
        return None
    lines = [f"- {t}: {u}" for u, (_, t) in sorted(best.items(), key=lambda kv: -kv[1][0])[:15]]
    return Slice("links", "section", "Related pages linked from here", "\n".join(lines))


__all__ = ["Engine", "Blocked", "host"]
