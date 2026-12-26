"""Someone who is only described: "the architect who designed the Louvre Pyramid", "the explorer the river is named after".

The article about the thing says who it was, and links to that person's own article, which has the dates."""
import asyncio
import re
from urllib.parse import unquote

from .reference import article, by_title, is_article, look_up as search
from .guard import sentences
from .text import STOP, coverage, words
from .web import Hit

# How a question describes the person, how an article's sentences say it, and what its fact box calls it.
TIES = [
    (r"\bnamesakes?\b|\bnamed (?:for|after|in hono)|\b(?:gave|giving|lent) (?:his|her|their|its) names?\b|\beponym|\borigin of (?:the )?name\b", r"\b(?:re)?nam(?:ed|ing|e|es)\b[^.]{0,40}?\b(?:after|for|in (?:the )?(?:hono(?:u)?r|memory) of)\b|\btakes its name from\b|\b(?:called|christened|known as|referred to as)\b[^.]{0,60}?\bafter\b|\bin hono(?:u)?r of\b", r"named (?:after|for|by)|namesake|etymology|eponym", "the person it is named after"),
    (r"\bdesign(?:ed|er|ers)?\b|\barchitects?\b", r"\bdesign(?:ed|s)?\b[^.]{0,60}?\bby\b|\bdesigner\b|\barchitect\b", r"architects?|designers?|designed by|architect\(s\)", "its designer"),
    (r"\bfounde[dr]s?\b|\bestablished by\b", r"\b(?:founded|established|created)\b[^.]{0,60}?\bby\b|\bfounder\b", r"founders?|founded by|founder\(s\)", "its founder"),
    (r"\binvent(?:ed|or|ors)\b", r"\binvented\b[^.]{0,60}?\bby\b|\binventor\b|\binvention of\b", r"inventors?|invented by", "its inventor"),
    (r"\bdiscover(?:ed|er|ers)\b", r"\bdiscovered\b[^.]{0,60}?\bby\b|\bdiscoverer\b", r"discover(?:er|ed by|y)", "its discoverer"),
    (r"\b(?:author|novelist|playwright|writer|wrote|written by)\b", r"\b(?:written|authored)\b[^.]{0,40}?\bby\b|\b(?:novel|play|book|poem|novella|memoir)\b[^.]{0,40}?\bby\b", r"authors?|written by|writers?", "its author"),
    (r"\b(?:painter|painted|artist|sculptor|sculpted)\b", r"\b(?:painted|sculpted|made|created|designed)\b[^.]{0,40}?\bby\b|\b(?:painting|portrait|sculpture|statue|fresco|mural)\b[^.]{0,60}?\bby\b", r"artists?|sculptors?|painters?", "the artist"),
    (r"\bcompose(?:r|d)\b", r"\bcomposed\b[^.]{0,40}?\bby\b|\b(?:opera|symphony|ballet|music|concerto)\b[^.]{0,40}?\bby\b", r"composers?|music by|composed by", "its composer"),
    (r"\bdirect(?:or|ed)\b", r"\bdirected\b[^.]{0,40}?\bby\b", r"directed by|directors?", "its director"),
    (r"\bchief engineer\b", r"\bchief engineer\b", r"chief engineers?", "its chief engineer"),
    (r"\b(?:builder|built by|engineer|engineered)\b", r"\b(?:built|engineered|constructed)\b[^.]{0,60}?\bby\b|\bchief engineer\b", r"builders?|built by|engineers?|structural engineer|contractors?", "its engineer"),
]
BORN = re.compile(r"^\W*Born \||\bborn\b[^.\n]{0,60}\b\d{3,4}\b|\([^()\n]{0,160}?\b\d{3,4}\s*[–—-]\s*(?:c\. )?(?:[^()\n]{0,20}\b)?\d{3,4}[^()\n]{0,20}\)", re.M)
BIRTH = re.compile(r"\bbirth(?:\s?(?:years?|dates?|days?|places?))?\b|\bborn\b|\bbiograph\w*|\bhow old\b", re.I)
PERSON_WORDS = set(words("biography birth year date born when what who person life early history name named namesake original origin design designer architect engineer explorer founder inventor author artist "
                         "astronomer astrophysicist scientist physicist composer director painter sculptor surveyor mathematician navigator president administrator benefactor "
                         "officially gave his her their him whom after for"))


