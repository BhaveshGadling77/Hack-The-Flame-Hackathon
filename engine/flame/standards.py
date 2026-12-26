"""Published standards: an RFC or a Python enhancement proposal is one official document, so go straight to it instead of to articles about it."""
import asyncio
import json
import math
import re
from datetime import date

from .editions import BEFORE, NEWEST, ONE_BACK, last_day, looks_back
from .text import STOP, coverage, words
from .web import Hit

RFC = re.compile(r"\bRFC[\s-]?0*([1-9]\d{0,4})\b", re.I)
PEP = re.compile(r"\bPEP[\s-]?0*(\d{1,4})\b", re.I)
PROPOSAL = re.compile(r"\bPEPs?\b|\benhancement proposals?\b|\bpython\b.*\bproposals?\b|\bproposals?\b.*\bpython\b|\baccepted python\b", re.I)
INDEX = "https://peps.python.org/api/peps.json"
PLAIN = STOP | set(words("python pep proposal enhancement accepted official version table list module modules new add adding support"))
index: dict[str, dict] = {}
# "NIST SP 800-53", "FIPS 140-3": which revision is current, and which one was before it, is what NIST's own list of publications says.
NIST = re.compile(r"\b(?:(SP|Special Publication)\s*((?:800|1800|500)-\d+[A-Z]?)|(FIPS)(?:\s+PUB)?\s*(\d{2,3}))\b(?:-\d\b)?", re.I)
OF_WHICH_DAY = re.compile(r"\b(?:revisions?|versions?|editions?|published|publication date|release date|superseded|withdrawn)\b", re.I)
NIST_LIST = "https://csrc.nist.gov/publications/search?keywords-lg=%22{n}%22&sortBy-lg=relevance&viewMode-lg=brief&ipp-lg=50&status-lg=Final%2CWithdrawn&series-lg={s}"


def _official(number: str, title: str = "", rank: int = 0) -> Hit:
    return Hit(f"https://peps.python.org/pep-{int(number):04d}/", f"PEP {int(number)} – {title}" if title else f"PEP {int(number)}", "", None, rank, sure=f"The official text of PEP {int(number)}")


async def look_up(fetcher, load, query: str, seen=None) -> list[Hit]:
    if numbers := list(dict.fromkeys(RFC.findall(query))):
        return [Hit(f"https://www.rfc-editor.org/rfc/rfc{n}.html", f"RFC {n}", "", None, i, sure=f"The official text of RFC {n}, at its publisher") for i, n in enumerate(numbers[:3])]
    if (m := NIST.search(query)) and OF_WHICH_DAY.search(query):
        return await _nist(fetcher, m, query)
    if not PROPOSAL.search(query):
        return []
    if numbers := list(dict.fromkeys(PEP.findall(query))):
        return [_official(n, rank=i) for i, n in enumerate(numbers[:3])]
    return await _described(fetcher, load, query, seen)


async def _described(fetcher, load, query: str, seen) -> list[Hit]:
    """A proposal that is described, not numbered: by its title, and by the numbers that search results on the subject mention."""
    async def listed():
        if not index:
            try:
                index.update(json.loads((await fetcher.get(INDEX, timeout=6)).text()))
            except Exception:
                pass
    hits, _ = await asyncio.gather(seen() if seen else asyncio.sleep(0, []), listed())
    asked = set(words(query)) - PLAIN
    titles = {n: set(words(p["title"])) - PLAIN for n, p in index.items()}
    common = {t: sum(t in own for own in titles.values()) for t in asked}
    weigh = {t: math.log(1 + len(titles) / (1 + n)) for t, n in common.items()}
    score = {n: sum(weigh[t] for t in asked & own) * (0.4 + 0.6 * coverage(list(own), list(asked))) for n, own in titles.items() if asked & own}
    top = max(score.values(), default=0) or 1
    score = {n: s / top for n, s in score.items()}
    said: dict[str, float] = {}
    for h in hits or []:
        for n in set(re.findall(r"\bPEP[\s-]?0*(\d{1,4})\b|\bpep-0*(\d{1,4})\b", f"{h.title} {h.url} {h.snippet}", re.I)):
            said[n[0] or n[1]] = said.get(n[0] or n[1], 0) + 1 / (1 + h.rank / 3)
    most = max(said.values(), default=0) or 1
    for n, x in said.items():
        if not index or n in index:
            score[n] = score.get(n, 0) + x / most
    likely = sorted(score, key=lambda n: -score[n])[:4]
    pages = await asyncio.gather(*(load(_official(n).url) for n in likely), return_exceptions=True)
    fits = []
    for n, p in zip(likely, pages):
        if isinstance(p, BaseException) or p.status != 200:
            continue
        best = max((coverage(list(asked), words(f"{s.title} {s.content}")) for s in p.slices), default=0)  # one section that covers most of what is asked
        fits.append((score[n] + coverage(list(asked), words(p.text)) + best, n))
    fits.sort(reverse=True)
    return [_official(n, (index.get(n) or {}).get("title", "")) for _, n in fits[:1]]


async def _nist(fetcher, m: re.Match, query: str) -> list[Hit]:
    """The revision that is asked for by its number, or the newest one and the one before it."""
    kind, number = ("SP", m[2].upper()) if m[2] else ("FIPS", m[4])
    try:
        text = (await fetcher.get(NIST_LIST.format(n=f"{kind}+{number}", s=kind), timeout=7)).text()
    except Exception:
        return []
    until, found = last_day(query), {}
    for row in re.findall(r'<tr id="result-[\s\S]*?</tr>', text):
        name, day, link = re.search(r'pub-full-display-sm-\d+">([^<]*)<', row), re.search(r"\b(\d{1,2})/(\d\d)/(\d{4})\b", row), re.search(r'href="(/pubs/[^"]*/final)"', row)
        same = name and re.match(rf"{kind} {re.escape(number)}(?: Rev\. (\d+)|-(\d+))?(?![\w-])(?=.*\(Final\))", name[1])
        if same and day and link:
            came = date(int(day[3]), int(day[1]), int(day[2])).isoformat()
            if came <= until and came > found.get(rev := int(same[1] or same[2] or 0), ("",))[0]:
                found[rev] = (came, link[1], re.sub(r" \(Final\).*", "", name[1]))  # with its last corrections
    order = sorted(found, reverse=True)
    if named := re.search(r"\b(?:rev(?:ision)?\.?|r)\s?(\d+)\b", query[m.end():], re.I):
        order = [r for r in order if r == int(named[1])] + ([r for r in order if r < int(named[1])][:1] if BEFORE.search(query) else [])
    elif looks_back(query) or ONE_BACK.search(query) or re.search(r"\bprevious|\bprior\b", query, re.I):
        order = order[1:2] + order[:1]
    elif not (NEWEST.search(query) or re.search(r"\bcurrent\b", query, re.I)):
        order = order[:1]
    return [Hit(f"https://csrc.nist.gov{found[r][1]}", f"NIST {found[r][2]}", "", found[r][0], i, sure=f"NIST's own page on {found[r][2]}, {'the newest revision' if r == max(found) else 'an earlier revision'} in its list of publications") for i, r in enumerate(order[:2])]
