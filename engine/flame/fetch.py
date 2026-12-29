"""Getting pages: a fast HTTP path, logins scoped to one host, and headless Chrome when a page needs it."""
import asyncio
import base64
import hashlib
import ipaddress
import os
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from .names import Backend, Names

UA = "Mozilla/5.0 (compatible; FlameEngine/0.1; search engine for agents)"
MAX_BYTES = 30_000_000
SMALL_HOST_MAX_BYTES = 4_000_000
TEST_SITES = ".sites.hack.produck.dev"
# Other companies' scripts that count visitors, show ads or ask for consent. They say nothing about what is on the page, and waiting for them often doubles the time.
TRACKERS = re.compile(
    r"analytics|doubleclick|googletagmanager|googlesyndication|googleadservices|adservice|adsystem|adobedtm|adobedc|omtrdc|demdex|everesttech|facebook|fbcdn|hotjar|clarity\.ms|segment\.(?:io|com)|mixpanel|amplitude|"
    r"optimizely|newrelic|nr-data|sentry|datadoghq|bat\.bing|licdn|linkedin|ads-twitter|tiktok|quantserve|quantcount|scorecardresearch|criteo|taboola|outbrain|marketo|mktoresp|hs-(?:scripts|banner)|drift|intercom|onetrust|cookielaw|"
    r"trustarc|cookiebot|usercentrics|didomi|privacy-mgmt|wcpstatic|shortbread|clientlogger|clrt\.ai|marketing\.aws\.dev|telemetry|pixel|beacon", re.I)


class Blocked(Exception):
    """The site refused us, or the address is off limits."""


@dataclass
class Reply:
    url: str
    status: int
    headers: dict
    body: bytes
    rendered: bool = False
    charts: list = field(default_factory=list)
    large: int = 0  # the size of a PDF that is too large to fetch whole. `body` then holds only its first part.
    texts: list | None = None  # the text of its pages, once read
    count: int = 0  # how many pages it has
    meta: dict = field(default_factory=dict)

    @property
    def ctype(self) -> str:
        return self.headers.get("content-type", "").split(";")[0].strip().lower()

    def text(self) -> str:
        m = re.search(r"charset=([\w-]+)", self.headers.get("content-type", ""), re.I)
        for enc in filter(None, (m and m[1], "utf-8", "cp1252")):
            try:
                return self.body.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return self.body.decode("utf-8", "replace")


def host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def netloc(url: str) -> str:
    return urlsplit(url).netloc.lower()


class Session:
    """One supplied test account. Its cookie and password only ever go to the site it was supplied for."""

    def __init__(self, account: dict, url: str):
        self.username = account.get("username") or ""
        self.password = account.get("password") or ""
        self.login_url = account.get("login_url") or ""
        self.scope = netloc(self.login_url) or (netloc(url) if host(url).endswith(TEST_SITES) else "")
        raw = "\0".join([self.scope, self.login_url, self.username, self.password, account.get("cookie") or ""])
        self.key = hashlib.sha256(raw.encode()).hexdigest()[:16]
        self.cookies: dict[str, str] = {}
        for part in (account.get("cookie") or "").split(";"):
            name, eq, value = part.strip().partition("=")
            if eq and name.lower() not in ("path", "domain", "expires", "max-age", "samesite"):
                self.cookies[name] = value
        self.tried: dict[str, bool] = {}  # way of signing in -> did the site let us through its form
        self.basic = False  # the site wants name and password with every request
        self.state = None  # what the browser remembers after signing in there
        self.lock = asyncio.Lock()

    def allows(self, url: str) -> bool:
        return bool(self.scope) and netloc(url) == self.scope


# The least time between two requests, in seconds. The SEC shuts out for ten minutes whoever asks more than ten times a second,
# and several questions about company reports can arrive at once.
PACE = {"sec.gov": 0.125 * float(os.environ.get("FLAME_PACE") or 1)}  # FLAME_PACE=3 when three engines run side by side


