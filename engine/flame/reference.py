"""General knowledge: established encyclopedias, looked up by subject, and the pages that should not be mistaken for them."""
import json
import re
from urllib.parse import quote

from .text import STOP, squash, words
from .web import Hit

ENCYCLOPEDIA = re.compile(r"(?:^|\.)(?:wikipedia\.org|britannica\.com)$")
CHATTER = re.compile(r"(?:^|\.)(?:facebook|instagram|tiktok|pinterest|quora|threads|twitter|x|answers|brainly|chegg|coursehero|studocu|scribd)\.(?:com|net|in)$")
COPIES_WIKIPEDIA = re.compile(r"(?:^|\.)(?:wikimili|wikiwand|alchetron|infogalactic|everybodywiki|dbpedia|wiki2|wikizero|kiddle)\.\w+$")


WIKI = "https://en.wikipedia.org/w/api.php?format=json&action=query"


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


async def by_title(fetcher, query: str) -> list[Hit]:
    """The articles that carry the very names in the question. Searching for "population of Wyoming" finds its towns first."""
    asked = subjects(query)
    if not asked:
        return []
    try:
        reply = await fetcher.get(f"{WIKI}&redirects=1&prop=pageprops&ppprop=disambiguation&titles={quote('|'.join(asked))}", timeout=6)
        pages = json.loads(reply.text())["query"]["pages"].values()
    except Exception:
        return []
    q = set(words(query))
    found = [p["title"] for p in pages if "missing" not in p and "invalid" not in p and "pageprops" not in p]
    found.sort(key=lambda t: -len(set(words(t)) & q))
    return [Hit("https://en.wikipedia.org/wiki/" + quote(t.replace(" ", "_"), safe="()',!:"), f"{t} - Wikipedia", "", None, 2 + n) for n, t in enumerate(found[:3])]


async def look_up(fetcher, query: str) -> list[Hit]:
    """Wikipedia's own search. It finds the article about a thing even when web results are full of pages about its name."""
    try:
        reply = await fetcher.get(f"https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=3&srsearch={quote(query[:280])}", timeout=6)
        found = json.loads(reply.text())["query"]["search"]
    except Exception:
        return []  # the web search is still running
    asked, out = set(words(query)), []
    for n, row in enumerate(found):
        snippet = squash(re.sub(r"<[^>]+>", "", row.get("snippet", "")).replace("&quot;", '"'))
        if asked & set(words(f"{row['title']} {snippet}")):
            out.append(Hit("https://en.wikipedia.org/wiki/" + quote(row["title"].replace(" ", "_"), safe="()',!:"), f"{row['title']} - Wikipedia", snippet, None, n + 1))
    return out
