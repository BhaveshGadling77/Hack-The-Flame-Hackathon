"""Someone who is only described: "the architect who designed the Louvre Pyramid", "the explorer the river is named after".

The article about the thing says who it was, and links to that person's own article, which has the dates."""
import asyncio
import re
from urllib.parse import unquote

from .reference import by_title, look_up as search
from .text import STOP, coverage, words
from .web import Hit

# How a question describes the person, how an article's sentences say it, and what its fact box calls it.
TIES = [
    (r"\bnamesakes?\b|\bnamed (?:for|after|in hono)|\b(?:gave|giving|lent) (?:his|her|their|its) names?\b|\beponym|\borigin of (?:the )?name\b", r"\bnam(?:ed|ing|e|es)\b[^.]{0,40}?\b(?:after|for|in (?:the )?(?:hono(?:u)?r|memory) of)\b|\btakes its name from\b|\bin hono(?:u)?r of\b", r"named (?:after|for|by)|namesake|etymology|eponym", "the person it is named after"),
    (r"\bdesign(?:ed|er|ers)?\b|\barchitects?\b", r"\bdesign(?:ed|s)?\b[^.]{0,60}?\bby\b|\bdesigner\b|\barchitect\b", r"architects?|designers?|designed by|architect\(s\)", "its designer"),
    (r"\bfounde[dr]s?\b|\bestablished by\b", r"\b(?:founded|established|created)\b[^.]{0,60}?\bby\b|\bfounder\b", r"founders?|founded by|founder\(s\)", "its founder"),
    (r"\binvent(?:ed|or|ors)\b", r"\binvented\b[^.]{0,60}?\bby\b|\binventor\b|\binvention of\b", r"inventors?|invented by", "its inventor"),
    (r"\bdiscover(?:ed|er|ers)\b", r"\bdiscovered\b[^.]{0,60}?\bby\b|\bdiscoverer\b", r"discover(?:er|ed by|y)", "its discoverer"),
    (r"\b(?:author|novelist|playwright|writer|wrote|written by)\b", r"\b(?:written|authored)\b[^.]{0,40}?\bby\b|\b(?:novel|play|book|poem|novella|memoir)\b[^.]{0,40}?\bby\b", r"authors?|written by|writers?", "its author"),
    (r"\b(?:painter|painted|artist|sculptor|sculpted)\b", r"\b(?:painted|sculpted|made|created|designed)\b[^.]{0,40}?\bby\b|\b(?:painting|portrait|sculpture|statue|fresco|mural)\b[^.]{0,60}?\bby\b", r"artists?|sculptors?|painters?", "the artist"),
    (r"\bcompose(?:r|d)\b", r"\bcomposed\b[^.]{0,40}?\bby\b|\b(?:opera|symphony|ballet|music|concerto)\b[^.]{0,40}?\bby\b", r"composers?|music by|composed by", "its composer"),
    (r"\bdirect(?:or|ed)\b", r"\bdirected\b[^.]{0,40}?\bby\b", r"directed by|directors?", "its director"),
    (r"\b(?:builder|built by|engineer|engineered)\b", r"\b(?:built|engineered|constructed)\b[^.]{0,60}?\bby\b|\bchief engineer\b", r"builders?|built by|engineers?|structural engineer|contractors?", "its engineer"),
]
BORN = re.compile(r"^\W*Born \||\bborn\b[^.\n]{0,60}\b\d{3,4}\b|\([^()\n]{0,160}?\b\d{3,4}\s*[–—-]\s*(?:c\. )?(?:[^()\n]{0,20}\b)?\d{3,4}[^()\n]{0,20}\)", re.M)
BIRTH = re.compile(r"\bbirth(?:\s?(?:years?|dates?|days?|places?))?\b|\bborn\b|\bbiograph\w*|\bhow old\b", re.I)
PERSON_WORDS = set(words("biography birth year date born when what who person life early history name named namesake original origin design designer architect engineer explorer founder inventor author artist "
                         "astronomer astrophysicist scientist physicist composer director painter sculptor officially gave his her their him whom after for"))


def ties(query: str) -> list[tuple]:
    year = re.search(r"\b(?:years?|when|dates?)\b", query, re.I) and not BIRTH.search(query)  # "year founded" asks for the year, not for the founder
    return [t for t in TIES if re.search(t[0], query, re.I) and not (year and not re.search(r"\bwho\b|namesake|\bnamed (?:for|after)|(?:er|or)s?\b", re.search(t[0], query, re.I)[0], re.I))]