MOST = re.compile(r"\b(?:long|high|larg|bigg|tall|old|deep|small|fast|busi|wid|great|earli|short|heavi|low|young)est\b", re.I)
SAME_MOST = ({"largest", "biggest", "greatest"}, {"highest", "tallest"}, {"oldest", "earliest"})


def names_person(who: str, text: str) -> bool:
    """ "John A. Roebling" is "John Augustus Roebling", but not "Emily Warren Roebling"."""
    name = [w for w in re.findall(r"[^\W\d_]+", who.lower()) if w not in ("jr", "sr", "ii", "iii", "sir", "dr")]
    said = re.findall(r"[^\W\d_]+", text.lower())
    if not name or name[-1] not in said:
        return False
    return len(name) == 1 or (name[0] in said if len(name[0]) > 1 else any(w.startswith(name[0]) for w in said if w != name[-1]))


def ties(query: str) -> list[tuple]:
    year = re.search(r"\b(?:years?|when|dates?)\b", query, re.I) and not BIRTH.search(query)  # "year founded" asks for the year, not for the founder
    return [t for t in TIES if re.search(t[0], query, re.I) and not (year and not re.search(r"\bwho\b|namesake|\bnamed (?:for|after)|(?:er|or)s?\b", re.search(t[0], query, re.I)[0], re.I))]


# The same said the other way round: "In 1920, Daniel Drake designed the statue".
DID = {"its designer": "designed", "its founder": "founded|established|endowed", "its inventor": "invented|patented", "its discoverer": "discovered|identified", "its author": "wrote|authored", "the artist": "designed|sculpted|painted|created|carved|modell?ed",
       "its composer": "composed|wrote", "its director": "directed", "its engineer": "engineered|designed|built"}
AS = r"(?:\^\[\d+\])*,?(?: who)? (?:was|is|served as|acted as|worked as|became|as)(?: (?:the|its|an?))?(?: \w+){0,2} ?$"


PAID = re.compile(r"\b(?:commissioned|funded|financed|donated|paid|ordered|sponsored|inspired|influenced|owned|acquired|bought|unveiled|opened)\b", re.I)  # "a statue commissioned by", which is not who made it


