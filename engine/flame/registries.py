"""IANA keeps the numbers and names of the internet's protocols in some 2,800 registries, and one page lists them all.
So go from there straight to the registry itself, instead of to articles that copy a part of it."""
import html
import math
import re

from .text import coverage, squash, words
from .web import Hit

INDEX = "https://www.iana.org/protocols"
ASKED = re.compile(r"\bIANA\b")
PLAIN = set(words("iana registry registries assignment assignments assigned value values number numbers code codes name names list table reference references official type types parameter parameters"))
# What IANA keeps besides the registries of protocols.
OTHERS = [("https://www.iana.org/domains/root/db", "Root Zone Database", "Domain Names"), ("https://www.iana.org/time-zones", "Time Zone Database", ""), ("https://www.iana.org/numbers", "Number Resources", "")]
IN_PARTS = "/service-names-port-numbers.xhtml"  # 15,000 entries, of which its page shows the first hundred. The same registry as one file has them all.
index: list[tuple[str, str, str]] = []  # (address, what it is a registry of, the protocol it belongs to)


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _called(*names: str) -> set[str]:
    """What people call it: "as numbers" for "Autonomous System (AS) Numbers", "tls alerts" for "TLS Alerts Registry"."""
    forms = {_plain(x) for name in names for x in (name, re.sub(r"^.*?\((\w[\w-]*)\)", r"\1", name))}
    return {f for x in forms for f in (x, x.removesuffix(" registry"), x.removesuffix(" registry").removesuffix("s")) if " " in f}


def listed(page: str) -> list[tuple[str, str, str]]:
    out, group = [], ""
    for m in re.finditer(r'class="dtable__group"[^>]*>(.*?)</tr>|class="reg-title"[^>]*>\s*<a [^>]*href="/assignments/([\w.+-]+)(?:/[\w.+-]*)?(#[\w.:+-]+)?"[^>]*>(.*?)</a>', page, re.S):
        text = squash(html.unescape(re.sub(r"<[^>]+>", " ", m[1] or m[4] or "")))
        if m[2] is None:
            group = text
        else:
            out.append((f"https://www.iana.org/assignments/{m[2]}/{m[2]}.xhtml", text, group))
    return out


def fitting(query: str, entries) -> list[tuple[float, str, str]]:
    """(how well it fits, address, title) of the registries the question is about, best first."""
    asked, plain = set(words(query)), f" {_plain(query)} "
    name = re.search(r"\bIANA(?:'s)?\s+(.{4,80}?)\s+regist(?:ry|ries)\b", query)  # "the IANA service name and port number registry"
    short = set(re.findall(r"\b[A-Z][A-Z0-9]+\b", query)) - {"IANA"}  # "AS", "TLS"
    own = [(set(words(t)), set(words(g))) for _, t, g in entries]
    common = {w: sum(w in t or w in g for t, g in own) for w in asked}
    weigh = {w: (0.35 if w in PLAIN else 1) * math.log(1 + len(entries) / (1 + n)) for w, n in common.items()}
    out = []
    for (url, title, group), (t, g) in zip(entries, own):
        score = sum(weigh[w] for w in asked & t) * (0.4 + 0.6 * coverage(list(t), list(asked))) + 0.5 * sum(weigh[w] for w in asked & g - t)
        named = max((x.count(" ") + 1 for x in _called(title, group) if f" {x} " in plain), default=0)  # its very name is in the question
        known = short & set(re.findall(r"\b[A-Z][A-Z0-9]+\b", f"{title} {group}"))
        itself = bool(name) and _plain(name[1]).removesuffix("s") in {_plain(x).removesuffix(" registry").removesuffix("s") for x in (title, group)}  # "protocol numbers", not the numbers of some protocol
        score += 3 * named + 8 * itself + 2.5 * bool(known) + 10 * (coverage(words(name[1]), list(t | g)) ** 2 if name else 0)
        if named or len(asked & (t | g) - PLAIN) + len(known) > 1:
            out.append((score, url, f"{group}: {title}" if group and group.lower() not in title.lower() else title))
    return sorted(out, key=lambda x: -x[0])


async def look_up(fetcher, query: str) -> list[Hit]:
    if not ASKED.search(query):
        return []
    if not index:
        index.extend(listed((await fetcher.get(INDEX, timeout=6)).text()) + OTHERS)
    best, found = fitting(query, index), {}
    for score, url, title in best[:6]:
        if score > 0.75 * best[0][0]:
            found.setdefault(url, title)
    found = {full: title for url, title in found.items() for full in ([url.replace(".xhtml", ".csv"), url] if url.endswith(IN_PARTS) else [url])}
    return [Hit(url, title, "", None, i, sure="The registry itself, at IANA") for i, (url, title) in enumerate(list(found.items())[:2])]
