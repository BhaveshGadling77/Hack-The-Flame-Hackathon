"""Software releases: which versions exist and when each first came out, then the publisher's own notes for exactly that release."""
import asyncio
import json
import re
import time
from datetime import date, timedelta
from urllib.parse import quote

from .decisions import has_list
from .editions import NEWEST, gather_quietly
from .text import MONTHS, STOP, day_said, find_date, next_day, says, squash, version_form
from .contents import in_english
from .web import Hit, plain

INDEX = "https://endoflife.date"
A_LITTLE = 3.0  # seconds that a better address still gets once a page has stated the date
NOTES_BY, ANNOUNCED_BY, PLAIN = 7.0, 8.5, 3.3  # when trying the known addresses ends, when the search for an announcement ends with what it has, and the score of a page that says it all
LTS = re.compile(r"\bLTS\b|\blong[- ]term[- ](?:support|release)", re.I)
RELEASE = re.compile(r"\b(?:releases?|released|came out|launch(?:ed)?|general(?:ly)? availab\w+)\b", re.I)
ENDS = re.compile(r"\bend[- ]of[- ](?:life|support|maintenance)\b|\bEOL\b|\bsupport(?:ed)? (?:ends?|until|till)\b|\b(?:stop|end)s? (?:being )?support(?:ed|ing)?\b", re.I)
VERSION = re.compile(r"\b(?:versions?|series|releases?|branch(?:es)?)\b", re.I)
BEFORE = re.compile(r"\b(?:previous|prior|preceding|second[- ](?:newest|latest)|(?:one|series|version|release|LTS) (?:just |right )?before)\b(?:(?: to)?(?: the)?(?: very)? (?:newest|latest|most recent|current)\b)?", re.I)
BOTH = re.compile(r"\b(?:two|both|newest|latest|most recent|current)\b", re.I)
SEVERAL = re.compile(r"\b(?:two|three|both|each|every|all|compare\w*|difference|versus|vs|history|list|versions)\b|\breleases\b(?= (?:of|for|since|in|between|and)\b)|\band (?:the )?(?:one|previous|prior|second)\b", re.I)
ABOUT_MONEY = re.compile(r"\b(?:press|earnings|news) releases?\b|\b(?:sales|revenues?|price|stock|shares?|10-?[kq])\b", re.I)
WORDS = set("go express ember surface office consul vault nomad tails chef puppet salt bun composer commerce pixel chrome react next rust ruby swift kindle neo eclipse couchbase tower horizon".split())
OTHER_NAMES = {"java": "oracle-jdk", "jdk": "oracle-jdk", ".net": "dotnet", ".net core": "dotnet", "linux": "linux", "k8s": "kubernetes"}
DATES = re.compile(r"\b(?:as of|by|on|before|until)?\s*(?:[A-Z][a-z]{2,8}\.? \d{1,2},? \d{4}|\d{1,2} [A-Z][a-z]{2,8}\.? \d{4}|\d{4}-\d\d-\d\d)")

# Where a publisher announces the first release of a version, when the index's own link to the newest patch does not show the way.
# {v} is the version, {f} its first release, {c} its name, {y} {m} {d} the day it came out.
NOTES = {
    "nodejs": ["https://nodejs.org/en/blog/release/v{f}"],
    "ubuntu": ["https://documentation.ubuntu.com/release-notes/{v}/", "https://wiki.ubuntu.com/Releases"],
    "go": ["https://go.dev/blog/go{v}", "https://go.dev/doc/devel/release", "https://go.dev/doc/go{v}"],
    "kubernetes": ["https://kubernetes.io/blog/{y}/{m}/{d}/kubernetes-v{v-}-release/"],
    "debian": ["https://www.debian.org/releases/{c}/", "https://www.debian.org/News/{y}/{y}{m}{d}"],
    "ruby": ["https://www.ruby-lang.org/en/news/{y}/{m}/{d}/ruby-{f-}-released/"],
    "php": ["https://www.php.net/releases/{v}/en.php", "https://www.php.net/releases/{v_}_0.php"],
    "rust": ["https://blog.rust-lang.org/{y}/{m}/{d}/Rust-{f}/", "https://blog.rust-lang.org/{y}/{m}/{d}/Rust-{f}.html"],
    "rails": ["https://guides.rubyonrails.org/{v_}_release_notes.html"],
    "linux": ["https://www.kernel.org/category/releases.html"],
    "oracle-jdk": ["https://www.oracle.com/java/technologies/javase/{v}-relnote-issues.html", "https://www.oracle.com/java/technologies/javase/{v}all-relnotes.html"],
    "sqlite": ["https://www.sqlite.org/releaselog/{v_}_0.html"],
    "jenkins": ["https://www.jenkins.io/changelog/{v}/"],
    "apache-spark": ["https://spark.apache.org/news/index.html"],
    "openssl": ["https://openssl-library.org/news/openssl-{v}-notes/"],
}