class Fetcher:
    def __init__(self):
        self._turns: dict[str, float] = {}
        self.low_memory = os.environ.get("FLAME_LOW_MEMORY") == "1"
        self.allow_local = os.environ.get("FLAME_ALLOW_LOCAL") == "1"
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(18, connect=9), follow_redirects=False,
            limits=httpx.Limits(max_connections=200, max_keepalive_connections=60),
            headers={"User-Agent": UA, "Accept-Language": "en;q=0.9,*;q=0.5",
                     "Accept": "text/html,application/xhtml+xml,application/pdf,application/json;q=0.9,*/*;q=0.8"})
        self.names = Names()
        pool = getattr(self.http._transport, "_pool", None)
        if hasattr(pool, "_network_backend"):
            pool._network_backend = Backend(pool._network_backend, self.names)
        self.sessions: dict[str, Session] = {}
        self._pw = self._browser = None
        self._browser_lock = asyncio.Lock()
        self._render_slots = asyncio.Semaphore(4)

    async def close(self):
        await self.http.aclose()
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    def session(self, account: dict | None, url: str) -> Session | None:
        if not account:
            return None
        s = Session(account, url)
        return self.sessions.setdefault(s.key, s)

    async def check(self, url: str):
        """Pages are untrusted, so a link must not be able to point us at this machine or its network."""
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise Blocked("Only http and https addresses can be opened.")
        if self.allow_local:
            return
        try:
            addresses = await self.names.find(parts.hostname)
        except (OSError, UnicodeError):
            raise httpx.ConnectError(f"No such host: {parts.hostname}")
        if not all(ipaddress.ip_address(a).is_global for a in addresses):
            raise Blocked("That address is on a private network.")

    async def _turn(self, url: str):
        """Wait until this site may be asked again."""
        site = ".".join(host(url).split(".")[-2:])
        if gap := PACE.get(site):
            now = time.monotonic()
            self._turns[site] = turn = max(now, self._turns.get(site, 0) + gap)
            await asyncio.sleep(turn - now)

    async def request(self, method: str, url: str, session: Session | None = None, data=None, timeout=None) -> Reply:
        for _ in range(8):
            await self.check(url)
            await self._turn(url)
            headers = {}
            if session and session.allows(url) and session.cookies:
                headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in session.cookies.items())
            if session and session.allows(url) and session.basic:
                headers["Authorization"] = "Basic " + base64.b64encode(f"{session.username}:{session.password}".encode()).decode()
            async with self.http.stream(method, url, headers=headers, data=data,
                                        timeout=timeout or httpx.USE_CLIENT_DEFAULT) as r:
                if session and session.allows(url):
                    for name, value in r.cookies.items():
                        session.cookies[name] = value
                self.http.cookies.clear()
                if r.status_code == 401 and session and session.allows(url) and not session.basic and session.username and re.match(r"\s*basic\b", r.headers.get("www-authenticate", ""), re.I):
                    session.basic = True
                    continue
                if r.is_redirect and r.headers.get("location"):
                    url = urljoin(url, r.headers["location"])
                    if r.status_code in (301, 302, 303):
                        method, data = "GET", None
                    continue
                body, large = await self._body(r, method)
                return Reply(url, r.status_code, {k.lower(): v for k, v in r.headers.items()}, body, large=large)
        raise Blocked("Too many redirects.")

    async def _body(self, r, method: str) -> tuple[bytes, int]:
        """Read a reply. If a large file crawls in, fetch the rest of it in several parts at once instead of giving up on it.
        A PDF that would still take too long is left to be read in place: then its size is returned with what has arrived."""
        chunks, total = [], int(r.headers.get("content-length") or 0)
        # Avoid buffering large responses or starting parallel range requests on small hosts.
        if self.low_memory:
            size = 0
            async for chunk in r.aiter_bytes(chunk_size=64_000):
                size += len(chunk)
                if size > SMALL_HOST_MAX_BYTES:
                    raise Blocked("This document is too large for this server.")
                chunks.append(chunk)
            return b"".join(chunks), 0
        whole_file = method == "GET" and r.status_code == 200 and r.headers.get("accept-ranges") == "bytes" and not r.headers.get("content-encoding")
        pdf = "pdf" in r.headers.get("content-type", "")
        if whole_file and pdf and total > MAX_BYTES:
            return b"", total

        async def read():
            size = 0
            async for chunk in r.aiter_bytes():
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_BYTES:
                    break
        if not (whole_file and 400_000 < total <= MAX_BYTES):
            await read()
            return b"".join(chunks), 0
        whole, rest = asyncio.create_task(read()), None
        try:
            await asyncio.wait({whole}, timeout=2.5)
            if not whole.done() and sum(map(len, chunks)) < total * 0.6:
                have = b"".join(chunks)
                if pdf and total > 8_000_000 and (total - len(have)) / max(1, len(have) / 2.5 * 4) > 9:
                    return have, total
                rest = asyncio.create_task(self._parts(r, len(have), total))
                while not (whole.done() and rest.done()):
                    await asyncio.wait({t for t in (whole, rest) if not t.done()}, return_when=asyncio.FIRST_COMPLETED)
                    if rest.done() and not rest.exception():
                        return have + rest.result(), 0
                    if whole.done() and not whole.exception():
                        break
            await whole
            return b"".join(chunks), 0
        finally:
            for t in (whole, rest):
                if t and not t.done():
                    t.cancel()

    async def _parts(self, r, start: int, total: int) -> bytes:
        headers = {k: v for k, v in r.request.headers.items() if k.lower() not in ("host", "accept-encoding")} | {"Accept-Encoding": "identity"}
        if tag := r.headers.get("etag"):
            headers["If-Range"] = tag
        step = max(150_000, (total - start) // 4 + 1)

        async def part(a: int) -> bytes:
            b = min(total, a + step) - 1
            await self._turn(str(r.url))
            got = await self.http.get(str(r.url), headers=headers | {"Range": f"bytes={a}-{b}"})
            if got.status_code != 206 or len(got.content) != b - a + 1:
                raise RuntimeError("This site does not send files in parts.")
            return got.content
        return b"".join(await asyncio.gather(*(part(a) for a in range(start, total, step))))

    def piece(self, reply: Reply, session: Session | None = None):
        """A function that fetches any part of this file."""
        headers = {"Accept-Encoding": "identity"}
        if session and session.allows(reply.url) and session.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in session.cookies.items())

        async def fetch(a: int, b: int) -> bytes:
            for attempt in range(3):
                try:
                    await self.check(reply.url)
                    await self._turn(reply.url)
                    got = await self.http.get(reply.url, headers=headers | {"Range": f"bytes={a}-{b - 1}"})
                    if got.status_code == 206 and len(got.content) == b - a:
                        return got.content
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                await asyncio.sleep(0.2 * attempt)
            raise RuntimeError("This site does not send files in parts.")
        return fetch

    async def get(self, url: str, session: Session | None = None, timeout=None, method: str = "GET") -> Reply:
        begun, cut, busy = time.monotonic(), 0, False
        while True:
            try:
                reply = await self.request(method, url, session, timeout=timeout)
            except (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ReadError) as e:  # an overloaded server cuts every second connection, and serves the next one
                cut += 1
                if cut > 3 or "No such host" in str(e) or time.monotonic() - begun > 9:
                    raise
                await asyncio.sleep(0.2 * cut)
                continue
            if reply.status in (429, 500, 502, 503, 504) and not busy:
                busy, wait = True, reply.headers.get("retry-after", "")
                await asyncio.sleep(min(float(wait), 3) if wait.isdigit() else 0.5)
                continue
            return reply

    async def login(self, session: Session, way: str = "form") -> bool:
        """Sign in through the site's own form, once per account: by sending the form, or in a browser when a script or several steps are involved."""
        async with session.lock:
            if way not in session.tried:
                session.tried[way] = False
                if session.login_url and session.username and session.password:
                    try:
                        session.tried[way] = await (self._send_form if way == "form" else self._sign_in_browser)(session)
                    except Blocked:
                        raise
                    except Exception:
                        pass
            return session.tried[way]

    async def _send_form(self, session: Session) -> bool:
        page = await self.request("GET", session.login_url, session)
        soup = BeautifulSoup(page.text(), "lxml")
        secret = soup.select_one("input[type=password]")
        form = secret.find_parent("form") if secret else None
        if form is None or not (form.get("action") or form.get("method")) or not secret.get("name"):  # a script sends it, or the password is asked for later
            return False
        action, fields, user_done = urljoin(page.url, form.get("action") or page.url), {}, False
        for i in form.select("input[name], button[name]"):
            kind = (i.get("type") or ("submit" if i.name == "button" else "text")).lower()
            if kind == "password":
                fields[i["name"]] = session.password
            elif kind in ("text", "email", "tel") and not user_done:
                fields[i["name"]], user_done = session.username, True
            elif kind in ("hidden", "submit") or (kind == "checkbox" and i.has_attr("checked")):
                fields[i["name"]] = i.get("value", "")
        if not session.allows(action):
            return False
        reply = await self.request("GET" if (form.get("method") or "").lower() == "get" else "POST", action, session, data=fields)
        return reply.status < 400

    async def _sign_in_browser(self, session: Session) -> bool:
        await self.check(session.login_url)
        async with self._render_slots:
            context = await (await self.browser()).new_context(user_agent=UA, service_workers="block", accept_downloads=False)
            try:
                async def gate(route):  # the name and the password must not leave the site they belong to
                    allowed = session.allows(route.request.url) or route.request.method == "GET" and session.password not in route.request.url
                    await (route.continue_() if allowed else route.abort())
                await context.route("**/*", gate)
                page = await context.new_page()
                await page.goto(session.login_url, wait_until="domcontentloaded", timeout=8000)
                name = page.locator("input[type=email]:visible, input[type=text]:visible, input[type=tel]:visible, input:not([type]):visible").first
                secret = page.locator("input[type=password]:visible").first
                await page.locator("input:visible").first.wait_for(timeout=4000)
                await page.evaluate("()=>document.querySelectorAll('form').forEach(f=>{f.noValidate=true})")
                if await name.count():
                    await name.fill(session.username)
                if not await secret.count():
                    await name.press("Enter")
                    await secret.wait_for(timeout=5000)
                await secret.fill(session.password)
                before = page.url
                await secret.press("Enter")
                for _ in range(30):  # until the form is gone
                    await page.wait_for_timeout(120)
                    if page.url != before or not await page.locator("input[type=password]:visible").count():
                        break
                await self._settle(page, 2)
                session.state = await context.storage_state()
                at = host(session.login_url)
                session.cookies |= {c["name"]: c["value"] for c in session.state["cookies"] if at == c["domain"].lstrip(".") or at.endswith("." + c["domain"].lstrip("."))}
                return not await page.locator("input[type=password]:visible").count()
            finally:
                await context.close()

    async def browser(self):
        if self.low_memory:
            raise RuntimeError("Browser rendering is disabled in low-memory mode.")
        async with self._browser_lock:
            if self._browser is None or not self._browser.is_connected():
                from playwright.async_api import async_playwright
                self._pw = self._pw or await async_playwright().start()
                self._browser = await self._pw.chromium.launch(channel="chrome", headless=True)
            return self._browser

    async def render(self, url: str, session: Session | None = None, budget: float = 9, until: str = "") -> Reply:
        """The page as a browser shows it. `until` is JavaScript that says whether what we came for is there."""
        await self.check(url)
        site = ".".join(host(url).split(".")[-2:])
        async with self._render_slots:
            begun = time.monotonic()
            known = session if session and session.allows(url) else None
            context = await (await self.browser()).new_context(
                user_agent=UA, service_workers="block", accept_downloads=False, viewport={"width": 1280, "height": 1600},
                storage_state=known.state if known and known.state else None,
                http_credentials={"username": known.username, "password": known.password, "origin": "{0.scheme}://{0.netloc}".format(urlsplit(url))} if known and known.basic else None)
            try:
                if session and session.allows(url):
                    parts = urlsplit(url)
                    await context.add_cookies([
                        {"name": k, "value": v, "url": f"{parts.scheme}://{parts.netloc}/"}
                        for k, v in session.cookies.items()])

                async def gate(route):
                    try:
                        asked = host(route.request.url)
                        if route.request.resource_type in ("image", "media", "font") or not asked.endswith(site) and TRACKERS.search(asked):
                            return await route.abort()
                        await self.check(route.request.url)
                        await route.continue_()
                    except Exception:
                        try:
                            await route.abort()
                        except Exception:
                            pass

                await context.route("**/*", gate)
                page = await context.new_page()
                page.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
                response = await page.goto(url, wait_until="domcontentloaded", timeout=budget * 1000)
                if until:
                    try:
                        await page.wait_for_function(until, timeout=max(1, min(budget / 2, begun + budget - 1.5 - time.monotonic())) * 1000)
                    except Exception:
                        pass  # then it is judged on what there is
                await self._settle(page, 1 if until else min(5, budget / 2))
                for _ in range(0 if until else 6):
                    if not await page.evaluate(CLICK_MORE):
                        break
                    await self._settle(page, 1.5)
                region = await page.evaluate(REGION) if until else ""
                charts = await page.evaluate(READ_CHARTS)
                await page.evaluate(MARK_HIDDEN)
                html = await page.content()
                return Reply(page.url, response.status if response else 200,
                             {"content-type": "text/html; charset=utf-8"}, html.encode(), True, charts, meta={"region": region})
            finally:
                await context.close()

    @staticmethod
    async def _settle(page, seconds: float):
        """Wait until the visible text stops changing, not for a fixed time."""
        last, calm = None, 0
        for _ in range(int(seconds / 0.15)):
            now = await page.evaluate(
                "()=>{const t=document.body?document.body.innerText:'';return [t.length,/\\bloading\\b|please wait/i.test(t.slice(0,3000))&&t.length<3000]}")
            calm = calm + 1 if now == last and now[0] and not now[1] else 0
            if calm >= 3:
                return
            last = now
            await page.wait_for_timeout(150)


