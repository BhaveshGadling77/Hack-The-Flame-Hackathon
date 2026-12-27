"""Where candidate links come from: a site's own search, or a web search provider."""
import asyncio
import json
import os
import re
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

from .fetch import netloc
from .text import past_date, squash


@dataclass
class Hit:
    url: str
    title: str = ""
    snippet: str = ""
    date: str | None = None
    rank: int = 0
    ad: bool = False
    who: str = ""  # the person a question describes without naming them
    sure: str = ""  # why this is the original source: it was looked up by name, not found by searching
    then: str = ""  # what to search for next, now that the name is known
    place: int = 0  # which lookup found it. The first ones are the most certain
    dated: tuple = ()  # (version, day it came out) of the releases asked about, now that they are known
    aside: bool = False  # the release next to the one asked about, only there to check it against


TRACKING = re.compile(r"([?&])(?:(?:(?:utm_\w+|fbclid|gclid|msclkid|srsltid|mc_[ce]id|hs_amp|_hs(?:enc|mi)|refer|ref_src|mkt_tok|trk|spm|igshid|_g[al]|ncid|plcmt)=[^&#]*|ref=[^&#]*\.[^&#]*|pg=(?!\d)[^&#]*|source=(?:post_page|rss|twitter|linkedin|newsletter|email|social)[^&#]*"
                      r"|action=(?:edit|save|raw|history|info|print|show))(?:&|(?=#|$)))+", re.I)  # who sent the visitor and to do what, but not which page


def plain(url: str) -> str:
    """The address without what does not matter: "/blog/react%2D19?ref=news.site" is /blog/react-19."""
    url = re.sub(r"%(?:2[DE]|3\d|4[1-9A-F]|5[0-9AF]|6[1-9A-F]|7[0-9AE])", lambda m: chr(int(m[0][1:], 16)), url, flags=re.I)
    return re.sub(r"(?<=[^:/])//+", "/", TRACKING.sub(r"\1", url).rstrip("?&"))


def article_address(host: str, title: str) -> str:
    return f"https://{host}/wiki/" + quote(title.replace(" ", "_"), safe="()',!:/")


def one_address(url: str) -> str:
    """An old copy, the raw text or a preview of an encyclopedia article is still that article, so give the article itself."""
    url = url.split("#")[0]
    parts = urlsplit(url)
    if not (site := re.fullmatch(r"([a-z-]{2,12})(?:\.m)?\.wikipedia\.org", parts.netloc.lower())):
        return url
    if parts.path.startswith("/wiki/"):
        title = unquote(parts.path[6:])
    elif m := re.match(r"/(?:api/rest_v1/page/[\w-]+|w/rest\.php/v1/page)/([^/]+)", parts.path):
        title = unquote(m[1])
    else:
        title = dict(parse_qsl(parts.query)).get("title", "") if parts.path.endswith("/index.php") else ""
    title = title.removeprefix(f"{site[1]}:")
    return article_address(f"{site[1]}.wikipedia.org", title) if title else url


def fill_search_url(template: str, query: str, role: str | None) -> list[str]:
    q = quote(query, safe="")
    if re.search(r"\{[^}]*\}|%s", template):
        def sub(m):
            return quote(role or "", safe="") if "role" in m.group().lower() else q
        return [re.sub(r"\{[^}]*\}|%s", sub, template)]
    parts = urlsplit(template)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    names = [k for k, _ in pairs]
    slot = next((k for k, v in pairs if not v), None) or next((k for k in names if k in ("q", "query", "search", "s", "term", "text")), None)
    if slot:
        return [urlunsplit(parts._replace(query=urlencode([(k, query if k == slot else v) for k, v in pairs])))]
    return [urlunsplit(parts._replace(query=urlencode([*pairs, (name, query)]))) for name in ("q", "query")]


