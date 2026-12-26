"""Things that come out again and again: ask for the newest edition by its year, and go straight to a conference's own proceedings."""
import asyncio
import re
from datetime import date

from .text import words
from .web import Hit

NEWEST = re.compile(r"\b(?:most recent|(?:the )?(?:very )?(?:latest|newest)|current(?:ly)?|this year'?s?|up[- ]to[- ]date|as of (?:now|today))\b", re.I)
BEFORE = re.compile(r"\b(?:previous|prior|last|preceding) (?:edition|year|one|conference)\b|\bedition before\b|\byear before\b|\bboth (?:editions|proceedings|years)\b", re.I)
ANTHOLOGY = "https://aclanthology.org"
# Conferences whose official proceedings, with the chairs' own figures in the front matter, are in the ACL Anthology.
VENUE = re.compile(r"\b(ACL|EMNLP|NAACL|EACL|AACL|IJCNLP|COLING|CoNLL|LREC|TACL|SemEval|WMT)(?:[- ]?(?:IJCNLP|HLT|COLING))?\b(?!\s*(?:injur|tear|surg|reconstruct|repair))")
PAPERS = re.compile(r"\b(?:papers?|proceedings|accept\w*|submissions?|submitted|front matter|editions?|conferences?|chairs?)\b", re.I)


def years_asked(query: str) -> list[int]:
    return sorted({int(y) for y in re.findall(r"\b((?:19|20)\d\d)\b", query)}, reverse=True)


def by_year(query: str) -> list[str]:
    """ "The most recent X" finds old pages that once said so. Asking for this year and last year finds the newest ones."""
    if not NEWEST.search(query) or years_asked(query):
        return []
    core, year = re.sub(r"\s+", " ", NEWEST.sub(" ", query)).strip(), date.today().year
    return [f"{core} {year}", f"{core} {year - 1}"]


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

    async def look_up(self, query: str) -> list[Hit]:
        m = VENUE.search(query)
        if not m or not PAPERS.search(query):
            return []
        try:
            volumes = await self._main_volumes(m[1].lower())
        except Exception:
            return []
        have = sorted((y for y in volumes if y <= date.today().year), reverse=True)
        years = [y for y in years_asked(query) if y in volumes]
        if not years and years_asked(query):
            return []
        if not years:
            years = have[:3]
            if BEFORE.search(query) and not re.search(r"\bboth\b|\btwo\b", query, re.I):
                years[:2] = years[1::-1]  # "the edition before the most recent" is the answer, the newest is only there to compare with
        elif len(years) == 1 and BEFORE.search(query):
            years += [y for y in have if y < years[0]][:1]
        newest = have[0] if have else None
        return [Hit(volumes[y], f"Proceedings of {m[1]} {y}: front matter", "", None, 0,
                    sure=f"Official proceedings front matter of {m[1]} {y}" + (", the newest edition" if y == newest else ", the edition before the newest" if len(have) > 1 and y == have[1] else ", two editions before the newest" if y in have[2:3] else ""))
                for y in years[:3]]


async def gather_quietly(*jobs, patience: float) -> list:
    """Results of the jobs that finish in time. The rest are left out, not waited for."""
    tasks = [asyncio.ensure_future(j) for j in jobs]
    if tasks:
        await asyncio.wait(tasks, timeout=patience)
    for t in tasks:
        if not t.done():
            t.cancel()
    return [t.result() if t.done() and not t.cancelled() and not t.exception() else None for t in tasks]
