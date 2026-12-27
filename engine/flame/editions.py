"""Things that come out again and again: ask for the newest edition by its year, and go straight to a conference's own proceedings."""
import asyncio
import re
from datetime import date

from .text import MONTHS, as_of, undated, words
from .web import Hit

NEWEST = re.compile(r"\b(?:most recent|(?:the )?(?:very )?(?:latest|newest)|current(?:ly)?|this year'?s?|up[- ]to[- ]date|as of (?:now|today))\b", re.I)
BEFORE = re.compile(r"\b(?:previous|prior|last|preceding) (?:edition|year|one|conference)\b|\bedition before\b|\byear before\b|\bboth (?:editions|proceedings|years)\b", re.I)
ANTHOLOGY = "https://aclanthology.org"
# Conferences whose official proceedings, with the chairs' own figures in the front matter, are in the ACL Anthology.
VENUE = re.compile(r"\b(ACL|EMNLP|NAACL|EACL|AACL|IJCNLP|COLING|CoNLL|LREC|TACL|SemEval|WMT)(?:[- ]?(?:IJCNLP|HLT|COLING))?\b(?!\s*(?:injur|tear|surg|reconstruct|repair))")
PAPERS = re.compile(r"\b(?:papers?|proceedings|accept\w*|submissions?|submitted|front matter|editions?|conferences?|chairs?)\b", re.I)


def years_asked(query: str) -> list[int]:
    """The years a question is about. The day in "the newest one as of June 2025" is not one of them: it says when to look."""
    return sorted({int(y) for y in re.findall(r"\b((?:19|20)\d\d)\b", undated(query))}, reverse=True)


def last_day(query: str) -> str:
    """The day up to which things count: the one that is asked for, or today."""
    return as_of(query) or date.today().isoformat()


_THE_NEWEST = r"(?:the )?(?:very )?(?:most recent|latest|newest|current|last)(?: (?:one|edition|year|report|survey|release|statement|decision|conference|meeting|issue|award|version))?"
# "of the edition before the most recent", "of the year before the current one": which one is meant, and nothing about what is asked
ONE_BACK = re.compile(rf"\b(?:(?:of|from|in|for|by|at) )?(?:the )?(?:edition|year|one)?\s*(?:just |right |immediately )?(?:before|preceding|prior to|previous to) {_THE_NEWEST}\b|"
                      rf"\b(?:the )?(?:second|2nd)[- ](?:most recent|latest|newest)\b|\bprevious to {_THE_NEWEST}\b", re.I)


def looks_back(query: str) -> bool:
    """Is it about the edition before the newest one?"""
    return not years_asked(query) and bool(ONE_BACK.search(query) or BEFORE.search(query) and not re.search(r"\bboth\b|\btwo\b", query, re.I))


def by_year(query: str) -> list[str]:
    """ "The most recent X" finds old pages that once said so. Asking for this year and last year finds the newest ones."""
    back = looks_back(query)
    if not (NEWEST.search(query) or back) or years_asked(query):
        return []
    query, year = undated(query), int(last_day(query)[:4])
    core = re.sub(r"\s+", " ", NEWEST.sub(" ", BEFORE.sub(" ", ONE_BACK.sub(" ", query)) if back else query)).strip(" ,.:;")
    return [f"{core} {y}" for y in ((year - 1, year - 2, year) if back else (year, year - 1))]


TOLD_ONCE = re.compile(r"/(?:news\w*|press\w*|blog|announcements?|releases?|statements?|20\d\d/\d\d?)/", re.I)  # written once, on its day, unlike a page that is kept up
TO_COME = re.compile(r"\b(?:will|forecasts?|predict\w*|predictions?|expected|upcoming|previews?|call for (?:papers|submissions|participation)|cfp|save the date|roadmap|what to expect|countdown|when (?:is|will))\b", re.I)
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"


def edition_of(title: str, url: str) -> int:
    """The year that a page's title or address gives for the thing it is about, not the day on which it was put up. 0 if it gives none, or a range."""
    now, name = date.today().year, re.split(r" \| ", title)[0]
    years = {int(y) for y in re.findall(r"(?<![\d.$€£])((?:19|20)\d\d)(?![\d%]|\.\d)", name)}
    if len(years) > 1 and re.search(r"(?:19|20)\d\d\s*(?:-|–|—|to|and|through)\s*(?:19|20)\d\d", name):
        return 0
    if not years:
        path = re.sub(rf"/(?:19|20)\d\d/(?:\d{{1,2}}|{_MONTH})(?=/|$)", "/", re.sub(r"^https?://[^/]+", "", url.lower()))  # "/2026/04/" says when, not which
        years = {int(y) for y in re.findall(r"(?<![\d.])((?:19|20)\d\d)(?![\d.])", path)}
    return max((y for y in years if y <= now), default=0) if len(years) < 3 else 0