CLICK_MORE = r"""()=>{
  const re=/^\s*(load|show|view|see)\s+(\d+\s+)?(more|all|older|earlier|remaining)\b(?!\s+(options?|actions?|settings|tools))[^.]{0,30}$/i;
  for(const b of document.querySelectorAll('button,[role=button]')){
    if(b.dataset.ffClicked==='3'||b.disabled||b.type==='submit'&&b.form) continue;
    if(re.test(b.innerText||'')&&b.offsetParent){b.dataset.ffClicked=String(+(b.dataset.ffClicked||0)+1);b.click();return true}
  } return false}"""

# More prices in the page's tables than the page had without its scripts, and no place left where one is still to come.
PRICES_IN = r"""()=>{const t=[...document.querySelectorAll('table,[role=table]')].map(x=>x.innerText).join('\n');
  return (t.match(/[$€£]\s?\d/g)||[]).length>%d&&!/\{[^{}]*price|[$€£]\s?-{1,2}(?!\d)/i.test(t)}"""

# Prices often differ by region. This is the one the page has chosen, as its menu shows it.
REGION = r"""()=>{
  const menus=[...document.querySelectorAll('select')].map(s=>[s.options[s.selectedIndex]?s.options[s.selectedIndex].text:'',(s.getAttribute('aria-label')||'')+s.id+s.name])
    .concat([...document.querySelectorAll('[aria-haspopup=listbox],[role=combobox],button[aria-haspopup]')].map(b=>[b.innerText||b.value||'',b.getAttribute('aria-label')||'']));
  const hit=menus.map(([v,n])=>[v.trim(),n]).find(([v,n])=>v&&v.length<40&&(/region/i.test(n)||/^(?:US|EU|UK|Asia|Europe|Canada|Africa|Middle East|South America|Central|East|West|North|South)\b/.test(v)));
  return hit?hit[0]:''}"""

