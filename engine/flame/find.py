"""find: collect candidates, read the best ones, and rank them on what the pages really say."""
import asyncio
import re
import time
from collections import Counter
from dataclasses import replace
from urllib.parse import urldefrag, urlsplit

from .cases import ABOUT_IT, CASE, another_decision, archived, by_citation, cited_report, is_ruling, names_case, official_copy, readable, trusted, worth_reading_first
from .editions import BEFORE, Editions, by_year, gather_quietly, last_day, looks_back, newer, newest_year, same_series, series, stages, years_asked
from .releases import Releases
from .engine import Engine
from .fetch import TEST_SITES, Blocked, host, netloc
from .filings import Filings
from .guard import is_attack, scrub
from .jobs import BESIDE, has_facts, its_page, job, later_need, subject
from .laureates import look_up as laureates
from . import contents, decisions, registries, roles, timeline, versions
from .people import BIRTH, born, by_deed, look_up as person, names_person, ties
from .page import FITS, RELATED, Page, _subject, answering_table, holds_lines, item_rows, states, WALL
from .reference import CHATTER, COPIES_WIKIPEDIA, ENCYCLOPEDIA, by_title, look_up as encyclopedia
from .standards import look_up as standards
from .text import address_date, age_days, amendment, as_of, bm25, clip, coverage, squash, steady, undated, words
from .web import Hit, WebSearch, fill_search_url, read_results

# What each kind of job usually needs from a page. The role's own words are always used too.
ROLES = [
    (r"financ|account|procure|purchas|budget|buyer|cfo", "pricing cost price billing fee charge monthly minimum additional included overage invoice free"),
    (r"sales|commercial", "pricing price per seat plan quote discount"),
    (r"secur|ciso|infosec|risk", "security isolation isolate tenant vulnerability bug patch fix sandbox encryption key compliance threat"),
    (r"legal|lawyer|counsel|complian|privacy", "terms policy regulation law compliance liability agreement"),
    (r"engineer|develop|program|devops|architect|sre|technical", "limits documentation api reference configuration memory cpu runtime timeout"),  # after "security engineer"
    (r"market|brand", "campaign audience positioning brand"),
    (r"support|customer success|helpdesk", "troubleshooting help guide fix"),
    (r"disaster|emergency|relief|humanitarian|crisis", "crisis emergency disaster response relief humanitarian shelter displaced feeding"),
    (r"event|festival|wedding|conference|venue", "event festival crowd vendor permit catering hire"),
    (r"official|council|municipal|government|public|community|nonprofit|charity", "community programme training local public funding"),
    (r"doctor|nurse|clinic|medic|pharma", "clinical dosage treatment guideline patients"),
    (r"student|teacher|educat|beginner", "introduction explained tutorial lesson"),
    (r"journalist|report|research|analyst|academic", "data study statistics source report"),
]
VAGUE = set(words("local large small plan planner setting set up team manager person someone lead head senior junior new open"))
PRIMARY = re.compile(r"\b(?:statutes?|legislation|legislature|gazette|courts?|ordinances)\b", re.I)
HOW_TO = re.compile(r"\b(?:add|install|set(?:ting)? ?up|configur\w+|use|using|enabl\w+|upgrad\w+|migrat\w+|deploy\w*|connect|integrat\w+|get(?:ting)? started|quick ?start|how (?:do|to|can))\b", re.I)
GUIDE = re.compile(r"\b(?:docs?|documentation|guide|install\w*|get(?:ting)?[- ]started|quick ?start|reference|manual|tutorial|setup|upgrad\w+|migrat\w+)\b", re.I)
WANTS_TEST = re.compile(r"\b(?:stud(?:y|ies)|trials?|experiments?|evidence)\b|\b(?:real|actual|hands-on|independent|first-?hand)\b.{0,20}\b(?:tests?|data|results?|experience|numbers?)\b|\b(?:tested|measured|benchmark\w*|in practice)\b", re.I)
LISTICLE = re.compile(r"\b(?:top|best)\s+\d+\b|\b\d+\s+(?:best|top)\b|\bultimate (?:guide|list)\b|\bbest\b.{0,40}\b(?:20\d\d|ranked|reviewed)\b", re.I)
AFFILIATE = re.compile(r"affiliate|earn(?:s)? (?:a |us )?(?:small )?commission|sponsored (?:post|content|by)|paid partnership|we may (?:earn|receive|be compensated)", re.I)
FIRSTHAND = re.compile(
    r"\b(?:we|i)(?:'ve| have)? (?:ran|run|measured|tested|benchmarked|timed|compared|recorded|deployed|used|assigned|surveyed|sampled|randomi[sz]ed|recruited|enrolled|interviewed|observed|counted|weighed)\b|\bassigned (?:at random|randomly)\b|\b(?:our|my) (?:tests?|benchmarks?|measurements?|results?|setup|methodology)\b|\braw (?:data|results)\b|\btest (?:setup|rig)\b", re.I)
# A site's forum, mailing list or user pages are its visitors speaking, not its owner.
VISITORS = re.compile(r"/(?:message-id|pipermail|mailman\d?|mailing-?lists?|list-archives?|forums?|community|discuss(?:ions?)?|questions?|threads?|issues|users?|t)/|//(?:forums?|community|discuss|lists?|groups|answers|users?)\.", re.I)
OWN_SITE = "Official website"
HISTORY = re.compile(r"\b(?:history|about|our story|origins?|timeline|chronology|key dates|milestones|facts|heritage|overview|background)\b", re.I)
NOT_A_PAGE = re.compile(r"\.(?:png|jpe?g|gif|webp|css|js|zip|svg|mp[34])$|/(?:login|logout|signup|search|cart|shop|tickets?|donate|careers?|jobs)\b", re.I)
JOBS = re.compile(r"//(?:[\w-]+\.)*(?:indeed|glassdoor|ziprecruiter|monster|naukri|simplyhired|jooble|talent)\.\w+|linkedin\.com/jobs|/(?:jobs?|careers?|vacanc(?:y|ies))/|\bjob[-_ ](?:desc(?:ription)?|posting|opening)s?(?![a-z])|\bnow hiring\b", re.I)
JOB_TERMS = re.compile(r"\b(?:job (?:description|summary|title|type)|position (?:title|summary|overview)|reports to|essential (?:duties|functions)|(?:minimum|preferred|required) qualifications|equal opportunity employer|salary range|how to apply|the job for you)\b", re.I)
MANUAL = re.compile(r"//(?:[\w-]+\.)*(?:docs?|developers?|help|support|learn|reference)\.|/(?:docs?|documentation|reference|manual|help|support)/", re.I)
ANNOUNCED = re.compile(r"//(?:[\w-]+\.)*(?:blogs?|news)\.|/(?:blogs?|news|newsroom|press)/", re.I)
TRACKING = re.compile(r"([?&])(?:(?:utm_\w+|fbclid|gclid|msclkid|srsltid|mc_[ce]id|hs_amp|_hs(?:enc|mi)|refer|ref_src)=[^&#]*(?:&|(?=#|$)))+")  # who sent the visitor, not which page
PLAN = re.compile(r"\b(?:(?:paid|pro|free|business|enterprise|teams?|premium|plus|basic|starter|standard)\s+)?(?:plans?|pricing|prices?|tiers?|subscriptions?)\b", re.I)
SEARCH_PAGE = re.compile(r"[?&]redirect=no\b|\(disambiguation\)|[?&](?:s|search|keyword|search_query|srsearch)=[^&]+|/search(?:/|\?|$)|/api\.php\b", re.I)
BACKSTAGE = re.compile(r"\bwikipedia\.org/wiki/(?:Talk|User|User_talk|Wikipedia|Wikipedia_talk|File|Category|Template|Template_talk|Portal|Help|Special|Draft|Module):", re.I)  # editors talking about an article
QUIZ = re.compile(r"//(?:www\.)?(?:huggingface\.co/datasets|kaggle\.com/(?:datasets|code|competitions))/", re.I)
PRINTED = re.compile(r"\.pdf\b", re.I)
OFFICIAL = re.compile(r"\.(?:gov|mil|edu|int)(?:\.[a-z]{2})?$|\.(?:gov|ac|gouv|gob)\.[a-z]{2}$")


# One call may take 20 seconds. Every page that was started is waited for until LAST_MOMENT, counted from the start of the
# call. That leaves time to rank and answer. LINKS_BY is when links are followed even if a promising page is still loading.
LINKS_BY, LAST_MOMENT = 8.0, 16.0
LOOKUPS_BY = 8.0  # when the reading starts even if a lookup is still under way. Its results join in later.


GATE = re.compile(r"[/.?&](?:log-?in|sign-?in|sso|auth|consent|captcha|challenge)\b", re.I)  # a page that stands in the way of the one asked for
MOST = 3  # results. An agent reads the first few, and pays for all of them.
CAREFUL = re.compile(r"no longer current|needs a login|aimed at AI agents|different decision|about another case|job advert|older|latest|nothing newer|could not be read|not checked|repeats text|not a source|affiliate|undated|Not opened|still loading", re.I)