# Publishers whose own list of releases is finer than the index's: there "SQLite 3" is one line.
BECAME_LTS = re.compile(r"\b(?:became|becomes?|entered|enters?|moved (?:in)?to|promoted to|turned|started|start(?: date)? of|went)\b[^.?]{0,24}\bLTS\b|\bLTS (?:start|promotion|transition|since|began)\b", re.I)
OWN_LIST = {"sqlite": "https://www.sqlite.org/chronology.html", "apache-spark": "https://spark.apache.org/news/index.html"}


# Software that the index leaves out. Wikidata records the versions of thousands of programs, each with its day and a link to the maker's word on it.
RECORDS = "https://query.wikidata.org/sparql?format=json&query="
VERSIONS = """SELECT ?item ?v ?day ?kind ?link ?site WHERE { VALUES ?name { %s } ?item rdfs:label|skos:altLabel ?name; p:P348 ?s.
?s ps:P348 ?v; pqv:P577 [wikibase:timeValue ?day; wikibase:timePrecision 11]. MINUS { ?s wikibase:rank wikibase:DeprecatedRank }
OPTIONAL { ?s pq:P548 ?kind } OPTIONAL { ?s prov:wasDerivedFrom/pr:P854 ?link } OPTIONAL { ?item wdt:P856 ?site } } LIMIT 4000"""
STABLE = {"Q2804309", "Q15726348", "Q12355314"}  # stable version, long-term support, latest release
NAME = r"([A-Z][\w+#.-]*(?:\s+(?!v?\d)[A-Z][\w+#.-]*){0,2}|(?!v?\d)[\w+#-]*[A-Za-z][\w+#-]*)"
OF_IT = re.compile(rf"\b(?:releases?|versions?)\s+of\s+(?:the\s+)?{NAME}")
ITS = re.compile(rf"(?<![\w.]){NAME}\s+(?:v?\d+(?:\.(?:\d+|x))*(?![\w%])|(?:(?:stable|LTS|major|minor|feature|final)\s+)*(?:releases?|versions?)\b)")

OF_AN_OFFICE = re.compile(r"\b(?:NIST|FIPS|ISO(?:/IEC)?|IEC|IEEE|ANSI|RFC|ITU|WHO|IPCC|IMF|United Nations)\b")  # their publications have versions too, but they are not software
GENERIC = set("linux server framework language platform software database enterprise community edition open source project the on for and".split())
AFFIXES = re.compile(r"(?:-?(?:lang|js|project|magazine|foundation|blog|db|labs|software|org|dev|hq|community|os|linux|source))?")
UMBRELLAS = ("gnu.org", "apache.org", "kde.org", "gnome.org", "eclipse.org", "microsoft.com", "google.com", "apple.com", "android.com", "mozilla.org", "oracle.com", "redhat.com", "sourceforge.io", "github.io")
OWNERS = {"git": ("github.blog", "git-scm.com"), "libreoffice": ("documentfoundation.org",), "typescript": ("devblogs.microsoft.com",), "dotnet": ("devblogs.microsoft.com",), "kotlin": ("jetbrains.com",), "chrome": ("chromereleases.googleblog.com",), "java": ("inside.java", "openjdk.org"), "jdk": ("inside.java", "openjdk.org"), "openjdk": ("inside.java", "openjdk.org"), "ios": ("apple.com",), "ipados": ("apple.com",), "macos": ("apple.com",), "watchos": ("apple.com",), "windows": ("microsoft.com",), "ubuntu": ("canonical.com",), "android": ("googleblog.com",), "python": ("pythoninsider.blogspot.com",)}


def _site(url: str) -> str:
    """Who runs the address: "blog.rust-lang.org" -> "rust-lang.org", and on GitHub the account."""
    parts = re.sub(r"^https?://(?:www\.)?", "", url).lower().split("/")
    return "/".join(parts[:2]) if parts[0] == "github.com" else ".".join(parts[0].split(".")[-2:])


ANYBODYS = (".github.io", ".gitlab.io", ".readthedocs.io", ".netlify.app", ".vercel.app", ".pages.dev")  # only their name, or that of the project, says whose they are


def makers_own(url: str, label: str, sites: set[str]) -> bool:
    """Is this address the maker's? It is a site the index links to, or it carries the name: fedoramagazine.org for Fedora, but not javatpoint.com for Java."""
    if (site := _site(url)) in sites:
        return True
    names = [w for w in re.findall(r"[a-z0-9]+", label.lower().replace(".js", "js").replace(".net", "dotnet")) if len(w) > 2 and w not in GENERIC]
    names += ["".join(re.findall(r"[a-z0-9]+", label.lower()))]
    host = re.sub(r"^https?://(?:www\.)?", "", url).lower().split("/")[0]
    if any(host == o or host.endswith(f".{o}") for n in names for o in OWNERS.get(n, ())):
        return True
    own = site.split("/")[1] if site.startswith("github.com/") else site.split(".")[0]
    if any(s.split(".")[0] == own for s in sites):  # the maker is at ziglang.org, so ziglang.cc is somebody else
        return False
    return any(own.startswith(n) and AFFIXES.fullmatch(own[len(n):]) for n in names) or host.endswith(UMBRELLAS) and any(n in re.split(r"[./-]", "/".join(url.lower().split("/")[2:4]) if host.endswith(ANYBODYS) else url.lower()) for n in names)