def _named_in(page, tie, query: str = "") -> list[tuple[float, str, str]]:
    """(how indirect, address, name) of what the article links to where it says who that was, most direct statement first: the fact box, then "designed by", and last what only sounds like it."""
    title = set(words(page.title.split(" - ")[0]))
    asked = [w for w in words(query) if w not in PERSON_WORDS and w not in STOP]
    beyond = set(asked) - title  # "the Lincoln Memorial statue": in that article, the sentence on the statue
    after, did = "named after" in tie[3], DID.get(tie[3])
    links = [(u, t) for u, t in page.links if "wikipedia.org/wiki/" in u and ":" not in u.split("/wiki/")[1] and re.search(r"[A-Z]", t[:1]) and len(t) > 3]
    out = []  # (how indirect, place in the sentence, address, name)
    for si, s in enumerate(page.slices[:14]):
        for line in s.content.split("\n"):
            label, bar, value = line.partition(" | ")
            if bar and re.fullmatch(tie[2], label.strip(), re.I):
                out += sorted(((0, value.find(t), u, t) for u, t in links if t in value), key=lambda x: x[1])
                continue
            for sentence in re.split(r"(?<=[a-z\])\"”]{2}[.!?])\s+(?=[A-Z])", line) if not bar else []:
                far = 0.1 * si + 0.4 * bool(beyond and not beyond & set(words(sentence)))
                if did:
                    out += [(1 + far, 0, u, t) for u, t in links if t in sentence and re.search(re.escape(t) + rf"(?:\^\[\d+\])*,? (?:had |also |who |then |later )?(?:{did})\b", sentence)]
                if m := re.search(tie[1], sentence, re.I):
                    clear = re.search(r"\b(?:by|after|for|of|from)$", m[0], re.I) and not PAID.search(m[0]) or re.match(r"(?:\^\[\d+\])*,? (?:was|is|were|are)\b", sentence[m.end():])  # "a jury with the architect Arata Isozaki" says something else
                    if not m[0].lower().endswith("by"):  # "Joseph Strauss served as chief engineer, with Leon Moisseiff", but not "The hall in Paris was designed by"
                        out += [(0.5 + far, 0, u, t) for u, t in links if re.search(re.escape(t) + AS, sentence[:m.start()])]
                    if after and (said := re.match(r"\s*(?:the |his |her |its )?((?:[A-ZÀ-Þ][\w.'’-]*[ ,]?){1,4})", sentence[m.end():])):  # "in honor of Magellan": his full name, and the link, stand elsewhere
                        out += [(1 + far, 0, u, t) for u, t in links if FULL_NAME.fullmatch(t) and words(t)[-1:] == words(said[1])[-1:] and not set(words(t)) <= title]
                    out += sorted((((1 if clear else 2) + far, sentence.find(t, m.end()), u, t) for u, t in links if sentence.find(t, m.end()) >= 0), key=lambda x: x[1])
                elif after and (m := re.search(r",? (?:for|after) whom\b[^.]{0,60}\bnamed\b", sentence)):  # "Elihu Yale, for whom the university was named"
                    out += [(1 + far, 0, u, t) for u, t in links if sentence[:m.start()].endswith(t)]
            if after and not bar:  # nothing says so, but the "Fields Medal" speaks of a John Charles Fields
                out += [(3 + 0.1 * si, 0, u, t) for u, t in links if t in line and FULL_NAME.fullmatch(t) and set(words(t)[-1:]) & title and not set(words(t)) <= title]
    if not after:  # "designed by whom together with Renzo Piano"
        out = [(how + 5 * (set(words(t)) <= set(asked)), at, u, t) for how, at, u, t in out]
    best = {}
    for how, _, u, t in sorted(out, key=lambda o: o[0]):
        best.setdefault((u, t), how)
    return [(how, u, t) for (u, t), how in best.items()]


def _partners(page, firm: str) -> list[tuple[str, str]]:
    """(address, name) of people the article ties to a firm: "William F. Lamb, of the architectural firm Shreve, Lamb and Harmon". It may say so far down."""
    plain = lambda s: " ".join(re.sub(r"[,&+]|\band\b", " ", s).lower().split())
    short = "".join(re.findall(r"\b[A-Z]", firm))  # "OMA"
    names_firm = lambda s: plain(firm) in plain(s) or len(short) > 2 and bool(re.search(rf"\b{short}\b", s))
    links = list(dict.fromkeys((u, t) for u, t in page.links if "wikipedia.org/wiki/" in u and ":" not in u.split("/wiki/")[1] and FULL_NAME.fullmatch(t)))
    out = []
    for s in page.slices:
        for x in re.split(r"(?<=[a-z\])\"”]{2}[.!?])\s+(?=[A-Z])|\n", s.content) if names_firm(s.content) else []:
            if not names_firm(x):
                continue
            for u, t in links:
                if t in x and t != firm:
                    own = words(t)[-1:] and words(t)[-1] in words(firm)
                    of = re.search(re.escape(t) + r"(?:\^\[\d+\])*,? (?:\w+ ){0,3}?(?:of|from|at|with)\b", x)
                    out += [(2 - bool(own) - bool(of), u, t)] if own or of else []
    return list(dict.fromkeys((u, t) for _, u, t in sorted(out, key=lambda o: o[0])))


def born(page) -> int:
    """The year of birth, if this article is about a person: its categories say "1917 births", its fact box "Born | April 26, 1917"."""
    for s in reversed(page.slices):
        if m := re.search(r"^\W*(\d{3,4}) births$", s.content, re.M):
            return int(m[1])
    for s in page.slices[:12]:
        if m := re.search(r"^\W*Born \|[^\n]*?\b(\d{3,4})\b", s.content, re.M):
            return int(m[1])
    return 0