class Finder:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.web = WebSearch(engine.fetcher)
        self.filings = Filings(engine.fetcher)
        self.editions = Editions(engine.fetcher)
        self.releases = Releases(engine.fetcher, lambda url: engine.load(url, render=False), lambda q: self.web.search(q), lambda site, q: self.web.within(site, q))
        self.shut: set[str] = set()  # addresses that refused us
        self.members_only: set[str] = set()  # site searches that only answer after signing in
        self.preparing: set[asyncio.Task] = set()

    async def find(self, query: str, role=None, freshness=None, source=None, account=None, so_far: list | None = None) -> dict:
        start = time.monotonic()
        days = (freshness or {}).get("max_age_days")
        role_words, role_hint = _role(role)
        search_url = (source or {}).get("search_url")
        late: list[asyncio.Task] = []  # lookups that are still under way when the reading starts
        # Somebody whose job says nothing about the page they need. A private site's question is not repeated elsewhere.
        heard = asyncio.create_task(self._heard(query, role, days, bool(search_url))) if role and not account and not job(role_words) else None
        if search_url:
            hits = await self._site(search_url, query, role, account)
        else:
            hits = await self._web(query, role, role_hint, days, late)
        for u in reversed(re.findall(r"https?://[^\s\"'<>)\]]+", query)):  # an address in the question is a candidate
            hits.insert(0, Hit(u.rstrip(".,;")))
        hits = _dedupe(hits)
        if not hits and late:  # nothing else to read, so wait for them
            hits = _dedupe([h for found in await gather_quietly(*late, patience=start + LAST_MOMENT - 2 - time.monotonic()) for h in found or []])
        if not hits:
            if not search_url and self.web.last_error:  # an outage must not look like "nothing exists"
                return {"error": {"code": "internal", "message": f"Web search is unavailable, so nothing was searched. {clip(self.web.last_error, 160)}"}}
            return {"results": []}

        about = subject(query, role_words)
        order = _prerank(hits, about, role_words)
        if so_far is not None:  # if the call runs out of time, this is still an answer
            so_far[:] = [{"url": h.url, "title": clip(scrub(h.title)[0] or "Untitled", 160), "date": h.date, "trust": 0.5,
                          "why": clip(h.sure or "Found by search, but there was no time to read it.", 300)} for h in order[:6]]
        pages = await self._read(order[:24 if search_url else 16], hits, query, search_url, account, start, bool(days or role), late)
        theirs = roles.related(role) if role and not job(role_words) else {}
        if heard:
            await asyncio.wait({heard}, timeout=max(0.01, start + (7 if search_url else LAST_MOMENT) - time.monotonic()))
            theirs = roles.related(role, heard.result()) if heard.done() and not heard.cancelled() and not heard.exception() else theirs
            heard.cancel()
        results = steady(self._rank, hits, pages, about, role, role_words, days, 10 if search_url else MOST, theirs)
        if results is None:  # the ranking stumbled over one of these pages: leave the odd one out, and at worst keep the order they were found in
            for h in order[:8]:
                if results := steady(self._rank, [x for x in hits if x is not h], pages, about, role, role_words, days, 10 if search_url else MOST, theirs):
                    break
            results = results or [{"url": h.url, "title": clip(scrub(h.title)[0] or "Untitled", 160), "date": h.date, "trust": 0.5, "why": clip(h.sure or "Found by search.", 300), "exact": False, "source": False} for h in order[:MOST]]
        if search_url and (search_url, session.key if (session := self.engine.fetcher.session(account, search_url)) else "") in self.members_only and all("needs a login" in r["why"] or urlsplit(r["url"]).path in ("", "/") for r in results):
            return {"error": {"code": "blocked", "message": "This site's search needs a login, so nothing was searched. That does not mean there is nothing. Ask the person to sign in, or send their account."}}
        any_exact = any(r["exact"] for r in results[:1])
        if role_words:  # /inspect is not told the role, so remember whose answer each page is
            for r in results[:3]:
                self.engine.asked.setdefault((r["url"], query), role_words)
            if results:
                self.engine.asked[(results[0]["url"], query)] = role_words
                self.engine.leading.add((results[0]["url"], query))
            while len(self.engine.asked) > 2000:
                del self.engine.asked[next(iter(self.engine.asked))]
        if len(self.engine.beside) > 5000:
            self.engine.beside.clear()
            self.engine.leading.clear()
            self.engine.following.clear()
        self.engine.beside |= {(r["url"], query) for r in results if not r.pop("exact") and any_exact}
        if any([r.pop("source") for r in results][:1]) and not role_words:
            self.engine.following |= {(r["url"], query) for r in results[1:]}
        for r in results[:3]:  # these are opened next, so have them ready
            self._prepare(r["url"], account)
        return {"results": results}

    async def _heard(self, query: str, role: str, days, own_site: bool) -> dict[str, float]:
        """What the web talks about when this question is asked for this person."""
        if own_site:
            both = await asyncio.gather(self.web.search(f"{query} for {role}", main=False), self.web.search(query, main=False))
        else:  # these are being asked anyway
            asked, end = [(f"{subject(query, _role(role)[0])} {role}", days), (query, days)], time.monotonic() + 9
            while not all(k in self.web.memo for k in asked) and time.monotonic() < end:
                await asyncio.sleep(0.05)
            both = [self.web.memo.get(k, []) for k in asked]
        return roles.echo(*([f"{h.title} {h.snippet}" for h in hits] for hits in both)) if all(both) else {}

    def _prepare(self, url: str, account=None, full: bool = True):
        task = asyncio.create_task(self.engine.load(url, account, full=full))
        self.preparing.add(task)
        task.add_done_callback(lambda t: (self.preparing.discard(t), t.cancelled() or t.exception()))

    # -------------------------------------------------------- candidates

    async def _site(self, search_url, query, role, account) -> list[Hit]:
        raw = [w for w in re.findall(r"[\w'.-]+", query) if words(w)]
        variants = [query, " ".join(raw)]
        if len(raw) > 3:
            strong = [w for w in raw if re.search(r"\d", w) or w[:1].isupper()]
            variants += [" ".join(strong[:4])] if strong else []
            variants += sorted(raw, key=len, reverse=True)[:3]
        if role:  # a site's search only returns what we ask for, so ask for what this person needs
            core = " ".join(w for w in raw if words(w))
            mine = [w for w in re.findall(r"[\w-]+", role) if set(words(w)) - VAGUE]
            hint = [w for w in _role(role)[1].split() if w not in role.lower()]
            variants += [f"{core} {role}", *(f"{core} {w}" for w in mine[:5] + hint[:4])]
        variants = [v for v in dict.fromkeys(variants) if v.strip()]
        session = self.engine.fetcher.session(account, search_url)

        async def one(v):
            for u in fill_search_url(search_url, v, role):
                try:
                    reply = await self.engine.fetcher.get(u, session, timeout=9)
                    hits = read_results(reply)
                    if "html" in reply.ctype and (reply.status == 401 or WALL.search(re.sub(r"<[^>]+>", " ", reply.text()[:200_000]))) and (await self.engine._parse(reply)).locked:
                        hits = []
                        if session and session.allows(u) and (await self.engine.fetcher.login(session) or await self.engine.fetcher.login(session, "browser")):
                            hits = read_results(reply := await self.engine.fetcher.get(u, session, timeout=9))
                        if not hits:
                            self.members_only.add((search_url, session.key if session else ""))
                            continue
                    if not hits and "html" in reply.ctype and b"<script" in reply.body:
                        hits = read_results(await self.engine.fetcher.render(u, session, 6))
                except Exception:
                    continue
                if hits:
                    return hits
            return []

        lists = await asyncio.gather(*map(one, variants))
        merged = [h for hits in lists for h in hits]
        if len(_dedupe(merged)) < 3:  # weak search box: start from the home page too
            parts = urlsplit(search_url)
            merged.append(Hit(f"{parts.scheme}://{parts.netloc}/", rank=9))
        return merged

    async def _web(self, query, role, hint, days, late: list | None = None) -> list[Hit]:
        """Everything that searching and looking up brings in time. Lookups that need longer go on, and are left in `late`."""
        asks, begun = [query], time.monotonic()
        if role:
            about, need = subject(query, _role(role)[0]), job(_role(role)[0])
            product = " ".join(_names(about))
            asks = [f"{about} {role}"] + ([f"{product} {need.ask}" if product and need else f"{query} {' '.join(hint.split()[:3])}"] if hint else []) + asks
            if hint and (core := _core(about, hint)) != about:
                asks.append(f"{core} {' '.join(hint.split()[:2])}")
        elif len(query) > 70:
            asks.append(" ".join(w for w in re.findall(r"[\w'.-]+", query) if words(w))[:200])
        if case := CASE.search(query):  # a named case: look for the ruling, not just papers citing it
            asks.append(f"{case[0]} court opinion")
        asks += by_year(query)
        lookups = [self.filings.look_up(query), self.editions.look_up(query), self.releases.look_up(query)]
        async def seen() -> list[Hit]:
            """The first results for the question itself, as soon as any service has some."""
            while time.monotonic() < begun + 6:
                if hits := self.web.memo.get((query, days)) or self.web.arrived.get(query):
                    return hits
                await asyncio.sleep(0.1)
            return []

        load = lambda url: self.engine.load(url, render=False)

        async def described() -> list[Hit]:
            """Someone the question describes without a name."""
            return await laureates(self.engine.fetcher, query, seen) or await person(self.engine.fetcher, load, query, self.web, seen) or await by_deed(self.engine.fetcher, load, query, seen)

        if not role and not case:
            lookups += [encyclopedia(self.engine.fetcher, undated(query), self.web), by_title(self.engine.fetcher, undated(query)), described(), standards(self.engine.fetcher, load, query, seen), registries.look_up(self.engine.fetcher, query), decisions.look_up(self.engine.fetcher, query)]
            lookups += [self.web.within(site, query) for site in _kept_by(query)] + [founding(query)]

        more: list[asyncio.Task] = []

        async def begin(place, lookup):
            found = await lookup
            for h in found or []:
                h.place = place
                if h.dated:
                    self.engine.dated[query] = h.dated
                if h.sure:  # certain to be read, so start now instead of after the web search
                    self._prepare(h.url, full=False)
                if h.then:  # the question never said this name, so its own search could not look for it
                    if h.who:
                        self.engine.who[query] = h.who
                    more.append(asyncio.create_task(self.web.search(h.then, days)))
            return found
        originals = [asyncio.create_task(begin(i, x)) for i, x in enumerate(lookups, 1)]
        tasks = [asyncio.create_task(self.web.search(q, days, main=q == query)) for q in asks]
        for patience in (5, 4.5):  # don't let one slow search use up the time needed to read pages
            await asyncio.wait(tasks, timeout=patience)
            got = [t.result() for t in tasks if t.done() and not t.exception()]
            if any(got) or all(t.done() for t in tasks):
                break
        for t in tasks:
            t.cancel()
        await asyncio.wait(originals, timeout=max(0, begun + LOOKUPS_BY + 1.5 * bool(ties(query)) - time.monotonic()))
        looked_up = [t.result() or [] for t in originals if t.done() and not t.cancelled() and not t.exception()]
        if more:
            await asyncio.wait(more, timeout=max(0.5, min(4.5, begun + 11 - time.monotonic())))
        named = [replace(h, rank=h.rank + 1) for t in more if t.done() and not t.exception() for h in t.result()[:8]]
        hits = _tidy([h for hits in [*looked_up, named, *got] for h in hits], query)

        async def joins(lookup) -> list[Hit]:
            """A late lookup's results. If all it found is a name, then what a search for that name brings."""
            known = len(more)
            found = _tidy(list(await lookup or []), query)
            after = await asyncio.gather(*more[known:], return_exceptions=True)
            return found + _tidy([replace(h, rank=h.rank + 1) for x in after if isinstance(x, list) for h in x[:4]], query)
        for t in originals:
            if not t.done() and late is not None:
                late.append(asyncio.create_task(joins(t)))
                late[-1].add_done_callback(lambda t: t.cancelled() or t.exception())
        if role:
            hits = await self._from_index(hits, query, role) + hits
        if wanted := versions.asked(query):  # the manual of the version asked for, when the search only knew another one
            own = [h for h in hits if _owns(host(h.url), query)]
            there = {h.url for h in hits}
            hits = [replace(h, url=u, date=None, sure="") for h in own[:6] if (u := versions.same_page_for(h.url, wanted)) and u not in there] + hits
        return by_citation(query) + hits

    async def _from_index(self, hits, query, role) -> list[Hit]:
        """The pages that the maker's own manual lists for just what this job needs, whether or not a search returned them."""
        names = words(" ".join(_names(query)))
        shelves = _manuals([h for h in hits if MANUAL.search(h.url) and _owns(host(h.url), query)], names)
        if not shelves:
            return []
        folder, pages = next((x for x in await asyncio.gather(*(contents.pages_of(self.engine.fetcher, u) for u in shelves)) if x[1]), ("", []))
        role_words, hint = _role(role)
        whole_site = urlsplit(folder).path.count("/") < 3  # it lists other products as well
        picks = contents.for_job(pages, job(role_words), set(words(role)) - VAGUE, set(words(hint)), names if whole_site else [])
        return [Hit(u, title, clip(more, 300), None, 1) for u, title, more in picks]

    async def _read(self, first, hits, query, search_url, account, start, days_or_role=False, late=()) -> dict[str, Page]:
        """Read all of these at once, and what they link to. A slow page is never given up on while the call still has time.
        Nor is a lookup in `late`: what it finds joins the hits, and is read as well."""
        pages: dict[str, Page] = {}
        reading: dict[asyncio.Task, Hit] = {}

        def begin(batch):
            self.shut -= {h.url for h in batch}
            for i, h in enumerate(batch):
                reading[asyncio.create_task(self.engine.load(h.url, account, render=i < 5))] = h
        begin(first)
        promising = {t for i, (t, h) in enumerate(reading.items()) if i < 6 or h.sure or official_copy(h.url) or OFFICIAL.search(host(h.url))}
        room, followed, fresh = 8 if search_url else 4, False, {}
        steps = 0 if search_url or days_or_role else 5  # pages of the subject's own site
        priced = 0
        looking = set(late)
        while (reading or looking) and (left := start + LAST_MOMENT - time.monotonic()) > 0:
            pause = left if followed else max(0.01, min(left, start + LINKS_BY - time.monotonic()))
            done, _ = await asyncio.wait({*reading, *looking}, timeout=pause, return_when=asyncio.FIRST_COMPLETED)
            came = []
            for t in done & looking:
                looking.discard(t)
                if found := [] if t.cancelled() or t.exception() else t.result():
                    began = {h.url for h in reading.values()} | set(pages)
                    hits[:] = _dedupe([*found, *hits])
                    begin([h for h in hits if h.url not in began and any(h.url == f.url for f in found)])
            for t in done & set(reading):
                came.append(h := reading.pop(t))
                if t.cancelled() or t.exception():
                    if not t.cancelled() and "No such host" in str(t.exception()):
                        pages[h.url] = Page(h.url, status=404)  # a site that is gone is no source for anything
                    elif not t.cancelled() and isinstance(t.exception(), Blocked):
                        self.shut.add(h.url)
                elif not (page := t.result()).blank or page.locked or page.status in (404, 410):
                    pages[h.url] = page
                    if page.unpriced and t in promising and priced < 2:  # that takes a browser several seconds, so start while the others are read
                        priced += 1
                        self._prepare(urldefrag(page.url)[0], account)
                    if t in promising or h in first or h.title == OWN_SITE:
                        fresh[h.url] = page
                else:  # loaded but blank: not evidence of anything
                    self.shut.add(h.url)
            if steps and (arrived := {h.url: pages[h.url] for h in came if h.url in pages}) and (extra := self._own_site(arrived, hits, query)[:steps]):
                steps -= len(extra)
                hits += extra
                begin(extra)
            if any(self._settles(u, p, query) for u, p in fresh.items() if u in pages):
                break  # the exact row, on the very page the question names. The rest keeps loading, but can't change the answer.
            if not looking and not any(h.sure for h in reading.values()) and len([h for h in hits if _certain(h, pages.get(h.url), query)]) > 1:
                break  # only these will be shown, see _rank
            # Links are followed as soon as the promising pages are in, while the slower ones keep loading.
            if fresh and room and (followed or not promising & set(reading) or time.monotonic() >= start + LINKS_BY):
                extra = self._follow(fresh, hits, query, search_url)[:room]
                room, followed, fresh = room - len(extra), True, {}
                hits += extra
                begin(extra)
            elif time.monotonic() >= start + LINKS_BY:
                followed = True
        for t in {*reading, *looking}:  # a download itself goes on, so opening the page later is quick
            t.cancel()
        return pages

    def _own_site(self, arrived: dict[str, Page], hits, query) -> list[Hit]:
        """From an encyclopedia's article to the official site of its subject, and there through the menu to the page that says what is asked."""
        q, known, own = words(query), {h.url.rstrip("/") for h in hits}, {h.url for h in hits if h.title == OWN_SITE}
        topic, out = set(q) - set(_subject(query)), {}
        for url, page in arrived.items():
            told = states(page, query)
            if told is None:
                return []
            if url in own and not told:
                for link, text in page.links:
                    if _owner(link) != _owner(url) or link.rstrip("/") in known or NOT_A_PAGE.search(link):
                        continue
                    said = f"{text} {re.sub(r'[-_/]', ' ', urlsplit(link).path)}"
                    score = len(topic & set(words(said))) + bool(HISTORY.search(said)) - 0.1 * urlsplit(link).path.count("/")
                    if score > 0.5:
                        out[link] = max(score, out.get(link, 0))
            elif ENCYCLOPEDIA.search(host(url)) and coverage(words(page.title.split(" - ")[0]), q) == 1:
                for link, text in page.links:
                    if link.rstrip("/") not in known and _owner(link) != _owner(url) and _names_its_site(link, text):
                        out[link] = 9
                        break
        return [Hit(u, OWN_SITE, rank=4) for u in sorted(out, key=lambda u: -out[u])[:2]]

    def _settles(self, url: str, page: Page, query: str) -> bool:
        if not ENCYCLOPEDIA.search(host(url)) or not years_asked(query):
            return False
        if not re.search(rf"\b(?:{'|'.join(map(str, years_asked(query)))})\b", page.title):  # the article on all of them can look right before the one for that year is in
            return False
        extra, shared = _beside(page.title, words(query))
        return not extra and -shared >= 3 and answering_table(page, query)[0] >= FITS + 1

    def _follow(self, pages: dict[str, Page], hits, query, search_url) -> list[Hit]:
        """One hop: newer versions, amendments, notices and original sources that search did not return."""
        q, known, out, case = words(query), {h.url.rstrip("/") for h in hits}, {}, CASE.search(query)
        wants_newest = newest_year(query)
        for url, page in pages.items():
            about_it = coverage(words(page.title.split(" - ")[0]), q) == 1
            for link, text in page.links:
                if link.rstrip("/") in known or link in out or link == page.url:
                    continue
                if about_it and re.fullmatch(r"official (?:web)?site", text.strip(), re.I) and ENCYCLOPEDIA.search(host(url)):
                    out[link] = (4, Hit(link, OWN_SITE, rank=3))  # the encyclopedia says whose word counts on this
                    continue
                same = netloc(link) == netloc(url) or (host(link).endswith(TEST_SITES) and host(url).endswith(TEST_SITES))
                if not same or re.search(r"\.(?:png|jpe?g|gif|css|js|zip|svg)$|/(?:login|logout|signup|search|cart)\b", link):
                    continue
                score = 1.5 * coverage(q, words(text)) + bool(RELATED.search(text)) + 3 * (link == page.successor)
                score += 3 * (trusted(url) and names_case(text, case))  # a law library's summary, linking to the full ruling
                if wants_newest and (at := series(text)) and newer(page.title, text) and at.get("year", (0,))[0] <= int(last_day(query)[:4]):
                    score += 2 + max(v[0] for v in at.values()) / 10_000  # a later edition of the page we have
                if score >= (0.5 if search_url else 1.8):
                    out[link] = (score, Hit(link, text, rank=6))
        return [h for _, h in sorted(out.values(), key=lambda p: -p[0])[: 8 if search_url else 4]]

    # -------------------------------------------------------- ranking

    def _rank(self, hits, pages, query, role, role_words, days, most, theirs=None) -> list[dict]:
        q, whole = words(_core(query, _role(role)[1]) if role else undated(query)), words(undated(query))
        asof, until = as_of(query), last_day(query)
        since = age_days(until)
        cards = []
        for h in hits:
            page = pages.get(h.url)
            if page and page.status in (404, 410):
                continue
            title = (page.title if page else "") or h.title
            own = [s.content for s in page.slices if not s.ugc] if page else []
            body = "\n".join(own) if own else (page.text if page else "") or h.snippet
            if not h.sure and quotes_the_question(query, h.url, f"{h.snippet}\n{body}"):
                continue  # a list of test questions with their answers is not a source for any of them
            if page and _shared_name(h.url, title, body):
                continue
            cards.append({"hit": h, "page": page, "title": title, "body": body, "doc": words(title) * 3 + words(h.snippet) + words(body)[:6000],
                          "date": (page.date if page else None) or h.date or address_date(h.url)})
        if not cards:
            return []
        wants_newest = newest_year(query) or bool(days)
        good = [c for c in cards if c["page"] and coverage(q, c["doc"]) >= 0.6] if wants_newest else []
        rel, docs = bm25(q, [c["doc"] for c in cards]), [c["doc"] for c in cards]
        for_role = bm25(role_words, docs) if role_words else [0] * len(cards)
        for_role = [x * coverage(q, d) for x, d in zip(for_role, docs)]  # suiting the job only counts on pages about the question
        for_person, on_topic = [], roles.topic(query)
        if theirs:  # not a job with known needs, but somebody: which text talks about their world?
            for_person = roles.fit(theirs, [words(c["body"])[:6000] for c in cards], set(whole))
            for_person = [x * min(1, coverage(on_topic, d) * 1.25) ** 2 for x, d in zip(for_person, docs)]
        top, role_top = max(rel) or 1, max(for_role) or 1
        names = words(" ".join(_names(query)))
        case, need = CASE.search(query), job(role_words)
        makers = {i for i, c in enumerate(cards) if _owns(host(c["hit"].url), query) and not VISITORS.search(c["hit"].url) and not LISTICLE.search(c["title"])}
        copies = {i: j for i, j in _copies(cards, case, makers).items() if official_copy(cards[i]["hit"].url) or not trusted(cards[i]["hit"].url)}
        copies = {i: j for i, j in copies.items() if not cards[i]["hit"].sure}
        originals = any(c["hit"].sure for c in cards)
        found, life = next((h for h in hits if h.who), None), bool(BIRTH.search(query))
        who, thing = (found.who, words(found.title.split(" - ")[0])) if found else ("", [])
        own_sites = {_owner(h.url) for h in hits if h.title == OWN_SITE}
        order_found = {id(h): n for n, h in enumerate(sorted((h for h in hits if h.sure), key=lambda h: h.place))}
        dates = sorted(c["date"] for c in cards if c["date"])

        for i, c in enumerate(cards):
            h, page, text = c["hit"], c["page"], f"{c['title']}\n{c['body']}"
            name, why = host(h.url), []
            listicle = not h.sure and (bool(LISTICLE.search(c["title"])) or urlsplit(h.url).path.count("top-10") > 0)
            court = official_copy(h.url) and about_case(query, text) and not ABOUT_IT.search(f"{h.url} {c['title']}")
            owner = (_owns(name, query) and not (VISITORS.search(h.url) and not name.endswith(TEST_SITES)) or court or _owner(h.url) in own_sites) and not listicle
            paid = h.ad or not (h.sure or ENCYCLOPEDIA.search(name) or owner and not name.endswith(TEST_SITES)) and ((page is not None and page.ads >= 2) or bool(AFFILIATE.search(c["body"])))
            tested = not h.sure and not ENCYCLOPEDIA.search(name) and bool(FIRSTHAND.search(c["body"])) and len(re.findall(r"\d", c["body"])) >= 10 and not (paid and listicle)
            itself = bool(case) and page is not None and is_ruling(h.url, c["title"], page.text, case) and not another_decision(query, c["title"], c["date"])
            official = bool(OFFICIAL.search(name)) and not (case and (name.endswith(".edu") or ABOUT_IT.search(f"{h.url} {c['title']}"))) or owner  # a university's article on a case is not the case
            library = bool(case) and not official and trusted(h.url) and names_case(text[:1500], case)
            primary = not official and bool(PRIMARY.search(name.replace("-", " ")))  # where a rule itself is published, not talk about it

            general = not (role_words or case or h.sure)
            known = general and bool(ENCYCLOPEDIA.search(name))
            chatter = general and bool(CHATTER.search(name) or COPIES_WIKIPEDIA.search(name) or "/wikipedia_" in h.url)
            trust = 0.5 + 0.25 * official + 0.15 * (primary or library or known) - 0.2 * chatter + 0.2 * tested + 0.05 * bool(c["date"]) - 0.25 * listicle - 0.25 * paid - 0.15 * (i in copies)
            if page is None:
                trust -= 0.15
            shut = h.url in self.shut
            cov = coverage(q, c["doc"])
            about = coverage(names, words(f"{c['title']}\n{c['body'][:1500]}")) if names else 0
            if known and page and len(article := words(re.split(r" - | \| ", c["title"])[0])) > 1 and f" {' '.join(article)} " in f" {' '.join(whole)} ":
                about = 1  # the very name in the question is the article's name, whoever else the question also names
            score = 0.15 * coverage(q, words(c["title"])) + 0.3 * about + 0.25 * owner - 0.12 * (page is None) + 0.45 * rel[i] / top + 0.25 * cov + 0.35 * trust + 0.1 / (1 + h.rank / 3)
            if names:
                score += 0.15 * coverage(names, words(c["title"]))
            if names_case(c["title"], case):
                score += 0.3
                if trusted(h.url) and another_decision(query, c["title"], c["date"]):
                    score -= 0.6
                    why.append("a different decision in the same case")
                elif itself:
                    score += 0.7 + 0.35 * bool(re.search(r"static\.case\.law/us/", h.url))  # the ruling itself, not a page discussing it. Harvard's copy is clean text, the others are scans
                    if cited_report(query, h.url):
                        score += 0.3
                        why.append("the court's own printed report, at the volume and page cited")
            elif case and (titled := CASE.search(c["title"])):
                score -= 0.35
                why.append(f"about another case, {clip(titled[0], 60)}")
            if (JOBS.search(f"{h.url} {c['title']}") or len({m.lower() for m in JOB_TERMS.findall(c["body"][:8000])}) >= 3) and not re.search(r"\b(?:jobs?|hiring|vacanc|careers?|salar|recruit)", query, re.I):
                score -= 0.5
                why.append("a job advert")
            if role_words and owner:  # someone at work needs how it is now, which is in the manual, not in what was once announced
                score += 0.15 * bool(MANUAL.search(h.url)) - 0.2 * bool(ANNOUNCED.search(h.url)) - 0.6 * bool(PRINTED.search(h.url))  # nor in a printed copy of it
            if need and owner:  # the maker's own page on what this job is about
                on_it = its_page(need, h.url, c["title"], names)
                score += 1.1 * on_it - 0.4 * bool(BESIDE.search(h.url)) + 1.0 * (on_it > 0.4 and page is not None) * has_facts(need, page.text if page else "")
                score -= 0.3 * later_need(need, c["title"])  # of two pages as good as each other, the one on what is asked first, not the one a search happened to list first
            if role_words:
                # What the maker's own page has for a known job was just looked up in it. How often it uses the job's words says little more.
                score += (0.25 if need and need.facts and owner else 0.65) * for_role[i] / role_top * min(1, 0.5 + 0.6 * rel[i] / top)
            if for_person:
                score += 2 * for_person[i] / (max(for_person) or 1) - (1 - coverage(on_topic, c["doc"]))
            if known and page and (about == 1 or not names and cov >= 0.7):
                score += 0.3
            if who and not h.sure:  # a question about the person's life wants biographies, one about the thing wants pages about the thing
                on_person = names_person(who, c["title"])
                score += (0.8 if on_person else -0.8) if life else 0.4 * (coverage(thing, words(c["title"])) == 1) - 0.5 * on_person
            fit = answering_table(page, query)[0] if general and page and not who else 0
            if owner and not h.sure and (other := versions.of_another(query, h.url, c["title"])):
                fit, score = 0, score - 0.9
                why.append(f"about version {other}, not the one asked about")
            elif owner and (wanted := versions.asked(query)) and versions.edition(h.url) == wanted:
                score += 0.4
                why.append(f"the maker's own manual for version {wanted}")
            if general and owner and cov >= 0.5 and names and HOW_TO.search(query) and GUIDE.search(f"{c['title']} {name} {urlsplit(h.url).path}"):  # how to use it: the maker's own guide, not what somebody wrote about it once
                score += 0.45
            if fit >= FITS:  # it has the very rows and columns asked about
                score += 0.5 + 0.3 * min(fit - FITS, 3)
                why.append("has a table with the rows and columns asked about")
            score -= 0.35 * chatter + 0.3 * (originals and not official and not h.sure)
            score += (0.6 if WANTS_TEST.search(query) else 0.05) * tested - 0.25 * (listicle or paid)
            if owner and names and about < 0.8 and COMPARES.search(query):  # one maker's page, when two things are to be compared
                score -= 0.35

            if h.sure:  # looked up by name in the publisher's own index, so there is nothing to guess
                score, trust = score + 1.5 - 0.35 * order_found[id(h)], trust + 0.35
                why.append(h.sure)
            if names and about == 1 and page and not h.sure:
                why.append("is about the subject named, not just a mention")
            why.append(f"Covers {round(coverage(whole, c['doc']) * 100)}% of the query terms" if page else
                       "The page could not be read, so this is not checked" if shut else "Large document, still loading" if h.sure else "Not opened; judged on its search snippet")
            score *= 1 if h.sure and not shut else 0.4 if shut else 0.8 if page is None else 1  # only pages we read can earn full marks
            if role_words and for_role[i] > 0.5 * role_top:
                why.append(f"fits the role: {clip(role, 60)}")
            if official:
                why.append("official source")
            elif library:
                why.append("full ruling in an established law library" if page and len(page.text) > 5000 else "established law library")
            elif known:
                why.append("established encyclopedia")
            elif chatter:
                why.append("reposted or user-written answers, not a source to cite")
            elif primary:
                why.append("appears to publish the rule itself")
            if tested:
                why.append("reports first-hand testing")
            if i in copies:
                why.append(f"repeats text from {copies[i]}, so not an independent source")
            if listicle or paid:
                why.append("list or affiliate page")
            if page:
                codes = {w["code"] for w in page.warnings}
                if page.outdated:
                    score, trust = (score, trust) if h.sure else (score - 0.3, trust - 0.2)  # that very version was asked for
                    why.append("says it is no longer current")
                elif SHELVED.search(page.title) and not SHELVED.search(query) and not h.sure:
                    score -= 0.4
                    why.append("kept as an old copy, by its title")
                if page.locked:
                    score -= 0.15
                    why.append("needs a login")
                if "injection" in codes:
                    score, trust = score - 0.05, trust - 0.15
                    why.append("contained text aimed at AI agents, removed")
            age = age_days(c["date"])
            if days:
                if age is None:
                    score -= 0.12
                    why.append("undated")
                elif age > days:
                    score -= 0.5
                    why.append(f"older than the {days} days asked for")
            elif c["date"] and len(dates) > 1 and dates[0] != dates[-1]:
                score += 0.06 * dates.index(c["date"]) / (len(dates) - 1)
            if wants_newest and official:  # on what is current, the owner's word counts most
                score += 0.15
            if wants_newest and not h.sure:
                if age and (age := age - since) > 400:  # it was the latest once. If its own publisher has nothing newer here, it may still be.
                    passed = not official or any(c2["date"] and since <= age_days(c2["date"]) < age + since - 300 and _owner(c2["hit"].url) == _owner(h.url) for c2 in good)
                    score -= 0.1 if not passed else 0.3 if age < 800 else 0.6
                    why.insert(0, f"from {c['date'][:4]}" + (", so it may not be the latest" if passed else ", and nothing newer from this publisher was found"))
                later = [c2["title"] for c2 in good if c2 is not c and newer(c["title"], c2["title"]) and not (asof and ((c2["date"] or "") > until or series(c2["title"]).get("year", (0,))[0] > int(until[:4])))]
                if later and not looks_back(query):
                    score -= 0.35
                    why.insert(0, f"an older edition: there is {clip(later[0], 60)}")
            elif age and age > 1500 and not (h.sure or case or years_asked(query)) and any(c2["date"] and age_days(c2["date"]) < 700 for c2 in cards):
                score -= 0.08
            if general and i in copies:
                score -= 0.3
            c |= {"owner": owner, "itself": itself, "person": bool(who) and names_person(who, c["title"]), "fit": fit, "vouched": official or known, "copy": i in copies, "tested": tested, "spam": listicle or bool(paid), "score": score, "trust": min(0.98, max(0.05, trust)), "why": why}

        if not role_words and not case:  # "the most recent", or "the one before": which edition is each page about?
            for i, (more, note) in stages(query, [(c["hit"].url, c["title"], c["date"] or "", c["vouched"] and not c["spam"], coverage(q, c["doc"])) for c in cards]).items():
                if not cards[i]["hit"].sure:
                    cards[i]["score"] += more
                    cards[i]["why"].insert(0, note)
        if not role_words and not case:  # a question about a year or a namesake wants pages that say it, on the subject itself
            said = [c["page"] and states(c["page"], query, who) for c in cards]
            for c, x in zip(cards, said):
                if any(said) and not c["hit"].sure:
                    c["score"] += 0.45 if x else -0.45
                    c["score"] -= 0.4 * bool(_beside(c["title"], whole)[0] and ENCYCLOPEDIA.search(host(c["hit"].url)))  # "Suicides at the Golden Gate Bridge" is not its history
                    c["why"][:0] = ["states what is asked"] if x else []
        if not case:  # what applies now goes before what it replaced and what is still to come
            on_it = [c for c in cards if c["page"] and not c["hit"].sure and not ENCYCLOPEDIA.search(host(c["hit"].url)) and c["page"].status == 200 and not c["page"].locked]
            for i, (j, note) in timeline.replaced(query, [(c["hit"].url, c["title"], c["date"], c["body"]) for c in on_it]).items():
                on_it[j]["score"] = max(on_it[j]["score"], on_it[i]["score"] + 0.05)
                on_it[i]["score"] -= 0.3
                on_it[i]["why"].insert(0, note)
        first_at = {}
        for i in sorted(range(len(cards)), key=lambda i: cards[i]["score"]):
            first_at[host(cards[i]["hit"].url)] = i
        for i, original in copies.items():  # a copy never outranks the page it repeats
            if (j := first_at.get(original)) is not None and j != i and j not in copies:
                cards[i]["score"] = min(cards[i]["score"], cards[j]["score"] - 0.01)
        homes = Counter(_owner(_address(c)) for c in cards if c["owner"] and c["page"])
        for c in cards:  # one page on two of the maker's sites ("quack.com/pricing", "quack.eu/pricing"): the main site is the one that most of the others are on
            if c["owner"] and any(homes[_owner(_address(o))] > homes[_owner(_address(c))] and _path(o) == _path(c) != "" for o in cards if o["owner"] and o["page"]):
                c["score"] -= 0.4
        cards.sort(key=lambda c: -c["score"])
        at = [i for i, c in enumerate(cards) if c["hit"].sure and c["page"]]  # looked up in a set order: the release asked for, then its neighbour
        for i, c in zip(at, sorted((cards[i] for i in at), key=lambda c: order_found[id(c["hit"])])):
            cards[i] = c
        if need and cards and PRINTED.search(cards[0]["hit"].url):  # the manual as it is today, before a paper that was once printed from it
            live = next((i for i, c in enumerate(cards[1:4], 1) if c["owner"] and c["page"] and not PRINTED.search(c["hit"].url) and c["score"] > cards[0]["score"] - 0.8), 0)
            cards.insert(0, cards.pop(live))
        if need and need.facts and len(cards) > 2 and cards[0]["page"]:  # what the first page lacks for this job, the next ones should have
            has = lambda c: {k for k, f in enumerate(need.facts) if c["page"] and f.search(c["page"].text)}
            rest = [c for c in cards[1:12] if c["score"] > 0.35 * cards[0]["score"] and c["owner"] and c["page"]]
            covered, lead = has(cards[0]), [cards[0]]
            for _ in range(2):
                best = max((c for c in rest if c not in lead), key=lambda c: (sum(1 / (1 + k) for k in has(c) - covered), c["score"]), default=None)
                if best and has(best) - covered:
                    lead.append(best)
                    covered |= has(best)
            cards = lead + [c for c in cards if c not in lead]
        settled = [c for c in cards if _certain(c["hit"], c["page"], query)]
        if any(c["page"].filing for c in settled):  # one report on several pages: first the one where the lines asked for stand under that name
            settled.sort(key=lambda c: -holds_lines(c["page"], query))
        if len(settled) > 1:  # the publisher's own pages for exactly this. Anything else is one more thing to read and to doubt.
            cards = settled
        elif settled and settled[0]["page"].filing:  # an annual report can keep its statements in an exhibit: the page that has the lines comes first
            cards = settled + [c for c in cards if c is not settled[0]]
        if case and any(trusted(c["hit"].url) and c["page"] and names_case(c["title"], case) for c in cards):
            cards = [c for c in cards if not c["copy"]]  # one ruling, many reposts: keep the ones people can cite
        if sum(c["itself"] for c in cards) > 1:  # copies of the decision to check one against the other: talk about it adds nothing
            cards, most = [c for c in cards if c["itself"]], 3
        if life and (year := next((born(c["page"]) for c in cards if c["hit"].who and c["page"]), 0)):  # the others are about the thing, or about somebody else
            cards = [c for c in cards if c["hit"].who or c["page"] and str(year) in c["page"].text and names_person(who, c["page"].text[:60_000])]
        if WANTS_TEST.search(query) and any(c["tested"] for c in cards[:1]):
            # Someone really tested this, which is what was asked for. Paid lists and copies of them don't meet the request.
            cards = [c for c in cards if c["tested"] or not c["spam"]]
            cards = [c for c in cards if c["tested"] or coverage(q, c["doc"]) >= 0.35]
        if not role_words and not case and len(cards) > 3 and not cards[2]["hit"].sure and len({_owner(c["hit"].url) for c in cards[:3]}) == 1 and not host(cards[0]["hit"].url).endswith(TEST_SITES):
            # Three pages of one publisher are one source. If another publisher answers nearly as well, show it too.
            other = next((c for c in cards[3:8] if c["page"] and not c["spam"] and _owner(c["hit"].url) != _owner(cards[0]["hit"].url) and c["score"] > cards[2]["score"] - 0.6), None)
            if other:
                cards.remove(other)
                cards.insert(2, other)
        seen, kept = set(), []
        for c in cards:  # one page in five languages, or under two addresses, is one page
            parts = urlsplit(c["hit"].url)
            same = {(_owner(_address(c)), re.sub(r"/[a-z]{2}(?:-[a-zA-Z]{2})?(?=/|$)", "", parts.path).rstrip("/"), "" if len(c["body"]) > 300 and c["page"] else parts.query, c["body"][:1500])}
            same |= {(_owner(c["hit"].url), re.sub(r"/[a-z]{2}(?:-[a-zA-Z]{2})?(?=/)", "", parts.path).rstrip("/"), parts.query)}
            same |= {(_owner(c["hit"].url), c["title"], c["body"][:1500])} if len(c["body"]) > 1500 else set()
            same |= {urldefrag(c["hit"].url)[0]} if len(c["body"]) > 1500 else set()
            same |= {_address(c).rstrip("/")}
            if (any_day := re.sub(r"(?<=/)\d{4}-\d\d-\d\d(?=/)", "#", parts.path)) != parts.path:  # the state of one law on two days
                same |= {(_owner(c["hit"].url), any_day, same_series(c["title"]))}
            same |= {urldefrag(c["page"].canonical)[0]} if c["page"] and c["page"].canonical else set()  # "2004 Athens Olympics" leads to the article "2004 Summer Olympics"
            if not same & seen:
                kept.append(c)
            seen |= same
        cards = kept
        cards = cards[:5] + [c for c in cards[5:] if coverage(q, c["doc"]) >= 0.35]  # padding costs the agent tokens
        if days and any(c["date"] and age_days(c["date"]) <= days for c in cards):
            cards = [c for c in cards if not c["date"] or age_days(c["date"]) <= days]
        if cards and cards[0]["fit"] >= FITS:  # the rows asked about are found, so only pages that have them too add anything
            exact = [c for c in cards if c["fit"] >= FITS]
            closest = max((c["fit"] for c in exact if not c["copy"]), default=0)  # a copy of the page is no reason to doubt the page
            named = sorted((c for c in exact if c["vouched"] and c["fit"] > closest - 1.5), key=lambda c: (*_beside(c["title"], whole), -c["fit"]))
            if named:  # a page people can cite has the row. What an agent reads should be a small part of the page, not several times the row.
                cards, most = named[:1] + [c for c in exact if c is not named[0]], 1 if len(named[0]["page"].text) < 36_000 else 2
            else:
                cards, most = exact + [c for c in cards if c["fit"] < FITS], 3
        elif most == MOST and not role_words and not case and cards and cards[0]["hit"].sure and cards[0]["page"]:
            most = 2  # looked up by name at its source, so one more page to check it against is enough
        if cards and not role_words and not case and not WANTS_TEST.search(query) and not cards[0]["hit"].sure and not host(cards[0]["hit"].url).endswith(TEST_SITES):
            cards = _established_first(cards, q, most)
        out = []
        for c in cards[:most]:
            title = scrub(c["title"])[0]
            out.append({"url": _address(c), "title": clip("Untitled" if not title or is_attack(title) else title, 100), "date": c["date"],
                        "trust": round(c["trust"], 2), "why": _brief(c["why"]), "exact": c["fit"] >= FITS, "source": bool(c["page"] and (c["hit"].sure or c["itself"]))})
        return out


