"""General knowledge: established encyclopedias, looked up by subject, and the pages that should not be mistaken for them."""
import asyncio
import json
import re
import time
from urllib.parse import quote

from .text import STOP, squash, words
from .web import Hit, article_address

ENCYCLOPEDIA = re.compile(r"(?:^|\.)(?:wikipedia\.org|britannica\.com|thecanadianencyclopedia\.ca|biographi\.ca|encyclopedia\.com|nobelprize\.org)$")
CHATTER = re.compile(r"(?:^|\.)(?:facebook|instagram|tiktok|pinterest|quora|threads|twitter|x|answers|brainly|chegg|coursehero|studocu|scribd)\.(?:com|net|in)$")
COPIES_WIKIPEDIA = re.compile(r"(?:^|\.)(?:wikimili|wikiwand|alchetron|infogalactic|everybodywiki|dbpedia|wiki2|wikizero|kiddle)\.\w+$")


def subjects(query: str) -> list[str]:
    """What the question may be about, as article titles: its names ("Berlin Wall"), or the phrases between its small words."""
    small = STOP | {"year", "number", "name", "first", "many", "much", "long", "old", "date", "total", "whole", "vs"}
    runs, run = [], []
    for w in re.findall(r"[^\s,;:()\"“”?!]+", re.sub(r"['’]s\b", "", query)):
        if w.lower() in small or re.fullmatch(r"[\d.,-]+", w):
            runs.append(run)
            run = []
        else:
            run.append(w)
    runs.append(run)
    names = [" ".join(m) for r in runs for m in [[w for w in r if w[:1].isupper()]] if m]
    phrases = [" ".join(r) for r in runs if 0 < len(r) <= 4]
    return list(dict.fromkeys(_names(query) + names + phrases))[:20]


INSIDE = r"(?:of|the|and|for|in|on|at|with|a|an|to|from|as|de|del|della|di|da|la|le|les|du|des|van|von|der|den|el|al|y)"


def _names(query: str) -> list[str]:
    """Names of more than one word, longest first: "Eiffel Tower Paris", "Eiffel Tower", "Statue of Liberty", "Musée d'Orsay"."""
    out = []
    cap = r"(?:[dl]['’])?[A-ZÀ-Þ][\w'’.-]*"
    said = re.sub(r"['’]s\b", "", query)
    for span in [x for text in dict.fromkeys((query, said)) for x in re.findall(rf"{cap}(?:\s+(?:{INSIDE}\s+){{0,2}}{cap})+", text)]:  # "St Paul's Cathedral", but also "Brooklyn Bridge's"
        w = span.split()
        for n in range(min(len(w), 7), 1, -1):
            for i in range(len(w) - n + 1):
                if not re.fullmatch(INSIDE, w[i]) and not re.fullmatch(INSIDE, w[i + n - 1]):
                    out.append(" ".join(w[i:i + n]).replace("’", "'"))
    return list(dict.fromkeys(out))[:14]


FILLER = {"overall", "final", "full", "complete", "entire", "official", "all"}
YEAR = re.compile(r"(?:1[5-9]|20)\d\d")


def phrases(query: str) -> list[str]:
    """Runs of the question's own words that could be an article's title, likeliest first: "2010 United States census".

    Titles start with the year and leave things out: "2000 Sydney Summer Olympics overall medal table" is filed as "2000 Summer Olympics medal table"."""
    said = re.findall(r"[^\s,;:()\"“”?!]+", query)
    first, later = [], []
    for w in ([x for x in said if x.lower() not in FILLER], said):
        for n in range(7, 1, -1):
            for run in (w[i:i + n] for i in range(len(w) - n + 1)):
                if any(c[:1].isupper() for c in run) and run[0].lower() not in STOP and run[-1].lower() not in STOP and any(YEAR.fullmatch(c) for c in run):
                    (first if YEAR.fullmatch(run[0]) else later).append(run)
    fewer = [run[:j] + run[j + 1:] for run in first if len(run) > 3 for j in range(1, len(run) - 1) if run[j][:1].isupper() and not run[-1][:1].isupper()]
    unique = lambda runs: list(dict.fromkeys(" ".join(r) for r in runs))
    return list(dict.fromkeys(unique(first)[:9] + unique(fewer)[:7] + unique(later)[:3]))


def article(title: str) -> str:
    return article_address("en.wikipedia.org", title)


THERE: dict[str, bool] = {}  # titles already asked about


async def is_article(fetcher, title: str) -> bool:
    if title not in THERE:
        try:
            status = (await fetcher.request("HEAD", article(title), None, timeout=3)).status
        except Exception:
            return False
        if status not in (200, 404):  # busy is not the same as missing, so don't remember it
            return False
        THERE[title] = status == 200
    return THERE[title]


async def by_title(fetcher, query: str) -> list[Hit]:
    """The articles that carry the very names in the question. Searching for "population of Wyoming" finds its towns first.

    Asks for each address itself. Wikipedia's API would take them all at once, but allows a client without a contact address 10 requests a minute."""
    asked = list(dict.fromkeys(phrases(query) + subjects(query)))[:30]
    there = await asyncio.gather(*(is_article(fetcher, t) for t in asked))
    q = set(words(query))
    found = sorted((t for t, ok in zip(asked, there) if ok), key=lambda t: -len(set(words(t)) & q))
    found = [t for t in found if " " in t or not any(f" {t} " in f" {o} " for o in found if o != t)]  # "Eiffel Tower", and not also "Tower"
    return [Hit(article(t), f"{t} - Wikipedia", "", None, 2 + n) for n, t in enumerate(found[:4])]


class Allowance:
    """No more requests in a minute than a service allows. What does not fit is skipped, not queued: an answer is due in seconds."""

    def __init__(self, count: int):
        self.count, self.used = count, []

    def take(self) -> bool:
        now = time.monotonic()
        self.used = [t for t in self.used if now - t < 61]
        if len(self.used) >= self.count:
            return False
        self.used.append(now)
        return True


API = Allowance(9)


async def look_up(fetcher, query: str, web=None) -> list[Hit]:
    """Articles about what the question describes, even when web results are full of pages about its name."""
    if web and (hits := await web.within("en.wikipedia.org", query)):
        return [Hit(re.sub(r"/\?title=", "/wiki/", h.url), h.title or "", h.snippet, None, n + 1) for n, h in enumerate(hits[:4])]
    if not API.take():
        return []
    try:
        reply = await fetcher.get(f"https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=3&srsearch={quote(query[:280])}", timeout=6)
        found = json.loads(reply.text())["query"]["search"]
    except Exception:
        return []  # the web search is still running
    asked, out = set(words(query)), []
    for n, row in enumerate(found):
        snippet = squash(re.sub(r"<[^>]+>", "", row.get("snippet", "")).replace("&quot;", '"'))
        if asked & set(words(f"{row['title']} {snippet}")):
            out.append(Hit(article(row["title"]), f"{row['title']} - Wikipedia", snippet, None, n + 1))
    return out
