"""Tables on ordinary pages: the table, and the rows in it, that a question names ("Croatia, goals for, final standings")."""
import math
import re

from .text import STOP, squash, words

# What the short names of columns stand for, as people write them.
SHORT = {k: re.compile(v, re.I) for k, v in {
    "gf": r"\bgf\b|\bgoals? (?:for|scored)\b", "ga": r"\bga\b|\bgoals? (?:against|conceded|allowed)\b", "gd": r"\bgd\b|\bgoal diff", "pts": r"\bpts\b|\bpoints\b",
    "pf": r"\bpf\b|\bpoints for\b", "pa": r"\bpa\b|\bpoints against\b", "pld": r"\bpld\b|\b(?:games|matches) played\b", "mp": r"\bmatches played\b", "gp": r"\bgames played\b",
    "w": r"\bw\b|\bwins\b|\bwon\b", "l": r"\bl\b|\bloss(?:es)?\b|\blost\b", "d": r"\bd\b|\bdraws?\b|\bdrawn\b", "pct": r"\bpercent", "pop.": r"\bpopulation\b", "pop": r"\bpopulation\b",
}.items()}
SCORES = ("gf", "ga", "gd", "pts", "pf", "pa", "pld")  # asked for by such a name, a table without that column is not the one
PART = re.compile(r"\b(?:group|pool|heat|round of|qualif\w*|preliminary|knockout|bracket|changes?|reallocat\w*|by sport|by day|leaders?|playoffs?|squads?|references|external links|see also)\b", re.I)
WHOLE = re.compile(r"\b(?:overall|final|full|entire|complete|all rounds|whole|tournament|total)\b", re.I)
RANKS = set(words("standings ranking table list results"))  # different names for the same thing
MARKS = re.compile(r"\[image: [^\]]*\]|\^?\[[^\]]{1,12}\]|\([^)]*\)|[*†‡§#^]")


def _plain(text: str) -> str:
    return f" {squash(re.sub(r'[^0-9a-zà-ÿ]+', ' ', text.lower()))} "


def _key(cells: list[str]) -> str:
    """What a row is about: its first cell that is a name, not a rank or a group letter."""
    for c in cells[:4]:
        c = squash(MARKS.sub(" ", c))
        if len(re.findall(r"[^\W\d_]", c)) >= 3:
            return c
    return ""


def called(lines: list[str], query: str) -> dict[int, str]:
    """Row number -> its name, for the rows with a cell that is written out in the question: "x25519", "Domain Server". A word that many rows share ("tcp") names none of them."""
    asked, cells, every = _plain(query), [], set(words(query))
    for line in lines:
        cells.append({p for c in line.split(" | ")[:4] if 1 < len(p := _plain(MARKS.sub(" ", c)).strip()) <= 60 and re.search(r"[a-z]", p) and (f" {p} " in asked or len(w := set(words(p))) >= 3 and w <= every) and not set(words(p)) <= RANKS and p not in STOP})
    count = {p: sum(p in c for c in cells) for c in cells for p in c}
    found = {i: max(own, key=len) for i, c in enumerate(cells) if (own := [p for p in c if count[p] <= 3])}
    longer = {p for p in found.values() if any(f" {p} " in f" {o} " and o != p for o in found.values()) and asked.count(f" {p} ") < 2}  # "Subnet Mask" is asked for, and not also "Mask"
    return {i: p for i, p in found.items() if p not in longer}


def named_rows(tables: list[tuple[str, str]], query: str, page_title: str = "") -> tuple[float, int, list[int]] | None:
    """(how well it fits, table number, row numbers) for the table that has rows and columns the question names, or None.

    tables: (title, content) of each, with cells split by " | "."""
    asked, q = _plain(query), set(words(query))
    cased = bool(re.search(r"[A-Z]", query))
    known = set(words(page_title))
    scores = [SHORT[k] for k in SCORES if SHORT[k].search(query)]
    best = None
    for n, (title, content) in enumerate(tables):
        lines = content.split("\n")
        head = next((i for i, x in enumerate(lines) if " | " in x), None)
        if head is None or len(lines) - head < 3:
            continue
        columns, hits = [squash(MARKS.sub(" ", c)) for c in lines[head].split(" | ")], {}
        if len(set(columns)) < 2:
            continue  # a fact box: its first line is a caption, not column names
        for i, line in enumerate(lines[head + 1:]):
            key = _key(line.split(" | "))
            plain = _plain(key)
            if len(plain) < 5 or len(key) > 60 or plain not in asked or not re.search(r"\d", line):
                continue
            if set(words(key)) <= RANKS | {"total"} or key.lower() in STOP or cased and key[:1].isupper() and not re.search(rf"\b{re.escape(key.split()[0][:1].upper() + key.split()[0][1:])}", query):
                continue
            hits.setdefault(plain, i)
        rows = [x.split(" | ") for x in lines[head + 1:]]
        if not hits:  # no row by its first name, but two or more by the names in one other column: "ED25519", "RSASHA256"
            by_column: dict[int, dict[str, int]] = {}
            for i, p in called(lines[head + 1:], query).items():
                by_column.setdefault(next(j for j, c in enumerate(rows[i]) if _plain(MARKS.sub(" ", c)).strip() == p), {}).setdefault(f" {p} ", i)
            hits = max(by_column.values(), key=len, default={})
            if len(hits) < 2:
                continue
        at = {next((j for j, c in enumerate(rows[i]) if _plain(_key([c])) == k), -1) for k, i in hits.items()}  # the column that holds the names
        for i, p in called(lines[head + 1:], query).items():  # and names too short to be sure of on their own: "MX", "x25519"
            if any(0 <= j < len(rows[i]) and _plain(MARKS.sub(" ", rows[i][j])).strip() == p for j in at) and f" {p} " not in hits and not any(f" {p} " in k for k in hits):
                hits[f" {p} "] = i
        others = {k: i for k, i in hits.items() if not set(words(k)) <= known}  # in "2010 United States census" the country is not the row asked for
        hits, own_page = others or hits, not others
        names = set(words(" ".join(hits)))
        fits = 0
        for c in columns:
            own = set(words(c)) - names
            fits += bool(SHORT[c.lower()].search(query)) if c.lower() in SHORT else len(own & q) / len(own) if own else 0
        if fits < 0.5:
            continue
        about = set(words(title)) - names - known
        alike = about & q or bool(about & RANKS and q & RANKS)
        score = min(len(hits), 3) * (0.5 if own_page else 1) + 0.6 * min(fits, 3) + 0.8 * bool(alike) + 0.8 * len(known & q - names) / (len(known) or 1)
        score += (0.35 if WHOLE.search(query) else 0.12) * math.log2((len(lines) - head) / 4 or 1)
        part = {m.lower() for m in PART.findall(title)}
        score -= 1.2 * bool(part and not any(p in query.lower() for p in part))
        years, shown = set(re.findall(r"\b(?:1[89]|20)\d\d\b", query)), set(re.findall(r"\b(?:1[89]|20)\d\d\b", f"{page_title} {title} {lines[head]}"))
        titled = set(re.findall(r"\b(?:1[89]|20)\d\d\b", page_title))
        score += 0.6 * bool(years & titled) - 0.8 * bool(years and not years & titled and max(shown, default="") > max(years))  # a table that runs to 2021 is about 2021
        score += 0.8 * bool(years & shown) - 1.0 * bool(years and shown and not years & shown) - 1.5 * bool(years and titled and not years & titled)
        score -= 2 * any(not any(k.search(c) for c in columns) for k in scores)
        if best is None or score > best[0]:
            best = (score, n, sorted(hits.values())[:8])
    return best