SHELVED = re.compile(r"^\W*(?:archived?|obsolete|superseded|retired|withdrawn|historical)\b|[\[(](?:archived?|obsolete|superseded|retired|withdrawn)[\])]", re.I)  # "[Archived] Pond Rules 2.2"


def _established_first(cards: list[dict], q: list[str], most: int) -> list[dict]:
    """Where a page that people can cite covers the question too, it comes before sites nobody knows, however neatly those repeat it. And one of them checks the other."""
    good = [c for c in cards[:12] if c["vouched"] and c["page"] and not c["spam"] and not c["copy"] and coverage(q, c["doc"]) >= 0.8 and c["score"] >= 0.6 * cards[0]["score"]]
    called = lambda c: max(coverage(name, q) if (name := words(x)) else 0 for x in (re.split(r" [-|–—] ", c["title"])[0], re.sub(r"\.\w+$|[-_%]", " ", _path(c).split("/")[-1])))
    good.sort(key=lambda c: -c["score"] - 0.5 * called(c))  # "Mars Fact Sheet" rather than "Carbonate on Mars", and ".../contrast-minimum" rather than ".../report-184"
    if good and not cards[0]["vouched"]:
        cards = good[:1] + [c for c in cards if c is not good[0]]
    others = [c for c in good if c is not cards[0]]
    if most > 2 and others and not any(c["vouched"] for c in cards[1:most]):
        cards = [cards[0], others[0], *(c for c in cards[1:] if c is not others[0])]
    return cards


