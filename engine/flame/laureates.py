"""Nobel laureates who are only described: "the Berlin-born penicillin laureate", "the woman who isolated radium".

The Nobel Foundation publishes every laureate with birth date, birthplace and the reason for the prize, so the one who is meant can be looked up."""
import asyncio
import json
import math
import re
import time
from pathlib import Path

from .people import BIRTH
from .text import STOP, words
from .web import Hit

EVERYONE = "https://api.nobelprize.org/v1/laureate.json"
ONE = "https://api.nobelprize.org/2.1/laureate/"
CACHE = Path(__file__).parent.parent / "logs" / "nobel-laureates.json"
ASKS = re.compile(r"\bnobel\b", re.I)
FIELDS = {"chemistry": r"\bchemi", "physics": r"\bphysic(?:s|ist)", "medicine": r"\bmedicine|\bmedical|\bphysiology", "peace": r"\bpeace\b", "literature": r"\bliteratur|\bnovelist|\bpoet", "economics": r"\beconom"}
WOMAN = re.compile(r"\b(?:wom[ae]n|female|daughter|mother|wife|sister|she|her)\b", re.I)
MAN = re.compile(r"\b(?:m[ae]n|male|son|father|husband|brother|he|his)\b(?!-in)|\bson-in-law\b", re.I)
GROUP = re.compile(r"\b(?:organi[sz]ations?|committee|institution|agency|league|movement|campaign|union|association)\b", re.I)
SECOND = re.compile(r"\b(?:later|second|subsequent|another|next)\b", re.I)
PLAIN = STOP | set(words("nobel prize laureate co-laureate co-recipient recipient winner won award awarded shared joint year date day birth born birthplace biography place name first second later previous another prior who "
                         "woman man male female daughter mother son father wife husband he she his her person scientist discoverer discovery founder based chemistry physics medicine physiology peace literature economics history facts "
                         "chemist physicist physician writer novelist poet economist"))
FROM = {"scottish": "scotland", "german": "germany", "french": "france", "british": "united kingdom", "english": "united kingdom", "american": "usa", "swiss": "switzerland", "dutch": "netherlands", "polish": "poland",
        "austrian": "austria", "italian": "italy", "indian": "india", "japanese": "japan", "chinese": "china", "canadian": "canada", "australian": "australia", "swedish": "sweden", "danish": "denmark", "norwegian": "norway",
        "russian": "russia", "irish": "ireland", "hungarian": "hungary", "belgian": "belgium", "spanish": "spain", "egyptian": "egypt", "iranian": "iran", "turkish": "turkey", "pakistani": "pakistan", "israeli": "israel",
        "finnish": "finland", "czech": "czech", "ukrainian": "ukraine", "mexican": "mexico", "argentine": "argentina", "chilean": "chile", "kenyan": "kenya", "ghanaian": "ghana", "korean": "korea", "bangladeshi": "bangladesh"}
known: list[dict] = []


async def _everyone(fetcher) -> list[dict]:
    """The whole list, about half a megabyte. It changes once a year, so a copy is kept."""
    if known:
        return known
    text = CACHE.read_text() if CACHE.exists() and time.time() - CACHE.stat().st_mtime < 7 * 86400 else ""
    if not text:
        try:
            text = (await fetcher.get(EVERYONE, timeout=8)).text()
            json.loads(text)["laureates"]
            CACHE.parent.mkdir(exist_ok=True)
            CACHE.write_text(text)
        except Exception:
            text = CACHE.read_text() if CACHE.exists() else ""
    try:
        known.extend(x for x in json.loads(text)["laureates"] if x.get("prizes")) if not known else None
    except (ValueError, KeyError):
        pass
    return known