def _called(query: str, hits: list[Hit]) -> list[str]:
    """What the thing described is called, read off search results: "longest river entirely within British Columbia" -> "Fraser River"."""
    asked = {w for w in words(query) if w not in PERSON_WORDS and w not in STOP}
    kinds = {w for w in re.findall(r"\b[a-z][a-z'-]{3,}\b", query) if set(words(w)) & asked}
    kinds |= {"mount"} if "mountain" in kinds else set()  # "Mount Everest"
    score: dict[str, float] = {}
    for h in hits[:20]:
        for said in {s for part in (h.title, h.snippet) for s in re.split(r"(?<=[a-z\])\"”]{2}[.!?])\s+|\s[|–—:-]+\s|: |\n|\.\.\.", part)}:
            for kind in kinds:
                noun = re.escape(kind.capitalize())
                for m in re.finditer(rf"\b((?:[A-ZÀ-Þ][\w'’-]+ ){{1,3}}{noun}|{noun} (?:[A-ZÀ-Þ][\w'’-]+\b ?){{1,2}})(?!\w)", said):
                    name = re.sub(r"^(?:(?:The|A|An|In|On|At|Of|To|From|Our|This|That|Why|How|What|When|Where|Who|About|Discover|Explore|And|But|Its?|Is) )+", "", m[1].strip())
                    if len(name.split()) > 1:
                        score[name] = score.get(name, 0) + 0.2 + coverage(list(asked), words(said)) ** 2
    return sorted(score, key=lambda n: -score[n])[:5]


def _most(text: str) -> set[str]:
    said = {m.lower() for m in MOST.findall(text)}
    return said.union(*(same for same in SAME_MOST if same & said))


async def _by_results(fetcher, query: str, seen) -> list[Hit]:
    hits = await seen() if seen else []
    names = _called(query, hits)
    there = await asyncio.gather(*(is_article(fetcher, n) for n in names))
    return [Hit(article(n), f"{n} - Wikipedia", "", None, i) for i, n in enumerate([n for n, ok in zip(names, there) if ok][:2])]


def _titles(query: str) -> list[str]:
    """What the article on the thing may be called: "volt (unit)" and "volt" for "the unit volt", "Magellan Strait" for "the Magellan strait", "telephone"."""
    runs, run = [], []
    for w in [*re.findall(r"[\w'’.-]+", query), "the"]:
        if w.lower() in STOP or set(words(w)) <= PERSON_WORDS:
            runs += [run] if run else []
            run = []
        else:
            run.append(w)
    if len(runs) != 1 or len(runs[0]) > 5:  # more than a name: a description
        return []
    run = runs[0]
    rest = " ".join(run[1:])
    return list(dict.fromkeys(([f"{rest} ({run[0]})", rest] if rest and run[0].islower() else []) + [" ".join(run), " ".join(w[:1].upper() + w[1:] for w in run)]))