def states(page, version: str, day: str) -> bool:
    """Does the page give this version and the day it came out?"""
    text = f"{page.title}\n{page.date or ''}\n{page.text}"
    return says(text, day) and bool(re.search(version_form(version), text))


LANGUAGE = re.compile(r"(?<=[a-z])/(?:ar|cs|da|de|es|fa|fi|fr|he|hi|hu|id|it|ja|jp|ko|kr|nl|no|pl|pt|ro|ru|sv|th|tr|uk|vi|zh)(?:-[a-zA-Z]{2,4})?/")
EARLY = re.compile(r"(?:\b|(?<=\d))(?:m\d{1,2}|alpha|beta|rc|preview|pre-?release|candidate|nightly|milestone|snapshot|upcoming|schedule|roadmap|delay(?:s|ed)?|postponed)(?:\b|(?=\d))", re.I)
IS_OUT = re.compile(r"\b(?:released?|releasing|available|availability|is (?:finally |now |officially )?here|announc\w+|out now|launch\w*)\b", re.I)
TO_COME = re.compile(r"\bupcoming\b|\bwill (?:announce|release|launch|publish)\b|\bcoming soon\b|\bwill (?:be|come|ship)\b[^.]{0,40}\b(?:released|available|out)\b|\bnext (?:week|month)\b", re.I)
SAYS_OUT = re.compile(r"\b(?:releas\w+|announc\w+|introduc\w+|available|availability|launch\w*|is (?:here|out|now)|GA|what'?s[- ]new)\b", re.I)
LISTING = re.compile(r"/(?:feed|rss|tags?|category|categories|archives?|page|minutes)(?:/|$)|/\d{4}/\d\d(?:/\d\d)?/?$|\.(?:xml|rss)$", re.I)
TALK = re.compile(r"^https?://(?:help|forums?|community|discuss|discourse|users)\.|github\.com/[^/]+/[^/]+/(?:discussions|issues|pull)/|^https?://[^/]+/(?:forums?|community)/", re.I)  # anybody may write there
TOLD_THERE = re.compile(r"^(?!.*(?:\?|\b(?:expected|when|how|why|cannot|can't|not working|error|issues?|problems?)\b)).*\b(?:released|release (?:announcement|thread|of)|announc\w+|is (?:now )?(?:out|here)|available)\b", re.I)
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
        item, version, day, kind, link, site = (str((row.get(k) or {}).get("value") or "") for k in ("item", "v", "day", "kind", "link", "site"))
        if not re.fullmatch(r"v?\d+(?:\.\d+)*", version) or kind and kind.rsplit("/", 1)[-1] not in STABLE:
            continue
        version = version.lstrip("v")
        name, this, first = ".".join(version.split(".")[:2]), (day[:10], version, link, site), programs.setdefault(item, {})
        first[name] = min(first.get(name, this), this)
    most = max(programs.values(), key=len, default={})  # of several things with this name
    return [{"name": n, "releaseDate": day, "latest": {"name": v, "link": link}, "first": v, "link": link, "site": site} for n, (day, v, link, site) in most.items()]


def series_in(text: str) -> list[dict]:
    """Every x.y series in a list of dated releases, with the day its first release came out."""
    first: dict[str, tuple] = {}
    listed = re.findall(r"^\W*(\d{4}-\d\d-\d\d)\W+v?(\d+(?:\.\d+)+)\b", text, re.M)
    listed += [(find_date(day), version) for version, day in re.findall(r"\bv?(\d+(?:\.\d+)+) released\s+([A-Z][a-z]+ \d{1,2}, \d{4})\b", text)]  # a list of news
    for day, version in listed:
        name = ".".join(version.split(".")[:2])
        first[name] = min(first.get(name, (day, version)), (day, version))
    return [{"name": n, "releaseDate": day, "latest": {}} for n, (day, _) in first.items()]


EVEN_IS_STABLE = re.compile(r"\bnginx\b", re.I)  # 1.26 and 1.28 are its stable branches, 1.27 was the one for new features
LTS_COMES_LATER = re.compile(r"\bJenkins\b", re.I)  # its 2.504 came out in one week of many, the long-term release made from it is 2.504.1, a month later
EACH_IS_MAJOR = re.compile(r"\b(?:WordPress|FFmpeg|GHC|Glasgow Haskell|Moodle|VirtualBox)\b", re.I)  # 6.6 and 6.7 are both major releases to their makers