READ_CHARTS = r"""()=>{
  const out=[];
  const near=c=>{const f=c.closest('figure,section,article,div');const h=f&&f.querySelector('figcaption,h1,h2,h3,h4');
    return c.getAttribute('aria-label')||(h&&h.innerText)||c.id||'Chart'};
  try{for(const c of document.querySelectorAll('canvas')){
    const g=window.Chart&&window.Chart.getChart&&window.Chart.getChart(c);
    if(g) out.push({title:near(c),labels:g.data.labels||[],series:g.data.datasets.map(d=>({name:d.label||'value',data:d.data}))});}
  }catch(e){}
  try{if(window.echarts) for(const d of document.querySelectorAll('[_echarts_instance_]')){
    const o=window.echarts.getInstanceByDom(d).getOption();
    out.push({title:(o.title&&o.title[0]&&o.title[0].text)||near(d),labels:(o.xAxis&&o.xAxis[0]&&o.xAxis[0].data)||[],
      series:o.series.map(s=>({name:s.name||'value',data:s.data}))});}
  }catch(e){}
  return JSON.parse(JSON.stringify(out)).slice(0,20)}"""

# The browser knows the real computed styles, so record what a person could not have seen.
MARK_HIDDEN = r"""()=>{
  for(const h of document.querySelectorAll('*')) if(h.shadowRoot){
    const d=document.createElement('div');d.innerHTML=h.shadowRoot.innerHTML;h.appendChild(d);h.style.display=h.style.display||'block'}
  const rgb=s=>(s.match(/[\d.]+/g)||[]).map(Number);
  const bg=e=>{for(;e;e=e.parentElement){const s=getComputedStyle(e);if(s.backgroundImage!=='none')return null;const c=rgb(s.backgroundColor);if(c.length<4||c[3]>0.5)return c}return [255,255,255]};
  for(const e of document.body.querySelectorAll('*')){
    const own=[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim());
    const s=getComputedStyle(e),r=e.getBoundingClientRect();
    let hide=s.display==='none'||s.visibility==='hidden'||+s.opacity<0.05;
    if(!hide&&own){
      hide=parseFloat(s.fontSize)<3||r.right+scrollX<0||r.bottom+scrollY<0||(r.width<=1||r.height<=1)&&s.overflow!=='visible'&&s.display!=='inline';
      if(!hide){const c=rgb(s.color),b=bg(e);
        hide=c.length===4&&c[3]<0.05||!!b&&Math.abs(c[0]-b[0])+Math.abs(c[1]-b[1])+Math.abs(c[2]-b[2])<24}}
    if(hide&&!e.closest('svg')) e.setAttribute('data-ff-hidden','1');
  }}"""