async def look_up(fetcher, load, query: str, web=None, seen=None) -> list[Hit]:
    """The article of the person the question describes, and the article that says who it is."""
    asked = ties(query)
    thing = [w for w in words(query) if w not in PERSON_WORDS and w not in STOP]
    if not asked or not thing:
        return []
    plain = " ".join(w for w in re.findall(r"[\w'-]+", query) if set(words(w)) & set(thing))
    titles = _titles(query)
    by_name, *there = await asyncio.gather(by_title(fetcher, query), *(is_article(fetcher, t) for t in titles))
    by_name = [h for h in by_name if not set(words(h.title.split(" - ")[0])) <= PERSON_WORDS]  # "architect" is an article too
    known = {h.url for h in by_name}
    exact = [Hit(article(t), f"{t} - Wikipedia", "", None, 1) for t, ok in zip(titles, there) if ok]
    by_name = exact[:1] + [h for h in by_name if h.url != exact[0].url] if exact and (exact[0].url not in known or exact[0].title.count(" ") == 2) else by_name
    # "the original Brooklyn Bridge designer": the question names the thing, so its own article says who it was. No need to search.
    named_so = exact[0] if exact else next((h for h in by_name if len(n := set(words(h.title.split(" - ")[0]))) > 1 and n <= set(words(query)) and coverage(thing, list(n)) >= 0.5), None)
    if named_so and (found := await _who([named_so], by_name, load, query, asked, thing, within=True)):
        return found
    name = named_so.title.split(" - ")[0] if named_so else ""
    namesake = lambda h: name and re.match(re.escape(name) + r"(?: \(|, )", h.title) and not coverage(words(h.title[len(name):].split(" - ")[0]), words(query))  # one in Spokane
    wider = asyncio.ensure_future(search(fetcher, plain, web))
    by_results = await _by_results(fetcher, query, seen)
    # "The Fraser River is the longest river within British Columbia": an article that opens with the description is the one. Don't wait for a second search.
    if by_results and (found := await _who(by_results, by_name, load, query, asked, thing, least=0.9)):
        wider.cancel()
        return found
    by_words = await wider
    fits = lambda h: coverage(thing, words(h.title)) + 0.5 * coverage(words(h.title.split(" - ")[0]), thing) - 0.05 * h.rank
    about = sorted({h.url: h for h in [*by_name, *by_words]}.values(), key=lambda h: -fits(h))[:4]
    if by_words and by_words[0].url not in {h.url for h in about[:3]}:  # "longest river in British Columbia" never says "Fraser" itself
        about = [about[0], by_words[0], *about[1:3]]
    about = [h for h in {h.url: h for h in [*about[:1], *by_results, *about[1:]]}.values() if not namesake(h)][:5]
    return await _who(about, by_name, load, query, asked, thing)


FULL_NAME = re.compile(r"\b[A-ZÀ-Þ][\w'’-]+(?: (?:[A-Z]\.|de|da|van|von|der|del|bin|al|[A-ZÀ-Þ][\w'’-]+)){0,2} [A-ZÀ-Þ][\w'’-]+\b")


async def by_deed(fetcher, load, query: str, seen) -> list[Hit]:
    """Someone described by a prize, a role or a deed ("first woman to win the Fields Medal"). The results name people; the article that fits the whole description is theirs."""
    thing = [w for w in words(query) if w not in PERSON_WORDS and w not in STOP]
    if not BIRTH.search(query) or len(set(thing)) < 3 or ties(query):  # "the river is named after" is settled by the river's article, not by who sounds right
        return []
    hits = [h for h in (await seen() if seen else [])][:8]
    count: dict[str, float] = {}
    for n, h in enumerate(hits):
        text = f"{re.split(r' [|–—-] ', h.title)[0]}. {h.snippet[:700]}"
        for name in {m[0] for m in FULL_NAME.finditer(text)}:
            if not set(words(name)) & set(thing) and len(set(words(name))) > 1:
                count[name] = count.get(name, 0) + 1 / (1 + n / 4) + 0.6 * (name in h.title) + 0.5 * bool(re.search(rf"{re.escape(name)}[^.\n]{{0,40}}\(?\bborn\b|{re.escape(name)} \([^)]*\d{{4}}", text))
    likely = sorted(count, key=lambda n: -count[n])[:5]
    found = await asyncio.gather(*(by_title(fetcher, n) for n in likely), return_exceptions=True)
    articles = {h.url: h for x in found if isinstance(x, list) for h in x[:1]}
    pages = await asyncio.gather(*(load(u) for u in articles), return_exceptions=True)
    fits = []
    for h, p in zip(articles.values(), pages):
        if isinstance(p, BaseException) or p.status != 200 or not born(p):
            continue
        opening = " ".join(s.content for s in p.slices[:6])[:9000]
        if not _most(query) <= _most(opening):
            continue
        fits.append((coverage(thing, words(opening)) + 0.03 * (len(articles) - list(articles).index(h.url)), h, p))
    fits.sort(key=lambda f: -f[0])
    if not fits or fits[0][0] < 0.8:
        return []
    _, h, p = fits[0]
    who = re.sub(r"\s*\([^)]*\)", "", p.title.split(" - ")[0])
    return [Hit(h.url, p.title, "", None, 0, who=who, sure=f"The encyclopedia article on {who}, who fits the whole description", then=f"{who} biography born")]