def same_series(title: str) -> str:
    """A title without its numbers and months. The statements of one committee all have the same one."""
    return " ".join(words(re.sub(rf"\b{_MONTH}\b|\S*\d\S*", " ", title, flags=re.I)))


def stages(query: str, pages: list[tuple[str, str, str, bool, float]]) -> dict[int, tuple[float, str]]:
    """For "the most recent" or "the one before the most recent": how much better or worse each page (address, title, date, vouched for, share of the question it covers) fits, and why."""
    back = looks_back(query)
    if not back and not newest_year(query):
        return {}
    today, out = last_day(query), {}
    year = [0 if TO_COME.search(t) else edition_of(t, u) for u, t, *_ in pages]
    for i, (y, (_, _, day, *_)) in enumerate(zip(year, pages)):
        if as_of(query) and (y > int(today[:4]) or not y and day > today and TOLD_ONCE.search(pages[i][0])):
            out[i], year[i] = (-0.6, f"came out after {today}"), 0
    for only_vouched in (True, False):  # what the publisher itself has counts, before what others put into their titles
        have = sorted({y for y, (_, _, _, ok, cov) in zip(year, pages) if y and (ok and cov >= 0.45 or not only_vouched and cov >= 0.7)}, reverse=True)
        if have and have[0] >= int(today[:4]) - 5:
            newest = have[0]
            wanted = (have[1] if len(have) > 1 and have[1] >= newest - 4 else newest - 1) if back else newest
            for i, y in enumerate(year):
                if y == wanted:
                    out[i] = (0.9, f"the {y} edition, the one before the newest ({newest})") if back else (0.35, f"the {y} edition, the newest one found")
                elif y == newest:
                    out[i] = (-0.3, f"the newest edition ({y}), not the one before it")
                elif y:
                    out[i] = (-0.6 if back else -0.35, f"the {y} edition, not the {'one before the newest' if back else 'newest'}")
            break
    groups: dict[tuple, list[int]] = {}
    for i, (u, t, day, ok, _) in enumerate(pages):  # statements and decisions that come out several times a year
        if ok and day and day <= today and i not in out and len((name := same_series(t)).split()) >= 2:
            groups.setdefault((re.sub(r"^https?://(?:www\.)?([^/]+).*", r"\1", u), name), []).append(i)
    for group in groups.values():
        days = sorted({pages[i][2] for i in group}, reverse=True)
        if len(days) > 1:
            for i in group:
                nth = days.index(pages[i][2])
                out[i] = (0.6, f"the last one but one, of {days[1]}") if back and nth == 1 else (-0.2, f"the newest one, of {days[0]}") if back and not nth else \
                    (0.35, f"the newest of its kind, of {days[0]}") if not nth else (-0.35, f"there is a newer one, of {days[0]}")
    return out


ORDINALS = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth".split(), 1)}


def series(title: str) -> dict[str, tuple]:
    """The numbers that place this in a series: a year, an edition ("Fourth", "12th", "AR6") or a version ("PostgreSQL 19.1")."""
    out = {}
    if years := [int(y) for y in re.findall(r"(?<![\d.])(20[0-3]\d)(?![\d.])", title) if int(y) <= date.today().year + 1]:
        out["year"] = (max(years),)
    if m := re.search(r"\b(\d{1,3})(?:st|nd|rd|th)\b|\b(" + "|".join(ORDINALS) + r")\b|\bAR(\d)\b", title, re.I):
        out["edition"] = (int(m[1] or m[3] or ORDINALS[m[2].lower()]),)
    if m := re.search(r"\b(?:[A-Z][\w.]*[A-Za-z]|version|release)(?:\s*\(20\d\d\))?[\s:(]+v?(\d{1,2}(?:\.\d{1,3}){0,2})(?![\d%])\b", title):
        out["version"] = tuple(map(int, m[1].split(".")))
    return out


def newer(title: str, other: str) -> bool:
    """Is `other` a later item of the same series as `title`? "IPCC Fourth Assessment Report" -> "Sixth Assessment Report"."""
    mine, theirs = series(title), series(other)
    kind = next((k for k in ("year", "edition", "version") if k in mine and k in theirs), None)
    n = min(len(mine[kind]), len(theirs[kind])) if kind else 0  # "26" and "26.13" may well be the same one
    if kind is None or theirs[kind][:n] <= mine[kind][:n]:
        return False
    a, b = ({w for w in words(t.split(" | ")[0].split(" - ")[0]) if not re.search(r"\d", w) and w not in ORDINALS} for t in (title, other))
    if kind == "version":  # the same product is enough
        return bool(set(words(title)[:1]) & b or set(words(other)[:1]) & a)
    return len(a & b) >= 2 and len(a & b) / min(len(a), len(b)) >= 0.6 or bool(a) and a == b


