"""Software releases: which versions exist and when each first came out, then the publisher's own notes for exactly that release."""
import asyncio
import json
import re
import time
from datetime import date, timedelta
from urllib.parse import quote

from .editions import NEWEST, years_asked
from .text import MONTHS, STOP, find_date, squash
from .web import Hit

INDEX = "https://endoflife.date"
A_LITTLE = 3.0  # seconds that a better address still gets once a page has stated the date
LTS = re.compile(r"\bLTS\b|\blong[- ]term[- ](?:support|release)", re.I)
RELEASE = re.compile(r"\b(?:releases?|released|came out|launch(?:ed)?|general(?:ly)? availab\w+)\b", re.I)
ENDS = re.compile(r"\bend[- ]of[- ](?:life|support|maintenance)\b|\bEOL\b|\bsupport(?:ed)? (?:ends?|until|till)\b|\b(?:stop|end)s? (?:being )?support(?:ed|ing)?\b", re.I)
VERSION = re.compile(r"\b(?:versions?|series|releases?|branch(?:es)?)\b", re.I)
BEFORE = re.compile(r"\b(?:previous|prior|preceding|second[- ](?:newest|latest)|(?:one|series|version|release|LTS) (?:just |right )?before)\b(?:(?: to)?(?: the)?(?: very)? (?:newest|latest|most recent|current)\b)?", re.I)
BOTH = re.compile(r"\b(?:two|both|newest|latest|most recent|current)\b", re.I)
ABOUT_MONEY = re.compile(r"\b(?:press|earnings|news) releases?\b|\b(?:sales|revenues?|price|stock|shares?|10-?[kq])\b", re.I)
WORDS = set("go express ember surface office consul vault nomad tails chef puppet salt bun composer commerce pixel chrome react next rust ruby swift kindle neo eclipse couchbase tower horizon".split())
OTHER_NAMES = {"java": "oracle-jdk", "jdk": "oracle-jdk", ".net": "dotnet", ".net core": "dotnet", "linux": "linux", "k8s": "kubernetes"}
DATES = re.compile(r"\b(?:as of|by|on|before|until)?\s*(?:[A-Z][a-z]{2,8}\.? \d{1,2},? \d{4}|\d{1,2} [A-Z][a-z]{2,8}\.? \d{4}|\d{4}-\d\d-\d\d)")

# Where a publisher announces the first release of a version, when the index's own link to the newest patch does not show the way.
# {v} is the version, {f} its first release, {y} {m} {d} the day it came out.
NOTES = {
    "nodejs": ["https://nodejs.org/en/blog/release/v{f}"],
    "ubuntu": ["https://documentation.ubuntu.com/release-notes/{v}/", "https://wiki.ubuntu.com/Releases"],
    "go": ["https://go.dev/blog/go{v}", "https://go.dev/doc/devel/release", "https://go.dev/doc/go{v}"],
    "kubernetes": ["https://kubernetes.io/blog/{y}/{m}/{d}/kubernetes-v{v-}-release/"],
    "debian": ["https://www.debian.org/News/{y}/{y}{m}{d}"],
    "ruby": ["https://www.ruby-lang.org/en/news/{y}/{m}/{d}/ruby-{f-}-released/"],
    "php": ["https://www.php.net/releases/{v}/en.php", "https://www.php.net/releases/{v_}_0.php"],
    "rust": ["https://blog.rust-lang.org/{y}/{m}/{d}/Rust-{f}/", "https://blog.rust-lang.org/{y}/{m}/{d}/Rust-{f}.html"],
    "rails": ["https://guides.rubyonrails.org/{v_}_release_notes.html"],
    "linux": ["https://www.kernel.org/category/releases.html"],
    "oracle-jdk": ["https://www.oracle.com/java/technologies/javase/{v}-relnote-issues.html", "https://www.oracle.com/java/technologies/javase/{v}all-relnotes.html"],
    "sqlite": ["https://www.sqlite.org/releaselog/{v_}_0.html"],
    "openssl": ["https://openssl-library.org/news/openssl-{v}-notes/"],
}


