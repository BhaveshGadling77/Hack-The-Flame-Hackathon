"""Published standards: an RFC or a Python enhancement proposal is one official document, so go straight to it instead of to articles about it."""
import asyncio
import json
import math
import re

from .text import STOP, coverage, words
from .web import Hit

RFC = re.compile(r"\bRFC[\s-]?0*([1-9]\d{0,4})\b", re.I)
PEP = re.compile(r"\bPEP[\s-]?0*(\d{1,4})\b", re.I)
PROPOSAL = re.compile(r"\bPEPs?\b|\benhancement proposals?\b|\bpython\b.*\bproposals?\b|\bproposals?\b.*\bpython\b|\baccepted python\b", re.I)
INDEX = "https://peps.python.org/api/peps.json"
PLAIN = STOP | set(words("python pep proposal enhancement accepted official version table list module modules new add adding support"))
index: dict[str, dict] = {}


def _official(number: str, title: str = "", rank: int = 0) -> Hit:
    return Hit(f"https://peps.python.org/pep-{int(number):04d}/", f"PEP {int(number)} – {title}" if title else f"PEP {int(number)}", "", None, rank, sure=f"The official text of PEP {int(number)}")


async def look_up(fetcher, load, query: str, seen=None) -> list[Hit]:
    if numbers := list(dict.fromkeys(RFC.findall(query))):
        return [Hit(f"https://www.rfc-editor.org/rfc/rfc{n}.html", f"RFC {n}", "", None, i, sure=f"The official text of RFC {n}, at its publisher") for i, n in enumerate(numbers[:3])]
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