async def _who(about: list[Hit], by_name: list[Hit], load, query: str, asked: list, thing: list[str], least: float = 0.7, within: bool = False) -> list[Hit]:
    pages = await asyncio.gather(*(load(h.url) for h in about), return_exceptions=True)
    ready, most = [], _most(query)
    for h, p in zip(about, pages):
        if isinstance(p, BaseException) or p.status != 200:
            continue
        name, opening = words(p.title.split(" - ")[0]), " ".join(s.content for s in p.slices[:4])[:4000]
        # One sentence that says it all: "the longest river within British Columbia". A river that is not said to be the longest is some other river.
        said = max((coverage(thing, name + words(x)) * (1 if not most or most & _most(x) else 0.5) for x in sentences(opening)), default=0)
        fit = 0.4 * coverage(thing, name + words(opening)) + 0.6 * said + 0.5 * coverage(name, thing) + 0.3 * coverage(thing, name)
        fit += 0.6 * (h in by_name and set(words(h.title.split(" - ")[0])) == set(thing))  # the very name asked about, even if the article is called something longer
        if fit >= least:
            ready.append((fit, h, p))
    named = []  # (article, page, how they are tied, address, name, article's title)
    for _, h, page in sorted(ready, key=lambda r: -r[0]):
        for tie in asked:
            for how, address, name in _named_in(page, tie, query)[:6]:
                if how == 0 and "redlink=1" in address:  # it says who, but has no article on them. Anybody else it mentions is the wrong person.
                    break
                title = unquote(address.split("/wiki/")[1]).split("#")[0].split("?")[0].replace("_", " ")
                if "redlink=1" not in address:
                    named.append((h, page, tie, address.split("#")[0], name, title, how))
    tried = list(dict.fromkeys(n[3] for n in named))[:8]
    reading = {a: asyncio.ensure_future(load(a)) for a in tried}
    firms = [n for n in named if n[6] < 2 and "named after" not in n[2][3]][:3] if within else []
    for h, page, tie, address, name, title, how in named:  # the most direct statement first, without waiting for the others
        if how >= 2 and firms:  # before anything vague: what the article names may be a firm, and who of them it was is said further down
            if found := await _of_firm(firms, load, query):
                return found
            firms = []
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
                return [Hit(address, found.title, "", None, 0, who=who, sure=f"The article on {thing_name} names {name} as {tie[3]}", then=f"{who} biography born")]
            link = "named after" if "named after" in tie[3] else re.sub("^(?:its|the) ", "", tie[3])
            return [Hit(h.url, page.title, "", None, 0, who=who, sure=f"Says who {re.sub('^(?:its|the) ', 'the ', tie[3])} is: {name}", then=f"{thing_name} {link} {who}")]
    return await _of_firm(firms, load, query) if firms else []


async def _of_firm(named: list, load, query: str) -> list[Hit]:
    for h, page, tie, _, name, *_ in named:
        people = [(u.split("#")[0], t) for u, t in _partners(page, name)[:3]]
        for (u, t), p in zip(people, await asyncio.gather(*(load(u) for u, _ in people), return_exceptions=True)):
            if not isinstance(p, BaseException) and p.status == 200 and born(p):
                who, thing_name = re.sub(r"\s*\([^)]*\)", "", p.title.split(" - ")[0]), page.title.split(" - ")[0]
                if BIRTH.search(query):
                    return [Hit(u, p.title, "", None, 0, who=who, sure=f"The article on {thing_name} names {t}, of {name}, as {tie[3]}", then=f"{who} biography born")]
                return [Hit(h.url, page.title, "", None, 0, who=who, sure=f"Says who {re.sub('^(?:its|the) ', 'the ', tie[3])} is: {t}, of {name}", then=f"{thing_name} {re.sub('^(?:its|the) ', '', tie[3])} {who}")]
    return []
