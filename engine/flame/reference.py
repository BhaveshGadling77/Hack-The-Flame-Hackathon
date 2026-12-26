"""General knowledge: established encyclopedias, looked up by subject, and the pages that should not be mistaken for them."""
import json
import re
from urllib.parse import quote

from .text import squash, words
from .web import Hit

ENCYCLOPEDIA = re.compile(r"(?:^|\.)(?:wikipedia\.org|britannica\.com)$")
CHATTER = re.compile(r"(?:^|\.)(?:facebook|instagram|tiktok|pinterest|quora|threads|twitter|x|answers|brainly|chegg|coursehero|studocu|scribd)\.(?:com|net|in)$")
COPIES_WIKIPEDIA = re.compile(r"(?:^|\.)(?:wikimili|wikiwand|alchetron|infogalactic|everybodywiki|dbpedia|wiki2|wikizero|kiddle)\.\w+$")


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