def named(query: str, everyone: list[dict]) -> list[tuple[dict, dict]]:
    """The laureates the question describes, each with the prize it is about. More than one if it describes a shared prize and none of them in particular."""
    field = next((f for f, said in FIELDS.items() if re.search(said, query, re.I)), "")
    years = set(re.findall(r"\b(?:19|20)\d\d\b", query))
    asked = {w for w in words(query) if w not in PLAIN and w not in years}
    asked |= {w for word, land in FROM.items() if word in query.lower() for w in words(land)}
    asked -= {w for word in FROM for w in words(word)}
    begins = min((p["year"] for x in everyone for p in x["prizes"] if p.get("category") == field), default="") if re.search(r"\bfirst\b(?:[\s-]+\w+){0,2}?[\s-]+nobel\b|\b(?:very )?first\b[^,.]{0,20}\bprize\b", query, re.I) else ""
    docs, people = [], bool(BIRTH.search(query))
    for x in everyone:
        if people and x.get("gender") == "org":
            continue
        prizes = [p for p in x["prizes"] if not field or p.get("category") == field]
        if prizes:
            about = " ".join(str(x.get(k) or "") for k in ("firstname", "surname", "bornCity", "bornCountry"))
            docs.append((x, prizes, set(words(about)), [set(words(p.get("motivation") or "")) for p in prizes]))
    if not docs or not (asked or years or begins):
        return []
    seen = {t: sum(t in own or any(t in r for r in reasons) for _, _, own, reasons in docs) for t in asked}
    weigh = {t: math.log(1 + len(docs) / (0.5 + n)) for t, n in seen.items()}
    whole = sum(weigh.values()) or 1
    woman, man, group = bool(WOMAN.search(query)), bool(MAN.search(query)), bool(GROUP.search(query))
    found = []
    for x, prizes, own, reasons in docs:
        fit = sum(weigh[t] for t in asked & own.union(*reasons)) / whole
        if woman != man:
            fit += 0.3 * (x.get("gender") == ("female" if woman else "male")) - 0.15
        fit += 0.25 * (group == (x.get("gender") == "org")) - 0.25
        fit += 0.35 * bool(years & {p["year"] for p in prizes}) if years else 0
        fit += 0.3 * (begins in {p["year"] for p in prizes}) if begins else 0
        best = max(range(len(prizes)), key=lambda i: (prizes[i]["year"] in years, sum(weigh[t] for t in asked & reasons[i]) + 0.5 * (SECOND.search(query) is not None and i > 0), -i))
        found.append((fit, x, prizes[best]))
    found.sort(key=lambda f: -f[0])
    top = found[0][0]
    if top < 0.4:
        return []
    level = [(x, p) for fit, x, p in found if fit > top - 0.04]
    same = {(p["category"], p["year"]) for _, p in level}
    return level if len(level) == 1 or len(same) == 1 and len(level) <= 4 else []


async def look_up(fetcher, query: str) -> list[Hit]:
    """For each laureate meant: the Nobel Foundation's own page on them and their encyclopedia article."""
    if not ASKS.search(query):
        return []
    meant = named(query, await _everyone(fetcher))

    async def pages(x, prize) -> list[Hit]:
        field, year = prize["category"], prize["year"]
        who = " ".join(filter(None, (x.get("firstname"), x.get("surname"))))
        slug, wiki = "", ""
        try:
            more = json.loads((await fetcher.get(f"{ONE}{x['id']}", timeout=5)).text())
            more = more[0] if isinstance(more, list) else more
            slug, wiki = more.get("fileName") or "", (more.get("wikipedia") or {}).get("english") or ""
        except Exception:
            pass  # the short address below still leads there
        place = "economic-sciences" if field == "economics" else field
        own = f"https://www.nobelprize.org/prizes/{place}/{year}/{slug}/facts/" if slug else f"https://www.nobelprize.org/laureate/{x['id']}"
        title = {"medicine": "Nobel Prize in Physiology or Medicine", "peace": "Nobel Peace Prize", "economics": "Prize in Economic Sciences"}.get(field, f"Nobel Prize in {field.capitalize()}")
        said = f"The Nobel Foundation's own page on {who}, {title} {year}"
        then = f"{who} biography born" if BIRTH.search(query) else f"{who} {title} {year}"
        out = [Hit(own, f"{who} – Facts", "", None, 0, who=who, sure=said, then=then)]
        return out + ([Hit(wiki, f"{who} - Wikipedia", "", None, 1, who=who, sure=f"The encyclopedia article on {who}, the laureate described")] if wiki else [])
    found = await asyncio.gather(*(pages(x, p) for x, p in meant))
    if len(found) > 1:  # nothing in the question tells them apart, so show each of them once
        return [f[0] for f in found]
    return [h for f in found for h in f]