def named_by_year(release: dict) -> bool:
    """LibreOffice 24.8 and Ubuntu 24.10 are called after the year, so "24" is not a version of its own."""
    year, month = release["releaseDate"][:4], release["releaseDate"][5:7]
    years = {year, str(int(year) + 1)} if month >= "11" else {year}
    return release["name"].split(".")[0] in years | {y[2:] for y in years}


BEGINS = re.compile(r"\d+(?:\.[01])?(?:\.0)*")  # 5, 5.0, and 7.1 where 7.0 was never fit for use


def firsts(line: list[dict], limit: str) -> list[dict]:
    """The first release of every major version, newest first. Empty where the maker counts otherwise (Kubernetes has been at 1.x since 2015), or where the list does not go back to the first one."""
    first: dict[str, dict] = {}
    numbered = sorted((r for r in line if re.match(r"\d", r["name"])), key=lambda r: r["releaseDate"])
    if len(numbered) > 1 and all(map(named_by_year, numbered[-2:])):
        return []
    for r in numbered:
        first.setdefault(r["name"].split(".")[0], r)
    found = sorted(first.values(), key=lambda r: r["releaseDate"], reverse=True)
    recent = len(found) > 1 and len(found) < len(line) and found[0]["releaseDate"] >= next_day(limit, -5 * 365)
    return [r for r in found if BEGINS.fullmatch(r["name"])] if recent and BEGINS.fullmatch(found[0]["name"]) else []


def addresses(product: str, release: dict) -> list[str]:
    """Likely addresses of the notes for the first release of this version, best first."""
    v, day, newest = release["name"], release["releaseDate"], release.get("latest") or {}
    first = v if v.count(".") >= 2 else f"{v}.0" if "." in v else f"{v}.0.0"
    out = []
    for p in NOTES.get(product, []):
        if "{c}" in p and not release.get("codename"):
            continue
        for y, m, d in (x.split("-") for x in ((day, next_day(day)) if "{d}" in p else (day,))):
            out.append(p.format(**{"v": v, "f": first, "v-": v.replace(".", "-"), "v_": v.replace(".", "_"), "f-": first.replace(".", "-"), "y": y, "m": m, "d": d, "c": (release.get("codename") or "").lower()}))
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
    if repo := re.match(r"https://(?:raw\.githubusercontent|github)\.com/([^/]+/[^/]+)/", link):
        out += [f"https://github.com/{repo[1]}/releases/tag/{tag}" for tag in (f"v{first}", first)]
    return list(dict.fromkeys(u for u in out if "archive.org" not in u))


def _begun(job) -> asyncio.Future:
    """The job, started. If nobody waits for it in the end, its failure is nobody's business either."""
    task = asyncio.ensure_future(job)
    task.add_done_callback(lambda t: t.cancelled() or t.exception())
    return task


def out_of_turn(line: list[dict]) -> bool:
    """Whether the latest release belongs to an older series, as Duck 3.6 a month after Duck 4.3. "The newest" can then mean either."""
    numbers = [tuple(map(int, r["name"].split("."))) if re.fullmatch(r"\d+(?:\.\d+)*", r["name"]) else () for r in line[:2]]
    return len(numbers) == 2 and all(numbers) and numbers[0][0] < numbers[1][0]