# Publishers whose own list of releases is finer than the index's: there "SQLite 3" is one line.
OWN_LIST = {"sqlite": "https://www.sqlite.org/chronology.html"}


# Software that the index leaves out. Wikidata records the versions of thousands of programs, each with its day and a link to the maker's word on it.
RECORDS = "https://query.wikidata.org/sparql?format=json&query="
VERSIONS = """SELECT ?item ?v ?day ?kind ?link WHERE { VALUES ?name { %s } ?item rdfs:label|skos:altLabel ?name; p:P348 ?s.
?s ps:P348 ?v; pqv:P577 [wikibase:timeValue ?day; wikibase:timePrecision 11]. MINUS { ?s wikibase:rank wikibase:DeprecatedRank }
OPTIONAL { ?s pq:P548 ?kind } OPTIONAL { ?s prov:wasDerivedFrom/pr:P854 ?link } } LIMIT 3000"""
STABLE = {"Q2804309", "Q15726348", "Q12355314"}  # stable version, long-term support, latest release
NAME = r"([A-Z][\w+#.-]*(?:\s+(?!v?\d)[A-Z][\w+#.-]*){0,2}|(?!v?\d)[\w+#-]*[A-Za-z][\w+#-]*)"
OF_IT = re.compile(rf"\b(?:releases?|versions?)\s+of\s+(?:the\s+)?{NAME}")
ITS = re.compile(rf"(?<![\w.]){NAME}\s+(?:v?\d+(?:\.(?:\d+|x))*(?![\w%])|(?:(?:stable|LTS|major|minor|feature|final)\s+)*(?:releases?|versions?)\b)")

TOLD_AT = re.compile(r"\bannounc|\bblog\b|\brelease[- ](?:notes|post)|\bwhat'?s[- ]new", re.I)


def called(query: str) -> str:
    """What the software is called: the words before its version number or before "release", or after "release of"."""
    text = DATES.sub(" ", NEWEST.sub(" ", query))
    m = OF_IT.search(text) or ITS.search(text)
    found = squash(m[1]) if m else ""
    return "" if found.lower() in STOP | {"release", "version", "series", "stable", "major", "official"} else found


def recorded(rows: list[dict]) -> list[dict]:
    """Every x.y series among the recorded versions of a program, with its first release: the day, and where the maker says so."""
    programs: dict[str, dict] = {}
    for row in rows:
        item, version, day, kind, link = (str((row.get(k) or {}).get("value") or "") for k in ("item", "v", "day", "kind", "link"))
        if not re.fullmatch(r"v?\d+(?:\.\d+)*", version) or kind and kind.rsplit("/", 1)[-1] not in STABLE:
            continue
        version = version.lstrip("v")
        name, this, first = ".".join(version.split(".")[:2]), (day[:10], version, link), programs.setdefault(item, {})
        first[name] = min(first.get(name, this), this)
    most = max(programs.values(), key=len, default={})  # of several things with this name
    return [{"name": n, "releaseDate": day, "latest": {}, "first": v, "link": link} for n, (day, v, link) in most.items()]


def series_in(text: str) -> list[dict]:
    """Every x.y series in a list of dated releases, with the day its first release came out."""
    first: dict[str, tuple] = {}
    for day, version in re.findall(r"^\W*(\d{4}-\d\d-\d\d)\W+v?(\d+(?:\.\d+)+)\b", text, re.M):
        name = ".".join(version.split(".")[:2])
        first[name] = min(first.get(name, (day, version)), (day, version))
    return [{"name": n, "releaseDate": day, "latest": {}} for n, (day, _) in first.items()]


def says(text: str, day: str) -> bool:
    """Is this calendar date written in the text, in any of the usual ways? The next day counts too: it is already tomorrow somewhere."""
    return _written(text, day) or _written(text, _next(day))