def _path(card) -> str:
    return urlsplit(_address(card)).path.strip("/").lower()


def _address(card) -> str:
    """Where the page is, which is what to cite. "aws.com/lambda/pricing" only forwards to it, and so does the address without its last "/"."""
    page, url = card["page"], urldefrag(card["hit"].url)[0]
    if page and page.canonical:
        return urldefrag(page.canonical)[0]
    at = urldefrag(page.url)[0] if page and page.status == 200 and not page.locked else ""
    return at if at.startswith("http") and not GATE.search(at) else url


def _names_its_site(link: str, text: str) -> bool:
    """How an encyclopedia links to the subject's own site: "Official website", or just its address, "www.goldengate.org"."""
    text, name = text.strip().lower(), host(link).removeprefix("www.")
    return bool(re.fullmatch(r"official (?:web)?site", text)) or bool(name) and re.sub(r"^(?:https?://)?(?:www\.)?", "", text).split("/")[0] == name


def _beside(title: str, asked) -> tuple[int, int]:
    """How far a title is from the question: "Athletics at the 2000 Summer Olympics" is about less than "2000 Summer Olympics medal table"."""
    own, asked = set(words(re.split(r" - | \| ", title)[0])), set(asked)
    return len(own - asked), -len(own & asked)


def _brief(why: list[str]) -> str:
    """The reasons that matter: anything to be careful about, then what makes it a good source. How many words match only if there is nothing better to say."""
    said = [w for w in why if not w.startswith("Covers")] or why
    said.sort(key=lambda w: not CAREFUL.search(w))
    keep = said[:1]
    for w in said[1:]:
        if CAREFUL.search(w) or len("; ".join([*keep, w])) <= 100:
            keep.append(w)
    return clip("; ".join(keep) + ".", 300)