def newest_year(query: str) -> bool:
    return bool(NEWEST.search(query)) and not years_asked(query)


class Editions:
    def __init__(self, fetcher):
        self.fetcher = fetcher
        self.volumes: dict[str, dict[int, str]] = {}

    async def _main_volumes(self, venue: str) -> dict[int, str]:
        """Year -> address of the front matter of that year's main volume."""
        if venue not in self.volumes:
            text = (await self.fetcher.get(f"{ANTHOLOGY}/venues/{venue}/", timeout=9)).text()
            best: dict[int, tuple[int, str]] = {}
            for year, name in re.findall(rf"/volumes/(\d{{4}})\.{venue}-([\w]+)/", text):
                order = ["long", "main", "1", "volume1", "papers"].index(name) if name in ("long", "main", "1", "volume1", "papers") else 9
                if order < best.get(int(year), (9, ""))[0]:
                    best[int(year)] = (order, f"{ANTHOLOGY}/{year}.{venue}-{name}.0.pdf")
            for letter, yy in re.findall(r"/volumes/([A-Z])(\d\d)-1/", text):
                year = int(yy) + (1900 if int(yy) > 60 else 2000)
                best.setdefault(year, (1, f"{ANTHOLOGY}/{letter}{yy}-1000.pdf"))
            self.volumes[venue] = {y: u for y, (_, u) in best.items()}
        return self.volumes[venue]

    async def _held(self, address: str, until: str) -> bool:
        """Was the conference over by that day? The page about the front matter says in which month it was."""
        try:
            text = (await self.fetcher.get(address.removesuffix(".pdf") + "/", timeout=6)).text()
            return MONTHS[re.search(r"Month:?\s*</dt>\s*<dd[^>]*>\s*([A-Z][a-z]{2})", text)[1].lower()] <= int(until[5:7])
        except Exception:
            return int(until[5:7]) == 12

    async def _usual_volumes(self, venue: str, years: list[int], this: int) -> dict[int, str]:
        """The same without the site's list, which does not always answer: the usual addresses that turn out to exist."""
        urls = {y: f"{ANTHOLOGY}/{y}.{venue}-{'main' if venue in ('emnlp', 'coling', 'lrec') else '1' if venue in ('conll', 'wmt', 'semeval') else 'long'}.0.pdf"
                for y in sorted({*years, *(y - 1 for y in years), *(range(this - 3, this + 1) if not years else ())}) if y >= 2020}
        there = await gather_quietly(*(self.fetcher.get(u, timeout=8, method="HEAD") for u in urls.values()), patience=8)
        return {y: u for (y, u), reply in zip(urls.items(), there) if reply is not None and reply.status == 200}

    async def look_up(self, query: str) -> list[Hit]:
        m = VENUE.search(query)
        if not m or not PAPERS.search(query):
            return []
        until = last_day(query)
        try:
            volumes = await self._main_volumes(m[1].lower())
        except Exception:
            volumes = await self._usual_volumes(m[1].lower(), years_asked(query), int(until[:4]))
        have = sorted((y for y in volumes if y <= int(until[:4])), reverse=True)
        if as_of(query) and have and have[0] == int(until[:4]) and not await self._held(volumes[have[0]], until):
            have.pop(0)
        years = [y for y in years_asked(query) if y in volumes]
        if not years and years_asked(query):
            return []
        if not years:
            years = have[:3]
            if looks_back(query):
                years[:2] = years[1::-1]  # "the edition before the most recent" is the answer, the newest is only there to compare with
        elif len(years) == 1 and BEFORE.search(query):
            years += [y for y in have if y < years[0]][:1]
        by = f" by {until}" if as_of(query) else ""
        which = dict(zip(have, (f", the newest edition{by}", ", the edition before the newest", ", two editions before the newest")))
        return [Hit(volumes[y], f"Proceedings of {m[1]} {y}: front matter", "", None, 0, sure=f"Official proceedings front matter of {m[1]} {y}{which.get(y, '')}") for y in years[:3]]


async def gather_quietly(*jobs, patience: float) -> list:
    """Results of the jobs that finish in time. The rest are left out, not waited for."""
    tasks = [asyncio.ensure_future(j) for j in jobs]
    if tasks:
        await asyncio.wait(tasks, timeout=patience)
    for t in tasks:
        if not t.done():
            t.cancel()
    return [t.result() if t.done() and not t.cancelled() and not t.exception() else None for t in tasks]