def _named_in(page, tie) -> list[tuple[str, str]]:
    """(address, name) of what the article links to where it says who that was, most direct statement first."""
    links = [(u, t) for u, t in page.links if "wikipedia.org/wiki/" in u and ":" not in u.split("/wiki/")[1] and re.search(r"[A-Z]", t[:1]) and len(t) > 3]
    out = []
    for s in page.slices[:14]:
        for line in s.content.split("\n"):
            label, bar, value = line.partition(" | ")
            if bar and re.fullmatch(tie[2], label.strip(), re.I):
                out += sorted(((0, value.find(t), u, t) for u, t in links if t in value), key=lambda x: x[1])
            for sentence in re.split(r"(?<=[a-z\])\"”]{2}[.!?])\s+(?=[A-Z])", line) if not bar else []:
                if m := re.search(tie[1], sentence, re.I):
                    out += sorted(((1, sentence.find(t, m.end()), u, t) for u, t in links if sentence.find(t, m.end()) >= 0), key=lambda x: x[1])
    return list(dict.fromkeys((u, t) for _, _, u, t in out))


def born(page) -> int:
    """The year of birth, if this article is about a person: its categories say "1917 births", its fact box "Born | April 26, 1917"."""
    for s in reversed(page.slices):
        if m := re.search(r"^\W*(\d{3,4}) births$", s.content, re.M):
            return int(m[1])
    for s in page.slices[:12]:
        if m := re.search(r"^\W*Born \|[^\n]*?\b(\d{3,4})\b", s.content, re.M):
            return int(m[1])
    return 0


async def look_up(fetcher, load, query: str, web=None) -> list[Hit]:
    """The article of the person the question describes, and the article that says who it is."""
    asked = ties(query)
    thing = [w for w in words(query) if w not in PERSON_WORDS and w not in STOP]
    if not asked or not thing:
        return []
    plain = " ".join(w for w in re.findall(r"[\w'-]+", query) if set(words(w)) & set(thing))
    by_name = await by_title(fetcher, query)
    # "the original Brooklyn Bridge designer": the question names the thing, so its own article says who it was. No need to search.
    named_so = next((h for h in by_name if len(n := set(words(h.title.split(" - ")[0]))) > 1 and n <= set(words(query)) and coverage(thing, list(n)) >= 0.5), None)
    if named_so and (found := await _who([named_so], by_name, load, query, asked, thing)):
        return found
    by_words = await search(fetcher, plain, web)
    fits = lambda h: coverage(thing, words(h.title)) + 0.5 * coverage(words(h.title.split(" - ")[0]), thing) - 0.05 * h.rank
    about = sorted({h.url: h for h in [*by_name, *by_words]}.values(), key=lambda h: -fits(h))[:4]
    if by_words and by_words[0].url not in {h.url for h in about[:3]}:  # "longest river in British Columbia" never says "Fraser" itself
        about = [about[0], by_words[0], *about[1:3]]
    return await _who(about, by_name, load, query, asked, thing)


async def _who(about: list[Hit], by_name: list[Hit], load, query: str, asked: list, thing: list[str]) -> list[Hit]:
    pages = await asyncio.gather(*(load(h.url) for h in about), return_exceptions=True)
    ready = []
    for h, p in zip(about, pages):
        if isinstance(p, BaseException) or p.status != 200:
            continue
        name = words(p.title.split(" - ")[0])
        fit = coverage(thing, name + words(" ".join(s.content for s in p.slices[:4])[:4000])) + 0.5 * coverage(name, thing) + 0.3 * coverage(thing, name)
        fit += 0.6 * (h in by_name and set(words(h.title.split(" - ")[0])) == set(thing))  # the very name asked about, even if the article is called something longer
        if fit >= 0.75:
            ready.append((fit, h, p))
    named = []  # (article, page, how they are tied, address, name, article's title)
    for _, h, page in sorted(ready, key=lambda r: -r[0])[:3]:
        for tie in asked:
            for address, name in _named_in(page, tie)[:6]:
                title = unquote(address.split("/wiki/")[1]).split("#")[0].split("?")[0].replace("_", " ")
                if "redlink=1" not in address:
                    named.append((h, page, tie, address.split("#")[0], name, title))
    tried = list(dict.fromkeys(n[3] for n in named))[:4]
    reading = {a: asyncio.ensure_future(load(a)) for a in tried}
    for h, page, tie, address, name, title in named:  # the most direct statement first, without waiting for the others
        if address not in reading:
            continue
        await asyncio.wait([reading[address]])
        found = None if reading[address].cancelled() or reading[address].exception() else reading[address].result()
        if found and born(found):
            for t in reading.values():
                t.add_done_callback(lambda t: t.cancelled() or t.exception())
            thing_name = page.title.split(" - ")[0]
            who = re.sub(r"\s*\([^)]*\)", "", title)
            if BIRTH.search(query):  # the life of the person, and not once more the page about the thing
                return [Hit(address, found.title, "", None, 0, who=who, sure=f"The article on {thing_name} names {name} as {tie[3]}")]
            return [Hit(h.url, page.title, "", None, 0, who=who, sure=f"Says who {re.sub('^(?:its|the) ', 'the ', tie[3])} is: {name}")]
    return []