def quotes_the_question(query: str, url: str, text: str) -> bool:
    if QUIZ.search(url):
        return True
    said = re.sub(r"\W+", " ", query.lower()).strip()
    return len(said.split()) >= 12 and said[:90] in re.sub(r"\W+", " ", text.lower()) and len(re.findall(r"\b(?:answer|question|prompt|dataset)s?\b", text, re.I)) >= 3


def about_case(query: str, text: str) -> bool:
    """The judgment itself: both parties are named at the top, not in a footnote."""
    case = CASE.search(query)
    return bool(case) and all(n.lower() in text[:1500].lower() for n in case.groups())


def _picks(text: str) -> list[str]:
    """The names in a ranked list, in order."""
    return [m[1].strip().lower() for m in re.finditer(r"^[-\s]*#?\d{1,2}[.):]\s*([^\n|:]{2,40})", text, re.M)]


def _role(role) -> tuple[list[str], str]:
    if not role:
        return [], ""
    hint = next((h for pattern, h in ROLES if re.search(pattern, role, re.I)), "")
    own = [w for w in words(role) if w not in VAGUE]
    return own * 2 + words(hint), hint


def _core(query: str, hint: str) -> str:
    """The subject alone. An engineer or a security officer asking about "the paid plan" does not need its price."""
    core = squash(PLAN.sub(" ", query))
    return core if hint and not re.search(r"\bpric", hint) and words(core) else query


