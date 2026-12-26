"""Loads pages the cheapest way that works, and answers inspect and open."""
import asyncio
import os
import re
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from urllib.parse import urldefrag, urljoin

from bs4 import BeautifulSoup

from .fetch import Blocked, Fetcher, host, netloc
from .guard import scrub
from .page import RELATED, Page, Slice, focused_rows, get_slice, is_pdf, parse, rank_slices
from .text import clip, coverage, words

CHALLENGE = re.compile(r"just a moment|attention required|verify(?:ing)? (?:that )?you are (?:a )?human|are you a robot|unusual traffic|captcha", re.I)
MAX_OUTLINE = 24


def _follow_parent():
    """Run in each helper process: quit when the engine does, even if it was killed."""
    parent = os.getppid()

    def watch():
        while os.getppid() == parent:
            time.sleep(1)
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


class Engine:
    def __init__(self):
        self.fetcher = Fetcher()
        self.pages: dict[tuple, tuple[float, Page]] = {}
        self.loading: dict[tuple, asyncio.Task] = {}
        self.seen: dict[tuple, list[str]] = {}
        self.css: dict[str, str] = {}
        self.workers = ProcessPoolExecutor(3, initializer=_follow_parent)  # PDF parsing is heavy and would otherwise stall every other request

    async def close(self):
        await self.fetcher.close()
        self.workers.shutdown(wait=False, cancel_futures=True)

    async def _parse(self, reply, css="", quick=False) -> Page:
        if is_pdf(reply):
            return await asyncio.get_running_loop().run_in_executor(self.workers, parse, reply, css, quick)
        return await asyncio.to_thread(parse, reply, css)

    async def load(self, url: str, account: dict | None = None, max_age: float = 30, render: bool = True, full: bool = False) -> Page:
        url = urldefrag(url.strip())[0]
        session = self.fetcher.session(account, url)
        key = (url, session.key if session and session.allows(url) else "", render, full)
        for k in (key, (*key[:2], True, True)):
            hit = self.pages.get(k)
            if hit and time.monotonic() - hit[0] <= max_age:
                return hit[1]
        task = self.loading.get(key)
        if task is None:
            task = self.loading[key] = asyncio.create_task(self._load(url, session, render, full))
            task.add_done_callback(lambda t: (self.loading.pop(key, None), t.cancelled() or t.exception()))
        page = await asyncio.shield(task)  # a caller that gives up still leaves the page cached for its retry
        self.pages[key] = (time.monotonic(), page)
        if len(self.pages) > 400:
            for k in sorted(self.pages, key=lambda k: self.pages[k][0])[:100]:
                del self.pages[k]
        return page

    async def _load(self, url, session, render, full) -> Page:
        page = await self._read(url, session, render, not full)
        if page.locked and session and session.allows(url) and await self.fetcher.login(session):
            page = await self._read(url, session, render, not full)
        if full:
            await self._append_next_pages(page, session)
            self._note_changes(url, page)
        return page

    async def _read(self, url, session, render, quick=False) -> Page:
        reply = await self.fetcher.get(url, session)
        if reply.status in (403, 429, 503) and (reply.status != 503 or CHALLENGE.search(reply.text()[:4000])):
            page = await self._parse(reply)
            if not page.locked:
                raise Blocked(f"The site refused this request (HTTP {reply.status}).")
            return page
        if reply.status >= 500:
            raise RuntimeError(f"The site had an error (HTTP {reply.status}).")
        css = await self._styles(reply) if "html" in reply.ctype else ""
        page = await self._parse(reply, css, quick)
        if CHALLENGE.search(page.title) and len(page.text) < 1500:
            raise Blocked("The site asked for a human check, which this engine does not bypass.")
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

    async def _styles(self, reply) -> str:
        """Same-host stylesheets can hide text, so read them. Usually one small request, cached."""
        soup = BeautifulSoup(reply.text()[:60000], "lxml")
        urls = [urljoin(reply.url, x["href"]) for x in soup.select("link[rel~=stylesheet][href]")]
        urls = [u for u in urls if netloc(u) == netloc(reply.url)][:3]

        async def one(u):
            if u not in self.css:
                try:
                    r = await self.fetcher.request("GET", u, timeout=2.5)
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
        lines = [x for x in page.text.split("\n") if x.strip()]
        before = self.seen.get(url)
        self.seen[url] = lines
        if before and before != lines:
            old, new = set(before), set(lines)
            added, gone = [x for x in lines if x not in old], [x for x in before if x not in new]
            page.warn("other", "Changed since this engine last read it. "
                      + (f"Now: {clip(added[0], 110)} " if added else "") + (f"Before: {clip(gone[0], 110)}" if gone else ""))

    # ------------------------------------------------------------ endpoints

    async def inspect(self, url: str, query: str, account=None) -> dict:
        page = await self.load(url, account, full=True)
        if page.status in (404, 410) and not any(w["code"] == "not_found" for w in page.warnings):
            page.warn("not_found", "The page says this address does not exist.")
        ranked = [s for _, s in rank_slices(page, query)]
        chosen = ranked[:MAX_OUTLINE]
        outline = []
        for s in chosen:
            if focus := focused_rows(s, query):
                outline.append(focus)
            outline.append(s)
        if links := related_links(page, query):
            outline.append(links)
        warnings = list(page.warnings)
        if len(ranked) > MAX_OUTLINE:
            warnings.append({"code": "other", "detail": f"Showing the {MAX_OUTLINE} best-matching slices of {len(ranked)}. Inspect again with other words to see others."})
        return {"outline": [{"slice_id": s.id, "kind": s.kind, "title": s.title, "tokens": s.tokens} for s in outline],
                "warnings": warnings}

    async def open(self, url: str, slice_id: str, account=None) -> dict:
        page = await self.load(url, account, max_age=180, full=True)
        s = related_links(page, "") if slice_id == "links" else get_slice(page, slice_id)
        if s is None:
            if page.locked:
                return {"error": {"code": "blocked", "message": "This page needs a login."}}
            return {"error": {"code": "not_found", "message": "No such slice. Inspect the page again for current ids."}}
        content = s.content.encode()[:250_000].decode("utf-8", "ignore")
        return {"slice_id": slice_id, "kind": s.kind, "content": content, "date": page.date, "warnings": page.warnings}


def related_links(page: Page, query: str) -> Slice | None:
    """Pages this one points to that could change or complete the answer: amendments, sources, newer versions."""
    q, best = words(query), {}
    for url, text in page.links:
        if url == page.url or len(text) < 3:
            continue
        text, _ = scrub(text)
        score = 2 * bool(RELATED.search(text)) + 2 * coverage(q, words(text)) + (url == page.successor) * 3
        if RELATED.search(text) or url == page.successor:
            best[url] = max(best.get(url, (0, ""))[0], score), text
    if not best:
        return None
    lines = [f"- {t}: {u}" for u, (_, t) in sorted(best.items(), key=lambda kv: -kv[1][0])[:15]]
    return Slice("links", "section", "Related pages linked from here", "\n".join(lines))


__all__ = ["Engine", "Blocked", "host"]
