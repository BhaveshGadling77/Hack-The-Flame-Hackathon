"""Which of several pages of one site applies now: the newest edition, the last notice that has taken effect, a correction instead of what it corrects."""
import re
from datetime import date

from .guard import sentences
from .text import coverage, find_date, words
from .versions import SEGMENT, asked

_DAY = r"(?:\d{1,2}(?:st|nd|rd|th)? [A-Z][a-z]{2,8},? \d{4}|[A-Z][a-z]{2,8}\.? \d{1,2},? \d{4}|\d{4}-\d\d-\d\d)"
STARTS = re.compile(rf"\b(?:from|since|as of|effective(?: (?:from|on|as of))?|tak(?:es?|ing) effect(?: (?:on|from))?|start(?:s|ing)?(?: (?:on|from))?|begin(?:s|ning)?(?: (?:on|from))?|valid from|in force (?:from|since)|comes? into (?:force|effect)(?: on)?)"
                    rf"[:\s]+(?:the )?(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,? )?({_DAY})", re.I)
CHANGING = re.compile(r"\d|\b(?:jan|febr)uary\b|\b(?:march|april|may|june|july|august|september|october|november|december|from|until|now|new|will)\b", re.I)


def of_the_day(query: str) -> str:
    """The day the question is about: the one it names, the end of the year it names, or today."""
    today = date.today().isoformat()
    if day := find_date(query):
        return day
    years = [y for y in re.findall(r"\b(20\d\d)\b", query)]
    return min(today, f"{max(years)}-12-31") if years else today


def statement(q: list[str], body: str) -> tuple[str, int]:
    """The sentence with a number in it that comes closest to the question, and how many others say the same with other numbers."""
    said = [x.strip() for line in body[:20_000].split("\n") for x in sentences(line) if re.search(r"\d", x) and len(x) < 400]
    if not said:
        return "", 0
    best = max(said, key=lambda x: (coverage(q, words(x)), -len(x)))
    if coverage(q, words(best)) < 0.4:
        return "", 0
    return best, len({x for x in said if x != best and alike(x, best)})


def _lasting(text: str) -> list[str]:
    """Its words without numbers and days."""
    return words(CHANGING.sub(" ", re.sub(r"\S*\d\S*", " ", text)))


def alike(a: str, b: str) -> bool:
    """The same sentence with other numbers: "The fee is 41 euros a week", "From July the fee is 46 euros a week"."""
    x, y = set(_lasting(a)), set(_lasting(b))
    return min(len(x), len(y)) >= 2 and len(x & y) >= 0.6 * min(len(x), len(y)) and len(x & y) >= 0.4 * max(len(x), len(y))


def _figures(text: str) -> set[str]:
    """The numbers it gives. Its days count only when it gives nothing else: "The pond opens on 3 May 2026"."""
    return set(re.findall(r"\d(?:[\d.,:]*\d)?", re.sub(_DAY, " ", text))) or set(re.findall(_DAY, text))


def begins(statement_: str, body: str) -> str:
    """The day from which this statement holds, if the page says so."""
    found = STARTS.search(statement_) or STARTS.search(body[:3000])
    return (find_date(found[1]) or "") if found else ""


MANUAL = re.compile(r"(?:^|[/.])(?:docs?|documentation|manuals?|refman|reference|guides?|handbook|help|api|sdk)(?=[/.])", re.I)


def _place(url: str) -> tuple[str, tuple]:
    """The address without its version, and the version: docs.pond.org/3.0/limits. In /rooms/12/price or /notices/3 the number is something else."""
    path = re.sub(r"^https?://", "", url).rstrip("/") + "/"
    m = SEGMENT.search(path)
    if not m or not m[2][:1].isdigit() or not (m[1] or "." in m[2] or MANUAL.search(path) and path[m.end():].strip("/")):
        return path, ()
    return path[: m.start()] + "*" + path[m.end():], tuple(map(int, m[2].split(".")))


def replaced(query: str, pages: list[tuple[str, str, str, str]]) -> dict[int, tuple[int, str]]:
    """Of pages (address, title, date, text): which is out of date or not in force yet -> (the one that applies, why)."""
    q, day, out = words(query), of_the_day(query), {}
    places = [_place(u) for u, *_ in pages]
    if not asked(query):
        for i, (place, version) in enumerate(places):  # the same page in the manual of an older version
            newer = [j for j, (p, v) in enumerate(places) if p == place and v > version > ()]
            if newer:
                j = max(newer, key=lambda j: places[j][1])
                out[i] = (j, f"for version {'.'.join(map(str, version))}; there is one for version {'.'.join(map(str, places[j][1]))}")
    said = [statement(q, text) for *_, text in pages]
    since = [begins(s, text) or when or "" for (s, _), (_, _, when, text) in zip(said, pages)]
    single = [i for i, (s, others) in enumerate(said) if s and not others and pages[i][2] and i not in out]
    fits = lambda i: coverage(_lasting(query), words(said[i][0]))
    site = lambda i: re.sub(r"^https?://([^/]+).*", r"\1", pages[i][0])
    for i in single:
        same = [j for j in single if j != i and site(j) == site(i) and alike(said[i][0], said[j][0])]
        if not same:
            continue
        group = [i, *same]
        now = [j for j in group if since[j] <= day and pages[j][2] <= max(day, date.today().isoformat())]
        if not now:
            continue
        best = max(now, key=lambda j: (since[j], pages[j][2]))
        if best != i and _figures(said[i][0]) - _figures(said[best][0]) and fits(best) > fits(i) - 0.1:  # "1,000 writes a day" does not replace "100,000 requests a day" when requests are asked for
            out[i] = (best, f"only holds from {since[i]}" if since[i] > day else f"older: the one of {pages[best][2]} holds now")
    return out