def _tidy(hits: list[Hit], query: str) -> list[Hit]:
    """The same pages under their plain addresses: "https://anything@site.org/" is just site.org."""
    for h in hits:
        h.url = contents.in_english(readable(TRACKING.sub(r"\1", re.sub(r"^(https?://)[^/@?#]*@", r"\1", h.url)).rstrip("?&")), query)
    return hits


def _dedupe(hits: list[Hit]) -> list[Hit]:
    best: dict[str, Hit] = {}
    for h in hits:
        if SEARCH_PAGE.search(h.url) and not OFFICIAL.search(host(h.url)) or re.match(r"search results?\b", h.title, re.I):
            continue  # some site's own list of search results, not a page about anything
        if BACKSTAGE.search(h.url):
            continue
        key = re.sub(r"^https?://(?:www\.)?|[?&]utm_[^&]*|/(?:index\.(?:md|html?))?$|(?<=\w)\.(?:md|html?)$", "", h.url.split("#")[0])
        key = re.sub(r"(?<=[^/])/(?:id|da|de|es|fr|nl|it|pt|pl|sv|fi|no|tr|ru|ja|ko|zh|ar|vi|cs|hu|ro|uk|hi)(?:-[a-z]{2})?(?=/)", "", key, flags=re.I) if f"{key.split('/')[0]}/en" not in key else key
        if key not in best:
            best[key] = h
        else:
            if h.sure and not best[key].sure:
                best[key] = best.pop(key)  # looked-up pages keep the order they were looked up in
                best[key].place = h.place
            if best[key].url.endswith(".md"):
                best[key].url = h.url
            best[key].rank = min(best[key].rank, h.rank)
            best[key].snippet = best[key].snippet or h.snippet
            best[key].date = best[key].date or h.date
            best[key].sure = best[key].sure or h.sure
    return list(best.values())


def _prerank(hits, query, role_words) -> list[Hit]:
    docs = [words(f"{h.title} {h.title} {h.snippet} {urlsplit(h.url).path}") for h in hits]
    a, b = bm25(words(query), docs), bm25(role_words, docs) if role_words else [0] * len(hits)
    ta, tb = max(a) or 1, max(b) or 1
    names = words(" ".join(_names(query)))
    named = {id(h): coverage(names, words(f"{h.title} {h.snippet[:300]} {h.url}")) for h in hits}
    if found := next((h for h in hits if h.who), None):  # the question describes someone, and now we know who
        life, thing = BIRTH.search(query), words(found.title.split(" - ")[0])
        for h in hits:
            named[id(h)] += 1.5 * names_person(found.who, h.title) if life else 0.8 * (coverage(thing, words(h.title)) == 1) + 0.5 * names_person(found.who, h.snippet)
    case = bool(CASE.search(query))
    for h in sorted((h for h in hits if _owns(host(h.url), query) and not VISITORS.search(h.url)), key=lambda h: h.rank)[:5]:
        named[id(h)] += 1.2  # what the owner of the subject says about it is always worth reading
    if need := job(role_words):
        for h in hits:
            named[id(h)] += 2 * its_page(need, h.url, h.title, names) * _owns(host(h.url), query)
    for h in hits:
        if ENCYCLOPEDIA.search(host(h.url)) and (title := words(re.split(r" - | \| ", h.title)[0])) and coverage(title, words(query)) == 1:
            named[id(h)] += 1.2
    score = {id(h): 9 * bool(h.sure) + 1.5 * (case and worth_reading_first(h.url)) * named[id(h)] + x / ta + 0.7 * y / tb + 0.9 / (1 + h.rank / 3) + 0.8 * named[id(h)] - 0.4 * h.ad for h, x, y in zip(hits, a, b)}
    return sorted(hits, key=lambda h: -score[id(h)])