def read_results(reply) -> list[Hit]:
    """Results from a search page of unknown shape: JSON or HTML."""
    text = reply.text()
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    hits: list[Hit] = []
    if data is not None:
        def visit(node):
            if isinstance(node, dict):
                low = {k.lower(): v for k, v in node.items()}
                url = next((low[k] for k in ("url", "link", "href", "permalink", "path") if isinstance(low.get(k), str)), None)
                if url:
                    pick = lambda *ks: next((squash(BeautifulSoup(str(low[k]), "lxml").get_text(" ")) for k in ks if low.get(k)), "")
                    hits.append(Hit(urljoin(reply.url, url), pick("title", "name", "heading"),
                                    pick("snippet", "description", "summary", "excerpt", "text", "content")[:600],
                                    past_date(pick("date", "updated", "modified", "published", "page_age")), len(hits),
                                    bool(low.get("sponsored") or low.get("ad"))))
                for v in node.values():
                    visit(v)
            elif isinstance(node, list):
                for v in node:
                    visit(v)
        visit(data)
    else:
        soup = BeautifulSoup(text, "lxml")
        for junk in soup.select("nav, footer, script, style"):
            junk.decompose()
        seen = set()
        for a in soup.select("a[href]"):
            href = urljoin(reply.url, a["href"]).split("#")[0]
            title = squash(a.get_text(" "))
            if not href.startswith("http") or not title or href in seen or urlsplit(href).path == urlsplit(reply.url).path and netloc(href) == netloc(reply.url):
                continue
            if urlsplit(href).path in ("", "/") and netloc(href) == netloc(reply.url):
                continue
            seen.add(href)
            box = a.find_parent(["li", "article", "tr", "dd"]) or a.find_parent("div") or a
            around = squash(box.get_text(" ")) if len(box.select("a[href]")) <= 4 else title
            label = " ".join([*box.get("class", []), *(a.get("rel") or [])]) + " " + around[:40]
            hits.append(Hit(href, title, around[:600], past_date(around), len(hits),
                            bool(re.search(r"\b(?:sponsored|promoted|ad|advert\w*)\b", label, re.I))))
    return hits


def keys(name: str) -> list[str]:
    """Every key set for a service: NAME, NAME_2, NAME_3 and so on. One line can also hold several, with commas between them."""
    lines = [os.environ.get(n, "") for n in (name, *(f"{name}_{i}" for i in range(2, 10)))]
    return list(dict.fromkeys(k for line in lines for k in re.split(r"[\s,;]+", line) if k))