class Releases:
    def __init__(self, fetcher, load, search=None, within=None):
        self.fetcher, self.load, self.search, self.within = fetcher, load, search, within
        self.names: dict[str, tuple[str, str]] = {}  # "node.js" -> ("nodejs", "Node.js")
        self.known: dict[str, dict] = {}
        self.slow: dict[tuple, list] = {}  # known addresses that have not answered yet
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

    @staticmethod
    def limit(query: str) -> str:
        """The day up to which releases count: "as of March 1 2025", or today."""
        dated = re.search(r"\bas of\b(.{0,30})", query, re.I)
        today = date.today().isoformat()
        whole = dated and re.match(r"\s*(?:the )?(?:end of )?([A-Za-z]{3,9})\.? (\d{4})\b", dated[1])  # "as of April 2025"
        month = whole and MONTHS.get(whole[1][:3].lower())
        return min(today, (dated and find_date(dated[1])) or (f"{whole[2]}-{month:02d}-31" if month else None) or (f"{max(ys)}-12-31" if (ys := re.findall(r"\b(?:19|20)\d\d\b", query)) else today))

    def choose(self, query: str, releases: list[dict]) -> list[dict]:
        """The releases asked about: those named, or the newest one and the one before it."""
        text, limit = DATES.sub(" ", query), self.limit(query)
        named = {m[1] for m in re.finditer(r"(?<![\w.$-])v?(\d{1,4}(?:\.\d{1,3}){0,2})(?![\w%]|\.\d|,\d)", text)}
        out = sorted((r for r in releases if r.get("releaseDate") and r["releaseDate"] <= limit), key=lambda r: r["releaseDate"], reverse=True)
        if (whole := re.search(r"(?<![\w.])v?(\d{1,3})\.x\b", text)) and (just := [r for r in out if r["name"].split(".")[0] == whole[1]]):  # "Duck 3.x" does not mean 4.0
            out = just
        if EVEN_IS_STABLE.search(text) and (kind := re.search(r"\b(?:stable|mainline)\b", text, re.I)):
            out = [r for r in out if (int((r["name"].split(".") + ["0"])[1]) % 2 == 0) == (kind[0].lower() == "stable")]
        lts = [r for r in out if r.get("isLts") and (r.get("ltsFrom") or "") <= limit]
        if LTS_COMES_LATER.search(text):
            lts = [r | {"name": f"{r['name']}.1", "releaseDate": r["ltsFrom"]} for r in lts if r.get("ltsFrom")]
        line = lts if LTS.search(query) else out
        if re.search(r"\bmajor\b", text, re.I) and not named and not EACH_IS_MAJOR.search(text) and (majors := firsts(line, limit)):  # "the newest major release" of Grafana is 12.0, although 11.6.2 came after it
            line = majors
        if picked := [r for r in out if r["name"] in named]:
            if BEFORE.search(query) and len(picked) == 1:  # "the LTS before 5.2"
                picked += [r for r in line if r["releaseDate"] < picked[0]["releaseDate"]][:1]
            return picked[:3]
        if not (LTS.search(query) or NEWEST.search(query) or re.search(r"\bnewest|latest\b", query, re.I)):
            return []
        back = bool(BEFORE.search(query) and not BOTH.search(BEFORE.sub(" ", query)))
        if line is not out and line is not lts and len(line) > back:  # some call every feature release a major one, so that reading comes second
            other = (lts if LTS.search(query) else out)[int(back)]
            return [line[back], other if other is not line[back] else line[not back]]
        if not back and out_of_turn(line):
            return line[1::-1]
        pair = line[:2][::-1] if back else line[:2]
        if BEFORE.search(query) and not back or SEVERAL.search(query):
            return pair
        return pair[:1] + [r | {"aside": True} for r in pair[1:]]  # one is asked for, the other only shows that it is the right one

    async def _notes(self, product: str, release: dict, policy: str = "") -> tuple[str, bool] | None:
        """The publisher's page about this release that states its date, or failing that, one that at least exists.
        The best address comes first. Once a page states the date, better addresses get a little longer and the others are not waited for."""
        async def read(url):
            page = await self.load(url)
            return page if page.status == 200 and not page.blank and re.search(version_form(release["name"]), f"{page.title}\n{page.text}") else None
        urls = addresses(product, release)[:8] + ([policy] if policy else [])  # some publishers keep one table of all versions
        tasks = [_begun(read(u)) for u in urls]
        waiting, states, until, latest = set(tasks), {}, None, time.monotonic() + NOTES_BY  # one site that does not answer must not cost the others
        while waiting and time.monotonic() < latest:
            done, waiting = await asyncio.wait(waiting, timeout=max(0, min(until or latest, latest) - time.monotonic()), return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                if not t.cancelled() and not t.exception() and (page := t.result()):
                    states[tasks.index(t)] = says(f"{page.date or ''}\n{page.text}", release["releaseDate"])
            if (best := min((i for i, s in states.items() if s), default=None)) is not None:
                until = until or time.monotonic() + A_LITTLE
                if not done or all(t.done() for t in tasks[:best]):
                    break
        if any(states.values()):
            for t in waiting:
                t.cancel()
        else:  # the best address may only be slow: it is looked at again before anything less is taken for an answer
            self.slow[product, release["name"]] = [(u, t) for u, t in zip(urls, tasks) if t in waiting]
        i = min((i for i, s in states.items() if s), default=min(states, default=None))
        return None if i is None else (urls[i], states[i])

    async def _announced(self, label: str, release: dict, sites: set[str]) -> Hit | None:
        """The maker's own announcement, when no known address leads to it. The version and roughly the day are known, so a page that gives both is the one.
        The day it gives is the one that counts: an index can be weeks off."""
        if not self.search:
            return None
        v, day = release["name"], date.fromisoformat(release["releaseDate"])
        known = [o for w in re.findall(r"[a-z]+", label.lower()) for o in OWNERS.get(w, ())] + sorted(s for s in sites if "/" not in s)
        asks = [self.search(f"{label} {v} released {day:%B} {day.day}, {day.year} announcement")]
        asks += [self.within(s, f"{label} {v} release announcement {day.year}") for s in list(dict.fromkeys(known))[:2]] if self.within else []  # the open web can be all copies and comments
        begun = time.monotonic()
        lists = [x for x in await gather_quietly(*asks, patience=5) if x]
        hits = [h for n in range(14) for x in lists for h in x[n:n + 1]]
        whole = re.sub(r"(?:\.0)+$", "", v)  # 12.0 is announced as "Grafana 12"
        number = re.compile(rf"(?<!\d){re.escape(whole)}".replace(r"\.", "[-_.]?") + r"(?:[-_.]?0)*(?!\d|[-_.]\d)")  # "1.18" and "elixir-v1-18-0-released", but not "1.18.2"
        patch = re.compile(rf"(?<!\d){re.escape(v)}".replace(r"\.", "[-_.]?") + r"[-_.]\d{1,2}(?!\d|[-_.]\d)")  # the first one fit for use can be 11.4.2
        likely = lambda h: 2 * bool(number.search(f"{h.title} {h.url}")) + bool(patch.search(f"{h.title} {h.url}")) + (h.date in (release["releaseDate"], next_day(release["releaseDate"]))) + 2 * says(h.snippet, release["releaseDate"]) - 3 * bool(LISTING.search(h.url)) - 0.5 * h.url.endswith(".md")
        for h in hits:
            h.url = in_english(plain(h.url), "")
        best: dict[str, Hit] = {}
        for h in sorted((h for h in hits if makers_own(h.url, label, sites)), key=likely, reverse=True):
            best.setdefault(re.sub(r"[?#].*|(?:\.md|\.html?|/)$", "", h.url), h)
        own = [Hit(u, h.title, h.snippet, h.date, h.rank) for h in list(best.values())[:9] for u in dict.fromkeys((LANGUAGE.sub("/", h.url, count=1), h.url))][:11]  # the same page in English comes first
        names_it = re.compile(rf"\b{re.escape(label.split()[-1])}\W{{1,3}}(?:version |v)?{version_form(v)}(?!(?:\.0)*\.[1-9])", re.I)  # "Duck 12 is here", rather than "Partners cheer for Duck, now at 12"

        named_so = rf"\b{re.escape(label.split()[-1])}\W{{1,3}}(?:version |v)?{version_form(v)}(?!(?:\.0)*\.[1-9])"
        tells = re.compile(rf"\b(?:announc\w+|releas\w+|availab\w+|introduc\w+)\b[^.\n]{{0,60}}{named_so}|{named_so}[^.\n]{{0,40}}\b(?:(?:is|are) (?:now |finally |officially )?(?:available|out|here|released)|has been released)\b", re.I)  # "The project announces the release of Duck 25.8"

        some_day = next_day(release["releaseDate"]).endswith("-01")  # the index has the last day of a month where it only knows the month

        def judged(i: int, h: Hit, p) -> tuple | None:
            """How well this page announces the release, and the day it gives."""
            if p.status != 200 or p.blank or not re.search(version_form(v), f"{p.title}\n{p.text}"):
                return None
            head = f"{p.title} {h.url}"
            said = day_said(f"{p.date or ''}\n{p.stated}\n{p.text}", release["releaseDate"])
            itself, later = number.search(head), patch.search(head)  # "Duck 24.8.1, the first fix for the Duck 24.8 family" is about 24.8.1
            itself = bool(itself and not (later and later.start() < itself.start()))
            about = -1.5 if EARLY.search(head) else 1.5 if itself else 0.3 * bool(said and later)  # a follow-up counts only where nothing announces the release itself
            if (not said or some_day) and about > 0 and IS_OUT.search(p.text[:900]) and not TO_COME.search(p.text[:900]):  # its own date, near the one the index has
                near = [d for d in (*re.findall(r"published (\S{10})", p.stated), p.date, find_date(p.text[:300]), find_date(p.text[:1200])) if d and -40 <= (date.fromisoformat(d) - day).days <= 75]
                said = near[0] if near else said
            if not said:
                return None
            named, after = about > 0 and itself and bool(names_it.search(p.title)), 0 if some_day and said[:7] == release["releaseDate"][:7] else (date.fromisoformat(said) - day).days
            if after < -10 or after > 21 and not named:  # a plan or a preview, or a word of thanks long after
                return None
            score = about - 2 * bool(LISTING.search(h.url)) + 0.5 * bool(TOLD_AT.search(head)) + 0.6 * named + 0.6 * (named and bool(SAYS_OUT.search(p.title))) + 0.5 * (said == release["releaseDate"] and not some_day) + 0.9 * (about > 0 and bool(tells.search(p.text[:1500]))) - min(3, abs(after) / 10)
            score -= 1.5 * bool(TALK.search(h.url) and not TOLD_THERE.search(p.title)) + 0.6 * bool(LANGUAGE.search(h.url))
            return score + 0.3 * (said in (p.date, *re.findall(r"published (\S{10})", p.stated))) - 0.04 * i, i, h, p, said, about > 0
        good, until, reading = [], begun + ANNOUNCED_BY, {_begun(self.load(h.url)): (i, h) for i, h in enumerate(own)}
        while reading and (left := until - time.monotonic()) > 0:
            done, _ = await asyncio.wait(reading, timeout=left, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                i, h = reading.pop(t)
                if not t.cancelled() and not t.exception() and (x := judged(i, h, t.result())):
                    good.append(x)
            if done and good and max(good)[0] >= PLAIN:  # nothing will say it much better
                until = min(until, time.monotonic() + A_LITTLE)
        for t in reading:
            t.cancel()
        if not good:
            return None
        _, _, h, p, said, about = max(good)
        return Hit(h.url, p.title, "", said, 0 if about else 5, sure=f"The maker's own word on {label} {v}, first released {said}")

    @staticmethod
    async def _quietly(job) -> Hit | None:
        """What the job finds, or nothing if it fails."""
        try:
            return await asyncio.wait_for(job, ANNOUNCED_BY + 1)
        except Exception:
            return None

    async def _recorded(self, name: str) -> list[dict]:
        """Every version of a program that Wikidata records."""
        if (key := f"recorded {name.lower()}") not in self.known:
            forms = " ".join(f'"{x}"@{language}' for x in dict.fromkeys((name, name[:1].upper() + name[1:], name.lower())) for language in ("en", "mul"))
            reply = await self.fetcher.get(RECORDS + quote(VERSIONS % forms), timeout=7)
            self.known[key] = {"releases": recorded(json.loads(reply.text())["results"]["bindings"])}
        return self.known[key]["releases"]

    async def _told(self, name: str, label: str, release: dict, policy: str, sites: set[str]) -> list[tuple[str, str, str]]:
        """The publisher's pages for a release, best first: (address, the day it states, why). An announcement on its own site comes before the page on GitHub."""
        on_github = r"\bgithub(?:usercontent)?\.com/"
        notes = _begun(self._notes(name, release, policy))
        if not policy and all(re.search(on_github, u) for u in addresses(name, release)[:8]):  # the announcement will be wanted in any case
            first = await self._quietly(self._announced(label, release, sites))
            if first and not first.rank and abs((date.fromisoformat(first.date) - date.fromisoformat(release["releaseDate"])).days) <= 10:  # weeks off: the code host decides whose day it is
                notes.cancel()
                return [(first.url, first.date, first.sure)]
        else:
            first = None
        found = await notes
        told = [(found[0], release["releaseDate"] if found[1] else "", "")] if found else []
        if first:
            told.insert(1 if told and told[0][1] else 0, (first.url, first.date, first.sure))
        elif not told or not told[0][1] or re.search(on_github, told[0][0]):
            try:
                if h := await asyncio.wait_for(self._announced(label, release, sites), ANNOUNCED_BY + 1):
                    told.insert(1 if h.rank and told and told[0][1] else 0, (h.url, h.date, h.sure))  # a page that only mentions the release comes after one about it
            except Exception:
                pass  # what the known addresses gave has to do
        if (slow := self.slow.pop((name, release["name"]), [])) and (not told or not told[0][1] or re.search(on_github, told[0][0])):
            await asyncio.wait({t for _, t in slow}, timeout=A_LITTLE)
            here = [(u, page) for u, t in slow if t.done() and not t.cancelled() and not t.exception() and (page := t.result()) and not re.search(on_github, u)]
            told = [(u, release["releaseDate"], "") for u, page in here if says(f"{page.date or ''}\n{page.text}", release["releaseDate"])][:1] + told
        for _, t in slow:
            t.cancel()
        return told

    async def _elsewhere(self, query: str) -> list[Hit]:
        """The release asked about of software that the index leaves out. Its number is enough to search for the maker's announcement."""
        if OF_AN_OFFICE.search(query) or has_list(query) or not (name := called(query)):
            return []
        releases = await self._recorded(name)

        async def told(r) -> list[Hit]:
            """The maker's page on this release, and before it the announcement that page points to."""
            number = re.escape(r["name"]).replace(r"\.", r"[-_.]?")

            async def read(url):
                try:
                    page = await self.load(url)
                except Exception:
                    return None
                return page if page.status == 200 and not page.blank and re.search(version_form(r["name"]), f"{page.title}\n{page.text}") else None
            page = await read(r["link"]) if r["link"] else None
            links = [u for u, text in (page.links if page else []) if TOLD_AT.search(f"{text} {u}") and re.search(rf"(?<!\d){number}(?!\d)", u.split("//")[-1])]
            pages = [(u, p) for u, p in zip(dict.fromkeys(links), await asyncio.gather(*map(read, list(dict.fromkeys(links))[:3]))) if p]
            says_so = f"{name} {r['name']} first released {r['releaseDate']}"
            out = [Hit(u, p.title, "", r["releaseDate"], 0, sure=f"The maker's own announcement: {says_so}") for u, p in pages[:1]]
            if page and day_said(f"{page.date or ''}\n{page.text}", r["releaseDate"]):
                out.append(Hit(r["link"], page.title, "", r["releaseDate"], 0, sure=f"{'The maker\'s own page' if makers_own(r['link'], name, {_site(r['site'])} if r['site'] else set()) else 'Gives the day'}: {says_so}"))
            if not any(makers_own(h.url, name, {_site(r["site"])} if r["site"] else set()) for h in out) and (found := await self._announced(name, r, {_site(r["site"] or r["link"])} if r["site"] or r["link"] else set())):
                out = [found, *out]
            return out or [Hit(r["link"] or f"https://www.wikidata.org/w/index.php?search={quote(name)}", f"{name} {r['name']}", "", r["releaseDate"], 0, then=f"{name} {r['name']} release announcement")]
        wanted = self.choose(query, releases)
        found = []
        for r, hits in zip(wanted, await asyncio.gather(*map(told, wanted))):
            for h in hits:
                h.dated, h.aside = tuple((r["name"], r["releaseDate"]) for r in wanted), bool(r.get("aside"))
            found += hits
        return found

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

    async def _turned_lts(self, wanted: list[dict]) -> list[Hit]:
        """Node.js lines become long-term support half a year after their first release, with a release of their own: 24.11.0 for line 24."""
        try:
            every = json.loads((await self.fetcher.get("https://nodejs.org/dist/index.json", timeout=6)).text())
        except Exception:
            return []
        out = []
        for r in wanted:
            line = [x for x in every if x["lts"] and x["version"].startswith(f"v{r['name'].split('.')[0]}.")]
            if line:
                first = min(line, key=lambda x: (x["date"], len(x["version"]), x["version"]))
                v = first["version"][1:]
                out.append(Hit(f"https://nodejs.org/en/blog/release/v{v}", f"Node.js {v} (LTS)", "", first["date"], len(out), sure=f"The maker's own page: line {r['name']} became long-term support '{first['lts']}' with {v} on {first['date']}", dated=((v, first["date"]),)))
        return out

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
            if name == "nodejs" and BECAME_LTS.search(query) and (turned := await self._turned_lts(wanted)):
                return turned
            policy = ((about.get("links") or {}).get("releasePolicy") or "").split("#")[0]
            policy = "" if "archive.org" in policy or policy.endswith(".pdf") else policy
            if ends and policy:
                return [Hit(policy, f"{label}: supported versions", "", None, 0, sure=f"{label}'s own page on how long each version is supported"), self._table(name, label)]
            sites = {_site(u) for u in [*(about.get("links") or {}).values(), *((r.get("latest") or {}).get("link") or "" for r in about["releases"][:12])] if u and not re.search(r"archive\.org|wikipedia|endoflife|jsdelivr|githubusercontent|npmjs|pypi\.org|github\.com/endoflife", u)}
            releases = about["releases"]
            if re.search(r"\b(?:minor|feature|point)\b", query, re.I) and all("." not in r["name"] and re.match(r"\d+\.[1-9]", (r.get("latest") or {}).get("name") or "") for r in wanted):
                try:  # the index has one line for all of 8.x, and the question is about the steps in between
                    if finer := self.choose(query, rows := await self._recorded(label)):
                        releases, wanted = rows, finer
                except Exception:
                    pass
            for last in (False, True):
                told = await asyncio.gather(*(self._told(name, label, r, policy, sites) for r in wanted))
                days = {r["name"]: x[0][1] for r, x in zip(wanted, told) if x and x[0][1]}
                if last or not any(d > self.limit(query) for d in days.values()):
                    break
                releases = [r | {"releaseDate": days.get(r["name"], r["releaseDate"])} for r in releases]  # by the maker's word it came out later than the index has it
                wanted = self.choose(query, releases)
        except Exception:
            return []  # the web search is still running
        wanted = [r | {"releaseDate": days.get(r["name"], r["releaseDate"])} for r in wanted]
        lts = {r["name"] for r in releases if r.get("isLts")}
        out: dict[str, Hit] = {}
        for r, pages in zip(wanted, told):
            for url, _, why in pages[:1]:
                says_so = f"{r['name']}{', a long-term support series,' if r['name'] in lts else ''} first released {r['releaseDate']}"
                if url in out:  # one page for all versions
                    out[url].sure += f"; {says_so}"
                else:
                    out[url] = Hit(url, f"{label} {r['name']} release notes", "", r["releaseDate"], 0, sure=why or f"{label}'s own page about {says_so}", aside=bool(r.get("aside")))
        table = self._table(name, label, sure=not (told[0] and told[0][0][1]))
        for h in (table, *out.values()):
            h.dated = tuple((r["name"], r["releaseDate"]) for r in wanted)
        return [table, *out.values()] if table.sure and RELEASE.search(query) and not re.search(r"\bnotes\b", query, re.I) else [*out.values(), table]

    @staticmethod
    def _table(name: str, label: str, sure: bool = False) -> Hit:
        return Hit(f"{INDEX}/{name}", f"{label}: every release and its dates", "", None, 0, sure=f"A maintained table of every {label} version with its release and end-of-support dates" if sure else "")
