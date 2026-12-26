"""General knowledge: established encyclopedias, looked up by subject, and the pages that should not be mistaken for them."""
import asyncio
import json
import re
import time
from urllib.parse import quote

from .text import STOP, squash, words
from .web import Hit

ENCYCLOPEDIA = re.compile(r"(?:^|\.)(?:wikipedia\.org|britannica\.com)$")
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
    return list(dict.fromkeys(names + phrases))[:8]


def phrases(query: str) -> list[str]:
    """Runs of the question's own words that could be an article's title, longest first: "2010 United States census"."""
    w, out = re.findall(r"[^\s,;:()\"“”?!]+", query), []
    for n in range(7, 1, -1):
        for run in (w[i:i + n] for i in range(len(w) - n + 1)):
            if any(c[:1].isupper() for c in run) and run[0].lower() not in STOP and run[-1].lower() not in STOP and any(re.fullmatch(r"(?:1[5-9]|20)\d\d", c) for c in run):
                out.append(" ".join(run))
    return out


def article(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()',!:")


THERE: dict[str, bool] = {}  # titles already asked about


async def by_title(fetcher, query: str) -> list[Hit]:
    """The articles that carry the very names in the question. Searching for "population of Wyoming" finds its towns first.

    Asks for each address itself. Wikipedia's API would take them all at once, but allows a client without a contact address 10 requests a minute."""
    asked = list(dict.fromkeys(phrases(query)[:8] + subjects(query)))[:14]

    async def exists(title: str) -> bool:
        if title not in THERE:
            try:
                THERE[title] = (await fetcher.request("HEAD", article(title), None, timeout=3)).status == 200
            except Exception:
                return False
        return THERE[title]
    there = await asyncio.gather(*map(exists, asked))
    q = set(words(query))
    found = sorted((t for t, ok in zip(asked, there) if ok), key=lambda t: -len(set(words(t)) & q))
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