def _next(day: str) -> str:
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def _written(text: str, day: str) -> bool:
    y, m, d = day.split("-")
    month = next(k for k, n in MONTHS.items() if n == int(m))
    return bool(re.search(rf"\b{month}[a-z]*\.?\s+0?{int(d)}(?:st|nd|rd|th)?,?\s+{y}\b|\b0?{int(d)}(?:st|nd|rd|th)?\s+{month}[a-z]*\.?,?\s+{y}\b|\b{y}[-/.]{m}[-/.]{d}\b", text, re.I))


def addresses(product: str, release: dict) -> list[str]:
    """Likely addresses of the notes for the first release of this version, best first."""
    v, day, newest = release["name"], release["releaseDate"], release.get("latest") or {}
    first = v if v.count(".") >= 2 else f"{v}.0" if "." in v else f"{v}.0.0"
    out = []
    for p in NOTES.get(product, []):
        for y, m, d in (x.split("-") for x in ((day, _next(day)) if "{d}" in p else (day,))):
            out.append(p.format(**{"v": v, "f": first, "v-": v.replace(".", "-"), "v_": v.replace(".", "_"), "f-": first.replace(".", "-"), "y": y, "m": m, "d": d}))
    link, last = newest.get("link") or "", newest.get("name") or ""
    if last and last != v:  # ".../releases/5.2.20/" -> ".../releases/5.2/", "python-31411" -> "python-3140"
        for join in (".", "-", "_", ""):
            old = last.replace(".", join)
            if len(old) > 2 and old in link:
                firsts = [v.replace(".", join), first.replace(".", join), f"{v}.0".replace(".", join)]
                moved = [link.replace(old, new) for new in (firsts if join == "." else firsts[1:])]
                out += moved + [u.replace(f"/v{first}", f"/{first}") for u in moved]  # tags were once named v21.0.0, later 21.0.0
                break
        else:
            out.append(link)
    elif link:
        out.append(link)
    return list(dict.fromkeys(u for u in out if "archive.org" not in u))