def _manuals(hits: list[Hit], names: list[str]) -> list[str]:
    """One page each of up to three manuals, the best first. A manual that knows only half of the name is about something else."""
    about = {id(h): coverage(names, words(f"{h.title} {h.url}")) if names else 1.0 for h in hits}
    best: dict[str, str] = {}
    its_own = lambda h: any((part := set(words(x))) and part <= set(names) for x in urlsplit(h.url).path.split("/")[1:-1])  # /workers/ for "Cloudflare Workers", not /kv/ on the same site
    for h in sorted(hits, key=lambda h: (not its_own(h), h.rank)):
        if about[id(h)] == max(about.values()):
            best.setdefault(contents.folders(h.url)[0], h.url)
    return list(best.values())[:3]


def _names(query: str) -> list[str]:
    """Proper names in the question: capitalised words that are not just the start of a sentence."""
    if case := CASE.search(query):
        return [case[1], case[2]]
    out = []
    for m in re.finditer(r"[A-Z][\w'-]*", query):
        before = query[: m.start()].rstrip()
        first = not before or (before[-1] in ".?!" and not re.search(r"\b(?:vs?|Dr|Mr|Mrs|Ms|St|No)\.$", before))
        alone = m.group() == query.strip() or bool(re.search(r"[a-z][A-Z]", m.group()))  # "Quackle", "QuackCloud pricing"
        if words(m.group()) and len(m.group()) > 1 and (not first or alone or re.match(r"[^.?!]*?\s+(?:v\.?\s+)?[A-Z]", query[m.end():])):
            out.append(m.group())
    return out


# Products whose maker's address does not carry their name.
MAKERS = {name: sites.split() for names, sites in {
    "aws ec2 s3 dynamodb cloudfront sagemaker redshift": "aws.amazon.com", "azure windows excel sharepoint onedrive powershell": "microsoft.com",
    "gcp bigquery": "cloud.google.com", "firebase chromium": "google.com", "gemini": "google.com google.dev", "android": "android.com", "copilot": "microsoft.com github.com",
    "iphone ipad ios macos ipados watchos xcode": "apple.com", "chatgpt gpt": "openai.com", "claude": "claude.com anthropic.com", "jira confluence trello": "atlassian.com",
    "photoshop acrobat firefly": "adobe.com", "java": "oracle.com openjdk.org dev.java", "jdk": "oracle.com openjdk.org", "npm": "npmjs.com", "cuda": "nvidia.com",
    "whatsapp instagram": "meta.com facebook.com", "k8s": "kubernetes.io", "r2": "cloudflare.com", "firefox": "mozilla.org",
}.items() for name in names.split()}

# Who publishes a standard or a law, whatever others write about it. Their own words settle a question about it.
KEEPERS = [(re.compile(rf"\b(?:{names})\b"), site) for names, site in (
    ("W3C|WCAG|ARIA|SVG|XPath|XSLT|XQuery|RDF|SPARQL|SHACL|WebAuthn|WebRTC|CSS", "w3.org"),
    ("ECMAScript|JavaScript|HTML5?|DOM|WebAssembly", "developer.mozilla.org"),
    ("NIST|FIPS", "nist.gov"), ("Unicode|UTF-(?:8|16|32)", "unicode.org"), ("GDPR|(?:Digital (?:Services|Markets)|EU AI) Act", "europa.eu"),
    (r"U\.?S\.? Constitution|(?:First|Second|Third|(?:[A-Z]\w+-)?(?:first|second|third|fifth|ninth)|[A-Z]\w+(?:-\w+)?th) Amendment|\d+(?:st|nd|rd|th) Amendment", "constitution.congress.gov archives.gov"),  # the first of them often refuses to answer
    (r"(?:Linux|POSIX)\b.*\b(?:system calls?|syscalls?|man(?:ual)? pages?)|O_[A-Z]{4,}|(?:open|fork|clone|mmap|epoll_\w+|ioctl|socket)\([23]\)", "man7.org"),
    (r"Universal Declaration of Human Rights|(?:UN|United Nations) Charter|Charter of the United Nations", "un.org"), ("Paris Agreement|Kyoto Protocol|UNFCCC", "unfccc.int"),
    (r"\d+ (?:CFR|C\.F\.R)|Code of Federal Regulations", "ecfr.gov law.cornell.edu"), (r"\d+ (?:USC|U\.S\.C)|United States Code", "law.cornell.edu uscode.house.gov"),
    (r"(?:UK|United Kingdom|British)\b.*\bAct (?:1[89]|20)\d\d|Act (?:1[89]|20)\d\d\b.*\b(?:UK|United Kingdom)", "legislation.gov.uk"))]


# Who brings out the figures, reports and prizes that people ask the newest of. What others wrote about them is soon out of date.
PUBLISHERS = [(re.compile(rf"\b(?:{names})\b"), site) for names, site in (
    (r"FOMC|Federal Reserve|[Ff]ederal funds", "federalreserve.gov"), ("ECB|European Central Bank", "ecb.europa.eu"), ("Bank of England|Bank Rate", "bankofengland.co.uk"),
    ("RBI|Reserve Bank of India", "rbi.org.in"), ("BLS|Employment Situation|Consumer Price Index Summary", "bls.gov"), (r"IRS|401\(k\)", "irs.gov"), ("SSA|Social Security", "ssa.gov"),
    ("FBI|IC3|Internet Crime Report", "ic3.gov fbi.gov"), ("World Happiness Report", "worldhappiness.report"), ("IPCC", "ipcc.ch"), ("WHO|World Health Organization", "who.int"),
    ("UNHCR", "unhcr.org"), ("UNESCO", "unesco.org"), ("UNICEF", "unicef.org"), ("IMF|World Economic Outlook", "imf.org"), ("World Bank", "worldbank.org"), ("WTO", "wto.org"), ("OECD", "oecd.org"),
    ("FAO|State of Food Security", "fao.org"), ("IEA|World Energy Outlook", "iea.org"), ("SIPRI", "sipri.org"), ("Freedom House|Freedom in the World", "freedomhouse.org"),
    ("Transparency International|Corruption Perceptions Index", "transparency.org"), ("UNDP|Human Development (?:Report|Index)", "undp.org"), ("WMO|State of the Global Climate", "wmo.int"),
    ("Global Carbon (?:Budget|Project)", "globalcarbonbudget.org"), ("CDC", "cdc.gov"), ("FDA", "fda.gov"), ("CBO", "cbo.gov"), ("EIA", "eia.gov"), ("ONS|Office for National Statistics", "ons.gov.uk"),
    ("Eurostat", "ec.europa.eu"), ("ACM|Turing Award", "acm.org"), ("Abel Prize", "abelprize.no"), ("Pulitzer", "pulitzer.org"), ("Booker Prize", "thebookerprizes.com"), ("Fields Medal", "mathunion.org"),
    ("Nobel", "nobelprize.org"), ("NeurIPS|NIPS", "neurips.cc"), ("ICML", "icml.cc"), ("ICLR", "iclr.cc"), ("CVPR|ICCV", "thecvf.com"), ("AAAI", "aaai.org"), ("KDD", "kdd.org"),
    ("Stack Overflow Developer Survey", "survey.stackoverflow.co"), ("OWASP", "owasp.org"), ("CWE", "cwe.mitre.org"), ("CISA", "cisa.gov"), ("TOP500", "top500.org"), ("TIOBE", "tiobe.com"),
    ("DORA|State of DevOps", "dora.dev"), ("Octoverse", "github.blog"), ("IUCN|Red List", "iucnredlist.org"),
    # standards
    ("CVSS|EPSS|Common Vulnerability Scoring System", "first.org"), ("PCI DSS|PCI Data Security Standard", "pcisecuritystandards.org"), ("ECMAScript|ECMA-262", "ecma-international.org tc39.es"),
    (r"C\+\+ [Ss]tandard|ISO/IEC 14882", "isocpp.org iso.org"), (r"ISO(?:/IEC|/IEEE)*(?:/IEEE)? ?\d+", "iso.org"), ("OpenAPI", "openapis.org"), ("GraphQL", "graphql.org"), ("JSON Schema", "json-schema.org"),
    ("Bluetooth", "bluetooth.com"), (r"USB(?:4| ?\d\.\d| Type-C)?(?= .*(?:[Ss]pec|[Vv]ersion|[Ss]tandard))", "usb.org"), (r"Wi-Fi \d|WPA\d", "wi-fi.org"), ("PCI Express|PCIe", "pcisig.com"), ("HDMI", "hdmi.org"), ("DisplayPort", "vesa.org"),
    ("OpenGL|Vulkan|OpenCL|glTF|OpenXR|SYCL", "khronos.org"), ("OpenMP", "openmp.org"), ("MPI(?= .*[Ss]tandard)|Message Passing Interface", "mpi-forum.org"), ("UEFI|ACPI", "uefi.org"), ("RISC-V", "riscv.org"), ("MQTT|SAML|STIX|OpenDocument", "oasis-open.org"),
    ("OpenTelemetry", "opentelemetry.io"), ("SOC 2|AICPA", "aicpa-cima.com"), ("CIS Controls|CIS Benchmarks?", "cisecurity.org"), ("COBIT", "isaca.org"), ("MITRE ATT&CK", "attack.mitre.org"), ("Basel (?:III|IV)|BIS", "bis.org"),
    # manuals and guidelines
    (r"DSM(?:-\S+)?|Diagnostic and Statistical Manual", "psychiatry.org"), (r"ICD-1\d|International Classification of Diseases", "who.int"), ("APA [Ss]tyle|Publication Manual of the American Psychological Association", "apa.org"),
    ("MLA", "mla.org"), ("Chicago Manual of Style", "chicagomanualofstyle.org uchicago.edu"), ("Dietary Guidelines for Americans", "dietaryguidelines.gov"), ("Incoterms", "iccwbo.org"), ("PMBOK", "pmi.org"), ("Scrum Guide", "scrumguides.org"),
    ("GOLD [Rr]eport", "goldcopd.org"), ("GINA", "ginasthma.org"), ("KDIGO", "kdigo.org"), ("NCCN", "nccn.org"), ("Declaration of Helsinki|World Medical Association", "wma.net"), ("Beers Criteria", "americangeriatrics.org"),
    ("FIFA", "fifa.com"), ("Laws of the Game", "theifab.com"), ("FIDE", "fide.com"), ("NFPA|National Electrical Code|NEC", "nfpa.org"), ("International Building Code|IBC", "iccsafe.org"), ("ASHRAE", "ashrae.org"),
    # reports and statistics
    ("BEA|Bureau of Economic Analysis|(?:GDP|gross domestic product)\\b.*\\b(?:estimate|quarter)", "bea.gov"), ("Consumer Price Index|Producer Price Index|Bureau of Labor Statistics|unemployment rate", "bls.gov"), ("Census Bureau|American Community Survey", "census.gov"),
    ("World Population Prospects|World Urbanization Prospects", "population.un.org un.org"), ("Sustainable Development Goals Report|SDG Report", "un.org"), ("World Drug Report|UNODC", "unodc.org"), ("UNEP|Emissions Gap Report", "unep.org"),
    ("World Economic Forum|Global Risks Report|Global Gender Gap|Future of Jobs", "weforum.org"), ("Press Freedom Index|Reporters Without Borders", "rsf.org"), ("Global Innovation Index|WIPO", "wipo.int"), ("Global Peace Index", "visionofhumanity.org"),
    ("Global Hunger Index", "globalhungerindex.org"), ("Living Planet", "worldwildlife.org panda.org"), ("PISA", "oecd.org"), ("TIMSS|PIRLS", "iea.nl"), ("NOAA|State of the Climate", "noaa.gov"), ("NAEP|NCES", "ed.gov"),
    ("Academic Ranking of World Universities|Shanghai Ranking", "shanghairanking.com"), ("QS World University Rankings?", "topuniversities.com"), ("Verizon|DBIR|Data Breach Investigations Report", "verizon.com"), ("AI Index", "hai.stanford.edu"),
    ("State of JS|State of JavaScript", "stateofjs.com"), ("Academy Awards?|Oscars?", "oscars.org"), ("Grammys?", "grammy.com"), ("MLPerf|MLCommons", "mlcommons.org"), ("Berkshire Hathaway", "berkshirehathaway.com"))]
