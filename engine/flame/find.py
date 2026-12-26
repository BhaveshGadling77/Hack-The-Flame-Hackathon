"""find: collect candidates, read the best ones, and rank them on what the pages really say."""
import asyncio
import re
import time
from urllib.parse import urlsplit

from .cases import CASE, archived, by_citation, names_case, official_copy, readable, trusted, worth_reading_first
from .engine import Engine
from .fetch import TEST_SITES, Blocked, host, netloc
from .guard import is_attack, scrub
from .page import RELATED, Page
from .text import age_days, bm25, clip, coverage, words
from .web import Hit, WebSearch, fill_search_url, read_results

# What each kind of job usually needs from a page. The role's own words are always used too.
ROLES = [
    (r"financ|account|procure|purchas|budget|buyer|cfo", "pricing cost price billing fee charge monthly minimum additional included overage invoice"),
    (r"sales|commercial", "pricing price per seat plan quote discount"),
    (r"engineer|develop|program|devops|architect|sre|technical", "limits documentation api reference configuration memory cpu runtime timeout"),
    (r"secur|ciso|infosec|risk", "security isolation isolate tenant vulnerability bug patch fix sandbox encryption compliance threat"),
    (r"legal|lawyer|counsel|complian|privacy", "terms policy regulation law compliance liability agreement"),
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
WANTS_TEST = re.compile(r"\b(?:real|actual|hands-on|independent|first-?hand)\b.{0,20}\b(?:tests?|data|results?|experience|numbers?)\b|\b(?:tested|measured|benchmark\w*|in practice)\b", re.I)
LISTICLE = re.compile(r"\b(?:top|best)\s+\d+\b|\b\d+\s+(?:best|top)\b|\bultimate (?:guide|list)\b|\bbest\b.{0,40}\b(?:20\d\d|ranked|reviewed)\b", re.I)
AFFILIATE = re.compile(r"affiliate|earn(?:s)? (?:a |us )?(?:small )?commission|sponsored (?:post|content|by)|paid partnership|we may (?:earn|receive|be compensated)", re.I)
FIRSTHAND = re.compile(
    r"\b(?:we|i)(?:'ve| have)? (?:ran|run|measured|tested|benchmarked|timed|compared|recorded|deployed|used)\b|\b(?:our|my) (?:tests?|benchmarks?|measurements?|results?|setup|methodology)\b|\braw (?:data|results)\b|\btest (?:setup|rig)\b", re.I)
OFFICIAL = re.compile(r"\.(?:gov|mil|edu|int)(?:\.[a-z]{2})?$|\.(?:gov|ac|gouv|gob)\.[a-z]{2}$")


class Finder:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.web = WebSearch(engine.fetcher)
        self.shut: set[str] = set()  # addresses that refused us

    async def find(self, query: str, role=None, freshness=None, source=None, account=None) -> dict:
        start = time.monotonic()
        days = (freshness or {}).get("max_age_days")
        role_words, role_hint = _role(role)
        search_url = (source or {}).get("search_url")
        if search_url:
            hits = await self._site(search_url, query, role, account)
        else:
            hits = await self._web(query, role, role_hint, days)
        for u in reversed(re.findall(r"https?://[^\s\"'<>)\]]+", query)):  # an address in the question is a candidate
            hits.insert(0, Hit(u.rstrip(".,;")))
        hits = _dedupe(hits)
        if not hits:
            if not search_url and self.web.last_error:  # an outage must not look like "nothing exists"
                return {"error": {"code": "internal", "message": f"Web search is unavailable, so nothing was searched. {clip(self.web.last_error, 160)}"}}
            return {"results": []}

        order = _prerank(hits, query, role_words)
        pages = await self._read(order[:24 if search_url else 16], account, max(start + 9.5, time.monotonic() + 5), CASE.search(query))
        extra = self._follow(pages, hits, query, search_url)
        if extra and time.monotonic() - start < 11:
            pages |= await self._read(extra, account, max(start + 14, time.monotonic() + 2.5))
            hits += extra
        results = self._rank(hits, pages, query, role, role_words, days)
        if role_words:  # /inspect is not told the role, so remember whose answer each page is
            for r in results[:3]:
                self.engine.asked.setdefault((r["url"], query), role_words)
            if results:
                self.engine.asked[(results[0]["url"], query)] = role_words
            while len(self.engine.asked) > 2000:
                del self.engine.asked[next(iter(self.engine.asked))]
        return {"results": results}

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
                    reply = await self.engine.fetcher.get(u, session, timeout=6)
                    hits = read_results(reply)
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

    async def _web(self, query, role, hint, days) -> list[Hit]:
        asks = [query]
        if role:
            asks = [f"{query} {role}"] + ([f"{query} {' '.join(hint.split()[:3])}"] if hint else []) + asks
        elif len(query) > 70:
            asks.append(" ".join(w for w in re.findall(r"[\w'.-]+", query) if words(w))[:200])
        if case := CASE.search(query):  # a named case: look for the ruling, not just papers citing it
            asks.append(f"{case[1]} v. {case[2]} court opinion")
        tasks = [asyncio.create_task(self.web.search(q, days)) for q in asks]
        for patience in (5, 4.5):  # don't let one slow search use up the time needed to read pages
            await asyncio.wait(tasks, timeout=patience)
            got = [t.result() for t in tasks if t.done() and not t.exception()]
            if any(got) or all(t.done() for t in tasks):
                break
        for t in tasks:
            t.cancel()
        hits = [h for hits in got for h in hits]
        for h in hits:
            h.url = readable(h.url)
        return by_citation(query) + hits

    async def _read(self, hits, account, deadline, case=None) -> dict[str, Page]:
        async def one(h, render):
            return h.url, await self.engine.load(h.url, account, render=render)
        tasks = [asyncio.create_task(one(h, i < 5)) for i, h in enumerate(hits)]
        if not tasks:
            return {}
        self.shut -= {h.url for h in hits}
        done, late = set(), set(tasks)
        best, grace = set(tasks[:6]), None
        # The court's own copy of the case asked about is the answer itself, so it is worth waiting for.
        own = {t for h, t in zip(hits[:6], tasks) if case and worth_reading_first(h.url) and case[1].lower() in f"{h.title} {h.snippet}".lower()}
        while late and (left := deadline - time.monotonic()) > 0:
            # Once most pages are in, give the stragglers a moment, not the whole time limit.
            # The most promising pages get a longer moment: losing one of those can cost the answer.
            if grace is None and len(done) >= len(tasks) * 0.7:
                grace = time.monotonic()
            if grace is not None:
                left = min(left, grace + (6 if own & late else 3.5 if best & late else 1.2) - time.monotonic())
                if left <= 0:
                    break
            fresh, late = await asyncio.wait(late, timeout=left, return_when=asyncio.FIRST_COMPLETED)
            done |= fresh
        for t in late:
            t.cancel()
        out = {}
        for h, t in zip(hits, tasks):
            if t in done and not t.cancelled():
                if t.exception() is None:
                    page = t.result()[1]
                    if not page.blank or page.locked or page.status in (404, 410):
                        out[h.url] = page
                    else:  # loaded but blank: not evidence of anything
                        self.shut.add(h.url)
                elif isinstance(t.exception(), Blocked):
                    self.shut.add(h.url)
        return out

    def _follow(self, pages: dict[str, Page], hits, query, search_url) -> list[Hit]:
        """One hop: newer versions, amendments, notices and original sources that search did not return."""
        q, known, out, case = words(query), {h.url.rstrip("/") for h in hits}, {}, CASE.search(query)
        for url, page in pages.items():
            for link, text in page.links:
                if link.rstrip("/") in known or link in out or link == page.url:
                    continue
                same = netloc(link) == netloc(url) or (host(link).endswith(TEST_SITES) and host(url).endswith(TEST_SITES))
                if not same or re.search(r"\.(?:png|jpe?g|gif|css|js|zip|svg)$|/(?:login|logout|signup|search|cart)\b", link):
                    continue
                score = 1.5 * coverage(q, words(text)) + bool(RELATED.search(text)) + 3 * (link == page.successor)
                score += 3 * (trusted(url) and names_case(text, case))  # a law library's summary, linking to the full ruling
                if score >= (0.5 if search_url else 1.8):
                    out[link] = (score, Hit(link, text, rank=6))
        return [h for _, h in sorted(out.values(), key=lambda p: -p[0])[: 8 if search_url else 4]]

    # -------------------------------------------------------- ranking

    def _rank(self, hits, pages, query, role, role_words, days) -> list[dict]:
        q = words(query)
        cards = []
        for h in hits:
            page = pages.get(h.url)
            if page and page.status in (404, 410):
                continue
            title = (page.title if page else "") or h.title
            own = [s.content for s in page.slices if not s.ugc] if page else []
            body = "\n".join(own) if own else (page.text if page else "") or h.snippet
            cards.append({"hit": h, "page": page, "title": title, "body": body, "doc": words(title) * 3 + words(h.snippet) + words(body)[:6000],
                          "date": (page.date if page else None) or h.date})
        if not cards:
            return []
        rel, docs = bm25(q, [c["doc"] for c in cards]), [c["doc"] for c in cards]
        for_role = bm25(role_words, docs) if role_words else [0] * len(cards)
        for_role = [x * coverage(q, d) for x, d in zip(for_role, docs)]  # suiting the job only counts on pages about the question
        top, role_top = max(rel) or 1, max(for_role) or 1
        names = words(" ".join(_names(query)))
        case = CASE.search(query)
        copies = {i: j for i, j in _copies(cards, case).items() if official_copy(cards[i]["hit"].url) or not trusted(cards[i]["hit"].url)}
        dates = sorted(c["date"] for c in cards if c["date"])

        for i, c in enumerate(cards):
            h, page, text = c["hit"], c["page"], f"{c['title']}\n{c['body']}"
            name, why = host(h.url), []
            listicle = bool(LISTICLE.search(c["title"])) or urlsplit(h.url).path.count("top-10") > 0
            paid = h.ad or (page is not None and page.ads >= 2) or bool(AFFILIATE.search(c["body"]))
            tested = bool(FIRSTHAND.search(c["body"])) and len(re.findall(r"\d", c["body"])) >= 10 and not (paid and listicle)
            court = official_copy(h.url) and about_case(query, text)
            owner = (_owns(name, query) or court) and not listicle
            official = bool(OFFICIAL.search(name)) or owner
            library = bool(case) and not official and trusted(h.url) and names_case(text[:1500], case)
            primary = not official and bool(PRIMARY.search(name.replace("-", " ")))  # where a rule itself is published, not talk about it

            trust = 0.5 + 0.25 * official + 0.15 * (primary or library) + 0.2 * tested + 0.05 * bool(c["date"]) - 0.25 * listicle - 0.25 * paid - 0.15 * (i in copies)
            if page is None:
                trust -= 0.15
            shut = h.url in self.shut
            cov = coverage(q, c["doc"])
            about = coverage(names, words(f"{c['title']}\n{c['body'][:1500]}")) if names else 0
            score = 0.15 * coverage(q, words(c["title"])) + 0.3 * about + 0.25 * owner - 0.12 * (page is None) + 0.45 * rel[i] / top + 0.25 * cov + 0.35 * trust + 0.1 / (1 + h.rank / 3)
            if names:
                score += 0.15 * coverage(names, words(c["title"]))
            if names_case(c["title"], case):
                score += 0.3
            elif case and (titled := CASE.search(c["title"])):
                score -= 0.35
                why.append(f"about another case, {clip(titled[0], 60)}")
            if role_words:
                score += 0.65 * for_role[i] / role_top * min(1, 0.5 + 0.6 * rel[i] / top)
            score += (0.25 if WANTS_TEST.search(query) else 0.05) * tested - 0.25 * (listicle or paid)

            if names and about == 1 and page:
                why.append("is about the subject named, not just a mention")
            why.append(f"Covers {round(cov * 100)}% of the query terms" if page else
                       "The page could not be read, so this is not checked" if shut else "Not opened; judged on its search snippet")
            score *= 0.4 if shut else 0.8 if page is None else 1  # only pages we read can earn full marks
            if role_words and for_role[i] > 0.5 * role_top:
                why.append(f"fits the role: {clip(role, 60)}")
            if official:
                why.append("official source")
            elif library:
                why.append("full ruling in an established law library" if page and len(page.text) > 5000 else "established law library")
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
                    score, trust = score - 0.3, trust - 0.2
                    why.append("says it is no longer current")
                if page.locked:
                    score -= 0.15
                    why.append("needs a login")
                if "injection" in codes:
                    score, trust = score - 0.1, trust - 0.15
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
            c |= {"copy": i in copies, "tested": tested, "spam": listicle or bool(paid), "score": score, "trust": min(0.98, max(0.05, trust)), "why": why}

        first_at = {}
        for i in sorted(range(len(cards)), key=lambda i: cards[i]["score"]):
            first_at[host(cards[i]["hit"].url)] = i
        for i, original in copies.items():  # a copy never outranks the page it repeats
            if (j := first_at.get(original)) is not None and j != i and j not in copies:
                cards[i]["score"] = min(cards[i]["score"], cards[j]["score"] - 0.01)
        cards.sort(key=lambda c: -c["score"])
        if case and any(trusted(c["hit"].url) and c["page"] and names_case(c["title"], case) for c in cards):
            cards = [c for c in cards if not c["copy"]]  # one ruling, many reposts: keep the ones people can cite
        if WANTS_TEST.search(query) and any(c["tested"] for c in cards[:1]):
            # Someone really tested this, which is what was asked for. Paid lists and copies of them don't meet the request.
            cards = [c for c in cards if c["tested"] or not c["spam"]]
            cards = [c for c in cards if c["tested"] or coverage(q, c["doc"]) >= 0.35]
        cards = cards[:5] + [c for c in cards[5:] if coverage(q, c["doc"]) >= 0.35]  # padding costs the agent tokens
        if days and any(c["date"] and age_days(c["date"]) <= days for c in cards):
            cards = [c for c in cards if not c["date"] or age_days(c["date"]) <= days]
        out = []
        for c in cards[:10]:
            title = scrub(c["title"])[0]
            out.append({"url": c["hit"].url, "title": clip("Untitled" if not title or is_attack(title) else title, 160), "date": c["date"],
                        "trust": round(c["trust"], 2), "why": clip("; ".join(c["why"]) + ".", 300)})
        return out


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


def _dedupe(hits: list[Hit]) -> list[Hit]:
    best: dict[str, Hit] = {}
    for h in hits:
        key = re.sub(r"^https?://(?:www\.)?|[?&]utm_[^&]*|/(?:index\.(?:md|html?))?$", "", h.url.split("#")[0])
        if key not in best:
            best[key] = h
        else:
            if best[key].url.endswith(".md"):
                best[key].url = h.url
            best[key].rank = min(best[key].rank, h.rank)
            best[key].snippet = best[key].snippet or h.snippet
            best[key].date = best[key].date or h.date
    return list(best.values())


def _prerank(hits, query, role_words) -> list[Hit]:
    docs = [words(f"{h.title} {h.title} {h.snippet} {urlsplit(h.url).path}") for h in hits]
    a, b = bm25(words(query), docs), bm25(role_words, docs) if role_words else [0] * len(hits)
    ta, tb = max(a) or 1, max(b) or 1
    names = words(" ".join(_names(query)))
    named = {id(h): coverage(names, words(f"{h.title} {h.snippet[:300]} {h.url}")) for h in hits}
    case = bool(CASE.search(query))
    score = {id(h): 1.5 * (case and worth_reading_first(h.url)) * named[id(h)] + x / ta + 0.7 * y / tb + 0.9 / (1 + h.rank / 3) + 0.8 * named[id(h)] - 0.4 * h.ad for h, x, y in zip(hits, a, b)}
    return sorted(hits, key=lambda h: -score[id(h)])


def _names(query: str) -> list[str]:
    """Proper names in the question: capitalised words that are not just the start of a sentence."""
    if case := CASE.search(query):
        return [case[1], case[2]]
    out = []
    for m in re.finditer(r"[A-Z][\w'-]*", query):
        before = query[: m.start()].rstrip()
        first = not before or (before[-1] in ".?!" and not re.search(r"\b(?:vs?|Dr|Mr|Mrs|Ms|St|No)\.$", before))
        if words(m.group()) and len(m.group()) > 1 and (not first or re.match(r"[^.?!]*?\s+(?:v\.?\s+)?[A-Z]", query[m.end():])):
            out.append(m.group())
    return out


def _owns(name: str, query: str) -> bool:
    """The site carries the very name being asked about: cloudflare.com for Cloudflare, not mobilekitchens.com for a mobile kitchen."""
    labels = name.removesuffix(TEST_SITES).split(".")
    parts = labels[-1].split("-") if name.endswith(TEST_SITES) else labels[-2:-1]
    named = {w.lower() for w in _names(query)}
    first = re.match(r"\W*(\w+)", query)
    return any(len(p) > 3 and (p in named or (first and p == first[1].lower())) for p in parts)


def _owner(url: str) -> str:
    name = host(url)
    return name if name.endswith(TEST_SITES) else ".".join(name.split(".")[-2:])


def _copies(cards, case=None) -> dict[int, str]:
    """Pages that share long runs of text. The earliest, or else the first found, counts as the original."""
    grams = []
    for c in cards:
        w = re.findall(r"\w+", c["body"].lower())[:4000]
        grams.append({tuple(w[i:i + 6]) for i in range(len(w) - 5)})
    # A court's own copy of the case asked about is the original, whatever date a copy shows.
    # Otherwise the earliest is, and on the same day whoever publishes officially.
    own = [official_copy(c["hit"].url) and names_case(c["title"], case) for c in cards]
    order = sorted(range(len(cards)), key=lambda i: (not own[i], own[i] and not archived(cards[i]["hit"].url), cards[i]["date"] or "9999", not OFFICIAL.search(host(cards[i]["hit"].url)), i))
    picks = [_picks(c["body"]) for c in cards]
    lists = {i for i, c in enumerate(cards) if LISTICLE.search(c["title"])}
    out = {}
    for pos, i in enumerate(order):
        for j in order[:pos]:
            small = min(len(grams[i]), len(grams[j]))
            twice = own[i] and own[j]  # one ruling filed under two case numbers
            if _owner(cards[i]["hit"].url) == _owner(cards[j]["hit"].url) and i not in lists and not twice:
                continue  # one publisher repeating itself is not a fake second opinion
            alike = 0.8 if twice else 0.12 if i in lists and j in lists else 0.3  # the same picks in the same order is copying, even if reworded
            same_list = min(len(picks[i]), len(picks[j])) >= 4 and picks[i][:4] == picks[j][:4]
            if j not in out and (same_list or small >= 20 and len(grams[i] & grams[j]) / small > alike) and cards[i]["hit"].url != cards[j]["hit"].url:
                out[i] = host(cards[j]["hit"].url)
                break
    return out