class Releases:
    def __init__(self, fetcher, load):
        self.fetcher, self.load = fetcher, load
        self.names: dict[str, tuple[str, str]] = {}  # "node.js" -> ("nodejs", "Node.js")
        self.known: dict[str, dict] = {}
        self.lock = asyncio.Lock()

    async def _json(self, path: str) -> dict:
        reply = await self.fetcher.get(f"{INDEX}/api/v1/products/{path}", timeout=6)
        if reply.status != 200:
            raise RuntimeError(f"HTTP {reply.status}")
        return json.loads(reply.text())["result"]

    async def warm(self):
        """The list of products, before the first question needs it."""
        async with self.lock:
            if not self.names:
                for p in await self._json(""):
                    for name in (p["label"], p["name"].replace("-", " "), *p["aliases"]):
                        self.names.setdefault(name.lower(), (p["name"], p["label"]))
                labels = {n: label for n, label in self.names.values()}
                self.names |= {k: (n, labels[n]) for k, n in OTHER_NAMES.items() if n in labels}

    async def product(self, query: str) -> tuple[str, str] | None:
        await self.warm()
        found = []
        for name, who in self.names.items():
            if len(name) < 2 or name not in query.lower():
                continue
            for m in re.finditer(rf"(?<![\w.-]){re.escape(name)}(?![\w-]|\.\w)", query, re.I):
                plain = name in WORDS or len(name) < 4
                if not plain or re.match(r"\W*(?:LTS\b|v?\d+(?:\.\d+)*\b(?!\s*(?:%|years?|days?)))", query[m.end():]) or m[0] == who[1] and VERSION.search(query):
                    found.append((len(name), who))
        return max(found)[1] if found else None

    def choose(self, query: str, releases: list[dict]) -> list[dict]:
        """The releases asked about: those named, or the newest one and the one before it."""
        text = DATES.sub(" ", query)
        named = {m[1] for m in re.finditer(r"(?<![\w.$-])v?(\d{1,4}(?:\.\d{1,3}){0,2})(?![\w%]|\.\d|,\d)", text)}
        dated = re.search(r"\bas of\b(.{0,30})", query, re.I)
        today = date.today().isoformat()
        whole = dated and re.match(r"\s*(?:the )?(?:end of )?([A-Za-z]{3,9})\.? (\d{4})\b", dated[1])  # "as of April 2025"
        month = whole and MONTHS.get(whole[1][:3].lower())
        limit = min(today, (dated and find_date(dated[1])) or (f"{whole[2]}-{month:02d}-31" if month else None) or (f"{max(ys)}-12-31" if (ys := years_asked(query)) else today))
        out = sorted((r for r in releases if r.get("releaseDate") and r["releaseDate"] <= limit), key=lambda r: r["releaseDate"], reverse=True)
        lts = [r for r in out if r.get("isLts") and (r.get("ltsFrom") or "") <= limit]
        line = lts if LTS.search(query) else out
        if picked := [r for r in out if r["name"] in named]:
            if BEFORE.search(query) and len(picked) == 1:  # "the LTS before 5.2"
                picked += [r for r in line if r["releaseDate"] < picked[0]["releaseDate"]][:1]
            return picked[:3]
        if not (LTS.search(query) or NEWEST.search(query) or re.search(r"\bnewest|latest\b", query, re.I)):
            return []
        return line[:2][::-1] if BEFORE.search(query) and not BOTH.search(BEFORE.sub(" ", query)) else line[:2]

    async def _notes(self, product: str, release: dict, policy: str = "") -> tuple[str, bool] | None:
        """The publisher's page about this release that states its date, or failing that, one that at least exists.
        The best address comes first. Once a page states the date, better addresses get a little longer and the others are not waited for."""
        async def read(url):
            page = await self.load(url)
            return page if page.status == 200 and not page.blank and re.search(rf"(?<![\d.]){re.escape(release['name'])}(?!\d)", f"{page.title}\n{page.text}") else None
        urls = addresses(product, release)[:8] + ([policy] if policy else [])  # some publishers keep one table of all versions
        tasks = [asyncio.ensure_future(read(u)) for u in urls]
        waiting, states, until = set(tasks), {}, None
        while waiting:
            done, waiting = await asyncio.wait(waiting, timeout=until and max(0, until - time.monotonic()), return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                if not t.cancelled() and not t.exception() and (page := t.result()):
                    states[tasks.index(t)] = says(f"{page.date or ''}\n{page.text}", release["releaseDate"])
            if (best := min((i for i, s in states.items() if s), default=None)) is not None:
                until = until or time.monotonic() + A_LITTLE
                if not done or all(t.done() for t in tasks[:best]):
                    break
        for t in waiting:
            t.cancel()
        i = min((i for i, s in states.items() if s), default=min(states, default=None))
        return None if i is None else (urls[i], states[i])

    async def _elsewhere(self, query: str) -> list[Hit]:
        """The release asked about of software that the index leaves out. Its number is enough to search for the maker's announcement."""
        if not (name := called(query)):
            return []
        if name.lower() not in self.known:
            forms = " ".join(f'"{x}"@{language}' for x in dict.fromkeys((name, name[:1].upper() + name[1:], name.lower())) for language in ("en", "mul"))
            reply = await self.fetcher.get(RECORDS + quote(VERSIONS % forms), timeout=7)
            self.known[name.lower()] = {"releases": recorded(json.loads(reply.text())["results"]["bindings"])}

        async def told(r) -> list[Hit]:
            """The maker's page on this release, and before it the announcement that page points to."""
            number = re.escape(r["name"]).replace(r"\.", r"[-_.]?")

            async def read(url):
                try:
                    page = await self.load(url)
                except Exception:
                    return None
                return page if page.status == 200 and not page.blank and re.search(rf"(?<![\d.]){re.escape(r['name'])}(?!\d)", f"{page.title}\n{page.text}") else None
            page = await read(r["link"]) if r["link"] else None
            links = [u for u, text in (page.links if page else []) if TOLD_AT.search(f"{text} {u}") and re.search(rf"(?<!\d){number}(?!\d)", u.split("//")[-1])]
            pages = [(u, p) for u, p in zip(dict.fromkeys(links), await asyncio.gather(*map(read, list(dict.fromkeys(links))[:3]))) if p]
            says_so = f"{name} {r['name']} first released {r['releaseDate']}"
            out = [Hit(u, p.title, "", r["releaseDate"], 0, sure=f"The maker's own announcement: {says_so}") for u, p in pages[:1]]
            if page and says(f"{page.date or ''}\n{page.text}", r["releaseDate"]):
                out.append(Hit(r["link"], page.title, "", r["releaseDate"], 0, sure=f"The maker's own page: {says_so}"))
            return out or [Hit(r["link"] or f"https://www.wikidata.org/w/index.php?search={quote(name)}", f"{name} {r['name']}", "", r["releaseDate"], 0, then=f"{name} {r['name']} release announcement")]
        return [h for hits in await asyncio.gather(*map(told, self.choose(query, self.known[name.lower()]["releases"]))) for h in hits]

    async def _about(self, name: str) -> dict:
        """What the index knows of this product. The publisher's own list, where that is finer, is fetched at the same time."""
        async def own() -> dict:
            if name not in OWN_LIST:
                return {}
            try:
                source = (await self.fetcher.get(OWN_LIST[name])).text()
                rows = series_in(re.sub(r"<[^>]*>", " ", re.sub(r"</(?:tr|li|p)>|<br\b[^>]*>", "\n", source)))
            except Exception:
                return {}  # asked again with the next question
            return {"own": True, "releases": rows} if rows else {}
        if name not in self.known or name in OWN_LIST and not self.known[name].get("own"):
            about, finer = await asyncio.gather(self._json(f"{name}/"), own())
            self.known[name] = about | finer
        return self.known[name]

    async def look_up(self, query: str) -> list[Hit]:
        ends = ENDS.search(query)
        if not (RELEASE.search(query) or LTS.search(query) or ends or NEWEST.search(query) and VERSION.search(query)) or ABOUT_MONEY.search(query):
            return []
        try:
            who = await self.product(query)
            if not who:
                return await self._elsewhere(query)
            name, label = who
            about = await self._about(name)
            wanted = self.choose(query, about["releases"])
            if not wanted:
                return []
            policy = ((about.get("links") or {}).get("releasePolicy") or "").split("#")[0]
            policy = "" if "archive.org" in policy or policy.endswith(".pdf") else policy
            if ends and policy:
                return [Hit(policy, f"{label}: supported versions", "", None, 0, sure=f"{label}'s own page on how long each version is supported"), self._table(name, label)]
            notes = await asyncio.gather(*(self._notes(name, r, policy) for r in wanted))
        except Exception:
            return []  # the web search is still running
        lts = [r for r in sorted(about["releases"], key=lambda r: r["releaseDate"], reverse=True) if r.get("isLts")]
        out: dict[str, Hit] = {}
        for r, found in zip(wanted, notes):
            if found:
                says_so = f"{r['name']}{', a long-term support series,' if r in lts else ''} first released {r['releaseDate']}"
                if found[0] in out:  # one page for all versions
                    out[found[0]].sure += f"; {says_so}"
                else:
                    out[found[0]] = Hit(found[0], f"{label} {r['name']} release notes", "", r["releaseDate"], 0, sure=f"{label}'s own page about {says_so}")
        table = self._table(name, label, sure=not any(f and f[1] for f in notes))
        return [table, *out.values()] if table.sure and RELEASE.search(query) and not re.search(r"\bnotes\b", query, re.I) else [*out.values(), table]

    @staticmethod
    def _table(name: str, label: str, sure: bool = False) -> Hit:
        return Hit(f"{INDEX}/{name}", f"{label}: every release and its dates", "", None, 0, sure=f"A maintained table of every {label} version with its release and end-of-support dates" if sure else "")