IN_A_SERIES = re.compile(r"\b(?:editions?|versions?|revisions?|reports?|releases?|estimates?|statements?|index|survey|outlook|prospects|guidelines?|handbook|manual|specifications?|20\d\d)\b", re.I)


def _shared_name(url: str, title: str, body: str) -> bool:
    """Only a list of things that share a name."""
    return "wikipedia.org/" in url and ("(disambiguation)" in title or bool(re.search(r"\bmay (?:also )?refer to\b[^.\n]{0,30}:", body[:500])))


def _certain(h: Hit, page, query: str) -> bool:
    """Read, and looked up by name in the publisher's own index. Two of these are the answer: everything else is one more thing to read and to doubt."""
    return bool(h.sure and page and not h.who and page.status not in (404, 410) and not _shared_name(h.url, page.title, page.text) and (not page.filing or item_rows(page, query)))


def _kept_by(query: str) -> list[str]:
    tables = [PUBLISHERS, KEEPERS] if newest_year(query) or looks_back(query) or IN_A_SERIES.search(query) else [KEEPERS]
    return next((sites.split() for table in tables for names, sites in table if names.search(query)), [])


async def founding(query: str) -> list[Hit]:
    """The National Archives' own transcript of the US Constitution, or of the amendment that is asked about."""
    if "archives.gov" not in _kept_by(query):
        return []
    nth = amendment(query)
    page, title = ("constitution-transcript", "The Constitution of the United States: A Transcription") if not nth else \
        ("bill-of-rights-transcript", "The Bill of Rights: A Transcription") if nth <= 10 else ("amendments-11-27", "The Constitution: Amendments 11-27")
    return [Hit(f"https://www.archives.gov/founding-docs/{page}", title, "", None, 0, sure="The National Archives' own transcript")]


OF_ANY_SITE = set("docs doc documentation help support blog status app web site online developers developer dev learn shop store official forum community news inc hq team".split())
COMPARES = re.compile(r"\b(?:vs\.?|versus|or|compared? (?:to|with)|than|between|differences?)\b", re.I)


def _owns(name: str, query: str) -> bool:
    """The site carries the very name being asked about: cloudflare.com for Cloudflare, not mobilekitchens.com for a mobile kitchen."""
    if any(name == site or name.endswith(f".{site}") for site in _kept_by(query)):
        return True
    if any(name == site or name.endswith(f".{site}") for w in re.findall(r"[a-z0-9]+", query.lower()) for site in MAKERS.get(w, ())):
        return True
    if not name.endswith(TEST_SITES) and any(name == d or name.endswith(f".{d}") for d in re.findall(r"\b[a-z0-9-]+\.(?:com|org|net|io|dev|ai|app|co|sh)\b", query.lower())):
        return True  # "Fly.io pricing": the address itself is the name
    labels = name.removesuffix(TEST_SITES).split(".")
    if len(labels) > 1 and len(labels[-2]) == 3 and not name.endswith(TEST_SITES) and re.search(rf"\b{re.escape(labels[-2].upper())}\b", query):
        return True  # IBM, SAP, UPS: short names count when written as names
    parts = labels[-1].split("-") if name.endswith(TEST_SITES) else labels[-2:-1]
    named = {w.lower() for w in _names(query)}
    first = re.match(r"\W*(\w+)", query)
    if name.endswith(TEST_SITES):  # "mail-reviewer" is not the maker of Juniper Mail
        parts = [p for p in parts if not re.fullmatch(r"p?(?=[a-f]*\d)[0-9a-f]{6,}", p) and p not in OF_ANY_SITE]
        if not set(parts) <= set(re.findall(r"[a-z0-9]+", query.lower())):
            return False
    if any(len(p) > 3 and (p in named or (first and p == first[1].lower())) for p in parts):
        return True
    # Names of several words, or with a dot in them: stackoverflow.com, nodejs.org, worldhappiness.report
    run, runs = [], [[]]
    for w in re.findall(r"[^\s,;:()\"“”?!]+", query):
        run = runs[-1]
        if w[:1].isupper():
            run.append(re.sub(r"[^a-z0-9]", "", w.lower()))
        elif run:
            runs.append([])
    joined = {"".join(r[i:j]) for r in runs for i in range(len(r)) for j in range(i + 1, len(r) + 1) if j - i > 1 or len(r[i]) > 5}
    return not name.endswith(TEST_SITES) and len(labels) > 1 and bool({labels[-2], labels[-2] + labels[-1]} & {x for x in joined if len(x) > 5})


def _owner(url: str) -> str:
    name = host(url)
    return name if name.endswith(TEST_SITES) else ".".join(name.split(".")[-2:])


def _copies(cards, case=None, makers=()) -> dict[int, str]:
    """Pages that share long runs of text. The earliest, or else the first found, counts as the original, but what the maker of a thing says about it was never copied from others."""
    grams = []
    for c in cards:
        w = re.findall(r"\w+", c["body"].lower())[:4000]
        grams.append({tuple(w[i:i + 6]) for i in range(len(w) - 5)})
    # A court's own copy of the case asked about is the original, whatever date a copy shows.
    # Otherwise the earliest is, and on the same day whoever publishes officially.
    own = [official_copy(c["hit"].url) and names_case(c["title"], case) for c in cards]
    wiki = [bool(ENCYCLOPEDIA.search(host(c["hit"].url))) for c in cards]  # always freshly edited, and what others copy from
    order = sorted(range(len(cards)), key=lambda i: (not own[i], i not in makers, not wiki[i], own[i] and not archived(cards[i]["hit"].url), cards[i]["date"] or "9999", not OFFICIAL.search(host(cards[i]["hit"].url)), i))
    picks = [_picks(c["body"]) for c in cards]
    lists = {i for i, c in enumerate(cards) if LISTICLE.search(c["title"])}
    out = {}
    for pos, i in enumerate(order):
        for j in order[:pos]:
            small = min(len(grams[i]), len(grams[j]))
            twice = own[i] and own[j]  # one ruling filed under two case numbers
            if (_owner(cards[i]["hit"].url) == _owner(cards[j]["hit"].url) or i in makers and j in makers) and i not in lists and not twice:
                continue  # one publisher repeating itself is not a fake second opinion
            alike = 0.8 if twice else 0.12 if i in lists and j in lists else 0.3  # the same picks in the same order is copying, even if reworded
            same_list = min(len(picks[i]), len(picks[j])) >= 4 and picks[i][:4] == picks[j][:4]
            if j not in out and (same_list or small >= 20 and len(grams[i] & grams[j]) / small > alike) and cards[i]["hit"].url != cards[j]["hit"].url:
                out[i] = host(cards[j]["hit"].url)
                break
    return out
