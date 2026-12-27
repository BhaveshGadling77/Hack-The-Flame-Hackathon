"""Decisions and versions that come out every few months. The one who issues them keeps a list with their days, so "the latest", "the one before" and "as of June 2025" are looked up there."""
import asyncio
import re
from datetime import date

from .editions import looks_back, newest_year
from .text import find_date
from .web import Hit

# (who, the list, what is asked for -> how an address gives the day, the name of one). What is asked for most often comes last.
LISTS = [
    (re.compile(r"\bFOMC\b|\bFederal Open Market Committee\b|\bfed(?:eral)? funds (?:target|rate)\b", re.I), "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
     [(r"\bminutes\b", r"/monetarypolicy/fomcminutes(?P<y>\d{4})(?P<m>\d\d)(?P<d>\d\d)\.htm", "Minutes of the Federal Open Market Committee"),
      (r"\bimplementation note\b", r"/newsevents/pressreleases/monetary(?P<y>\d{4})(?P<m>\d\d)(?P<d>\d\d)a1\.htm", "Implementation Note issued"),
      (r"", r"/newsevents/pressreleases/monetary(?P<y>\d{4})(?P<m>\d\d)(?P<d>\d\d)a\.htm", "Federal Reserve issues FOMC statement")]),
    (re.compile(r"\b(?:ECB|European Central Bank)\b.{0,80}\b(?:monetary policy|interest rates?|deposit facility|key rates?|refinancing)\b|\b(?:monetary policy|interest rates?|deposit facility|key rates?)\b.{0,80}\b(?:ECB|European Central Bank)\b", re.I),
     "https://www.ecb.europa.eu/press/govcdec/mopo/{year}/html/index_include.en.html",  # one list for each year
     [(r"", r"/press/pr/date/\d{4}/html/ecb\.mp(?P<y>\d\d)(?P<m>\d\d)(?P<d>\d\d)~\w+\.en\.html", "ECB monetary policy decisions")]),
    (re.compile(r"\bBank of England\b.{0,80}\b(?:monetary policy|bank rate|interest rates?|MPC)\b|\b(?:monetary policy|bank rate|interest rates?|MPC)\b.{0,80}\bBank of England\b", re.I),
     "https://www.bankofengland.co.uk/monetary-policy/the-interest-rate-bank-rate",
     [(r"", r"/monetary-policy-summary-and-minutes/\d{4}/(?P<m>[a-z]+)-(?P<y>\d{4})(?=\")", "Bank of England Monetary Policy Summary and minutes")]),
    (re.compile(r"\bUnicode (?:Standard\b|versions?\b|releases?\b|\d)"), "https://www.unicode.org/history/publicationdates.html",
     [(r"", r">\s*(?P<v>\d+\.\d+\.0)\s*</td>\s*<td[^>]*>\s*(?P<y>\d{4})\s*</td>\s*<td[^>]*>\s*(?P<m>[A-Z][a-z]+) (?P<d>\d+)", "https://www.unicode.org/versions/Unicode{v}/ The Unicode Standard, Version {v}")]),
    (re.compile(r"\bR (?=\d+\.|versions?\b|releases?\b|language\b|project\b|minor\b|major\b|stable\b|series\b)|\bR-project\b"), "https://cran.r-project.org/src/base/R-4/",
     [(r"", r">R-(?P<v>\d+\.\d+\.0)\.tar\.gz</a></td><td[^>]*>(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)", "https://cran.r-project.org/bin/windows/base/old/{v}/ R {v}")]),
]
AS_OF = re.compile(r"\b(?:as of|by|before|until|at the end of|end of)\s+(?:the )?(?:end of )?((?:[A-Z][a-z]+\.? )?(?:\d{1,2}(?:st|nd|rd|th)?,? )?\d{4}|\d{1,2} [A-Z][a-z]+\.? \d{4}|\d{4}-\d\d-\d\d)")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def _when(query: str) -> tuple[str, str]:
    """(the last day to look at, the beginning of the day that is meant), as in ("2025-06-30", "") for "as of June 2025" and ("", "2025-06") for "the June 2025 statement"."""
    asof = AS_OF.search(query)
    text = asof[1] if asof else query
    day = find_date(text) or ""
    if not day and (m := re.search(r"\b([A-Z][a-z]{2,8})\.? (\d{4})\b", text)) and m[1][:3].lower() in MONTHS:
        day = f"{m[2]}-{MONTHS.index(m[1][:3].lower()) + 1:02d}"
    if not day and (m := re.search(r"\b(20\d\d)\b", text)):
        day = m[1]
    if not asof:
        return "", day
    return (day if len(day) in (0, 10) else f"{day}-99"), ""  # to the end of that month or year


def pick(query: str, days: list[str]) -> list[str]:
    """The days of the decisions that are meant, best first, then the one before for comparison."""
    until, on = _when(query)
    days = sorted({d for d in days if d <= date.today().isoformat() and (not until or d <= until)}, reverse=True)
    if on:
        return [d for d in days if d.startswith(on)][:2]
    if not (until or newest_year(query) or looks_back(query)):
        return []
    return days[1:3] if looks_back(query) or re.search(r"\b(?:previous|prior|preceding|second[- ](?:latest|newest|most recent))\b", query, re.I) else days[:2]


def _day(m: re.Match) -> str:
    month = m["m"] if m["m"].isdigit() else f"{MONTHS.index(m['m'][:3].lower()) + 1:02d}"
    return "-".join([m["y"] if len(m["y"]) == 4 else f"20{m['y']}", month, *([f"{int(m['d']):02d}"] if "d" in m.groupdict() else [])])


def has_list(query: str) -> bool:
    return any(who.search(query) for who, *_ in LISTS)


async def look_up(fetcher, query: str) -> list[Hit]:
    for who, address, kinds in LISTS:
        if who.search(query):
            way, title = next((way, title) for asked, way, title in kinds if re.search(asked, query, re.I))
            year = int((max(_when(query)) or date.today().isoformat())[:4])
            pages = await asyncio.gather(*(fetcher.get(address.format(year=y), timeout=6) for y in ((year, year - 1) if "{year}" in address else (year,))), return_exceptions=True)
            found = {_day(m): m for page in pages if not isinstance(page, BaseException) and page.status == 200 for m in re.finditer(way, page.text())}
            root = re.match(r"https://[^/]+", address)[0]
            named = [d for d, m in found.items() if "v" in m.groupdict() and re.search(rf"(?<![\d.]){re.escape(m['v'].removesuffix('.0'))}(?:\.0)?(?!\.?\d)", query)]  # "Unicode 15.1"
            out = []
            for i, d in enumerate(named[:2] if named and not looks_back(query) else pick(query, list(found))):
                where, called = title.format(v=found[d]["v"]).split(" ", 1) if "{v}" in title else (root + found[d][0], f"{title}, {d}")
                out.append(Hit(where, called, "", d if len(d) == 10 else None, i, sure=f"{called}, {d}, from the publisher's own list" if "{v}" in title else "From the publisher's own list of its decisions",
                               dated=((found[d]["v"], d),) if "{v}" in title else ()))
            return out
    return []