class WebSearch:
    """Asks every provider that has a key, at the same time, and merges the lists. Keyless search is the fallback."""

    def __init__(self, fetcher):
        self.http = fetcher.http
        self.memo: dict[tuple, list[Hit]] = {}
        self.kept = None  # replies of the last day, on disk
        self.arrived: dict[str, list[Hit]] = {}  # what each search has brought so far, while slower services are still busy
        self.last_error = ""
        self.free_turn = asyncio.Lock()
        self.resting: dict[tuple, float] = {}  # (provider, key) -> until when not to ask with it, because it is used up, not valid or too busy
        self.cut_off: set[str] = set()  # searches that got no reply from some service because the connection was too slow or broke

    @property
    def providers(self):
        table = [("YDC_API_KEY", self._you), ("BRAVE_API_KEY", self._brave), ("TAVILY_API_KEY", self._tavily),
                 ("EXA_API_KEY", self._exa), ("SERPER_API_KEY", self._serper)]
        return [(f, left) for name, f in table if (left := self._left(f, keys(name)))]

    def _left(self, ask, secrets) -> list[str]:
        """The keys that still work, in the order they are listed. The last ones are the reserve."""
        return [k for k in secrets if time.monotonic() >= self.resting.get((ask.__name__, k), 0)]

    def _refused(self, ask, secret, e: Exception) -> bool:
        """Note what went wrong. True if it was the key, so that another one may do better."""
        self.last_error = f"{ask.__name__.strip('_')}: {type(e).__name__}"  # no detail: it could contain a key
        reply = getattr(e, "response", None)
        status, said = getattr(reply, "status_code", 0), str(e) if reply is None else reply.text[:300]
        spent = status in (401, 402, 403, 432, 433) or bool(re.search(r"not enough credits|limit exceeded", said, re.I))
        if spent or status == 429:  # asking again with it only costs time
            self.resting[(ask.__name__, secret)] = time.monotonic() + (300 if spent else 15)
        return spent or status == 429

    async def _ask(self, ask, secrets, patience, *what, **only) -> list:
        """One service. When a key is used up, the next one takes over within the same call."""
        end, asked, days = time.monotonic() + patience, "|".join([ask.__name__.strip("_"), what[0], str(what[1] or ""), only.get("site", "")]), what[1]
        if self.kept and (reply := self.kept.get(asked, days)):
            return reply
        for secret in secrets:
            try:
                reply = await asyncio.wait_for(ask(*what, secret, **only), end - time.monotonic())
                if self.kept:
                    self.kept.put(asked, reply)
                return reply
            except Exception as e:
                if isinstance(e, (TimeoutError, httpx.TransportError)):
                    self.cut_off.add(what[0])
                if not self._refused(ask, secret, e):
                    break
        return []

    async def search(self, query: str, days: int | None = None, main: bool = True) -> list[Hit]:
        """`main` is the question as it was asked. When the keyless service has to stand in, its slow single line is kept for those."""
        self.last_error = ""
        key = (query, days)
        if key in self.memo:
            return self.memo[key]

        async def ask(fn, secrets, patience) -> list[Hit]:
            raw = await self._ask(fn, secrets, patience, query[:380], days)
            found = [Hit(one_address(u), squash(t or ""), squash(s or "")[:600], past_date(d), i)
                     for i, (u, t, s, d) in enumerate(raw) if str(u).startswith("http")]
            self.arrived.setdefault(query, []).extend(found)
            return found

        if len(self.arrived) > 500:
            self.arrived.clear()
            self.cut_off.clear()
        self.cut_off.discard(query[:380])
        begun = time.monotonic()
        free = self._left(self._you_free, [""])
        stand_in = free and main and keys("YDC_API_KEY") and not self._left(self._you, keys("YDC_API_KEY"))
        lists = await asyncio.gather(*(ask(f, k, 4.5) for f, k in self.providers), *([ask(self._you_free, free, 7)] if stand_in else []))
        hits = [h for found in reversed(lists) for h in found] if stand_in else [h for found in lists for h in found]
        if not hits:  # a connection that dropped for a moment is often back by now, so ask the services again while the keyless one is tried
            if query[:380] in self.cut_off:
                await asyncio.sleep(begun + 1.5 - time.monotonic())  # it may have failed at once
            again = self.providers if query[:380] in self.cut_off else []
            lists = await asyncio.gather(*(ask(f, k, 3.5 if stand_in else 6) for f, k in again), *([ask(self._you_free, free, 6)] if free and not stand_in else []))
            hits = [h for found in lists for h in found]
        if not hits and not free and not self.providers:
            self.last_error = self.last_error or "every search service is out of credit"
        if hits:
            self.memo[key] = hits
        return hits

    async def within(self, site: str, query: str) -> list[Hit]:
        """Results from one site only, or nothing when no provider with a key can do that."""
        key = (site, query)
        if key in self.memo:
            return self.memo[key]
        for name, ask in (("SERPER_API_KEY", self._serper), ("YDC_API_KEY", self._you), ("BRAVE_API_KEY", self._brave), ("EXA_API_KEY", self._exa),
                          ("TAVILY_API_KEY", self._tavily), ("YDC_API_KEY", self._you_free)):
            secrets = self._left(ask, [""] if ask == self._you_free else keys(name))
            if not keys(name) or not secrets:
                continue
            only = {"site": site} if ask in (self._exa, self._tavily) else {}
            raw = await self._ask(ask, secrets, 5 if ask == self._you_free else 4, query[:330] if only else f"site:{site} {query[:330]}", None, **only)
            hits = [Hit(one_address(u), squash(t or ""), squash(s or "")[:600], past_date(d), i) for i, (u, t, s, d) in enumerate(raw) if netloc(str(u)).endswith(site)]
            if hits:
                self.memo[key] = hits
                return hits
        return []

    async def _json(self, method, url, **kw):
        r = await self.http.request(method, url, follow_redirects=True, timeout=7, **kw)
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _you_rows(d):
        res = d.get("results") or {}
        return [(r.get("url"), r.get("title"), " ".join([r.get("description") or "", *(r.get("snippets") or [])]), r.get("page_age"))
                for r in [*(res.get("web") or []), *(res.get("news") or [])[:3]]]

    async def _you(self, q, days, key):
        body = {"query": q, "count": 12} | ({"freshness": _bucket(days)} if days else {})
        return self._you_rows(await self._json("POST", "https://ydc-index.io/v1/search", json=body, headers={"X-API-Key": key}))

    async def _you_free(self, q, days, _):
        args = {"query": q, "count": 12} | ({"freshness": _bucket(days)} if days else {})
        for wait in (1.2, 2.5, 0):  # the keyless tier refuses bursts, so go one at a time and back off
            async with self.free_turn:
                r = await self.http.post("https://api.you.com/mcp/free", timeout=7, headers={"Accept": "application/json, text/event-stream"},
                                         json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "you-search", "arguments": args}})
            text = r.text
            if text.startswith(("event:", "data:")):
                text = next(x[5:] for x in text.split("\n") if x.startswith("data:"))
            res = json.loads(text).get("result") or {}
            if not res.get("isError"):
                break
            if not wait or "rate" not in res["content"][0]["text"].lower():
                raise RuntimeError(res["content"][0]["text"])
            await asyncio.sleep(wait)
        return self._you_rows(res.get("structuredContent") or json.loads(res["content"][0]["text"]))

    async def _brave(self, q, days, key):
        params = {"q": q, "count": 12} | ({"freshness": {"day": "pd", "week": "pw", "month": "pm", "year": "py"}[_bucket(days)]} if days else {})
        d = await self._json("GET", "https://api.search.brave.com/res/v1/web/search", params=params, headers={"X-Subscription-Token": key})
        return [(r["url"], r.get("title"), " ".join([r.get("description") or "", *(r.get("extra_snippets") or [])]), r.get("page_age"))
                for r in (d.get("web") or {}).get("results", [])]

    async def _tavily(self, q, days, key, site=None):
        body = {"query": q, "max_results": 12} | ({"time_range": _bucket(days)} if days else {}) | ({"include_domains": [site]} if site else {})
        d = await self._json("POST", "https://api.tavily.com/search", json=body, headers={"Authorization": f"Bearer {key}"})
        return [(r["url"], r.get("title"), r.get("content"), r.get("published_date")) for r in d.get("results", [])]

    async def _exa(self, q, days, key, site=None):
        d = await self._json("POST", "https://api.exa.ai/search", headers={"x-api-key": key},
                             json={"query": q, "numResults": 10, "contents": {"highlights": True}} | ({"includeDomains": [site]} if site else {}))
        return [(r["url"], r.get("title"), " ".join(r.get("highlights") or []), r.get("publishedDate")) for r in d.get("results", [])]

    async def _serper(self, q, days, key):
        d = await self._json("POST", "https://google.serper.dev/search", headers={"X-API-KEY": key}, json={"q": q, "num": 10})
        return [(r["link"], r.get("title"), r.get("snippet"), r.get("date")) for r in d.get("organic", [])]


def _bucket(days: int) -> str:
    return "day" if days <= 1 else "week" if days <= 7 else "month" if days <= 31 else "year"
