"""Tables and bar charts that are drawn with plain boxes: rows of cells in <div>s, bars whose length is a style."""
import re

from bs4 import NavigableString, Tag

from .text import squash

NAMED = re.compile(r"(?:^|[\s_-])(?:t?rows?|grid|t?able|cells?|cols?|columns?|t[dhr]|thead|tbody|specs?|compar\w*|matrix|pricing|prices|plans?|rates?|stats?|schedule|timetable|leaderboard|standings|scores?|results?|data)(?:$|[\s_\d-])", re.I)
BLOCKS = ["h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "pre", "section", "article", "form", "video", "canvas"]
CELLS = re.compile(r"^(?:cell|gridcell|columnheader|rowheader)$")
MARKS = {"yes": re.compile(r"\b(?:check(?:ed|mark)?|tick(?:ed)?|yes|included|available|supported|success|true|done|positive|on)\b", re.I), "no": re.compile(r"\b(?:cross|times|no|not-included|excluded|unavailable|unsupported|x-?mark|close|false|negative|none|minus|dash|off)\b", re.I)}
SHARE = re.compile(r"(?:^|;)\s*(?:width|height|flex-basis|--[\w-]*(?:value|width|height|size|percent|pct|progress)[\w-]*)\s*:\s*(\d+(?:\.\d+)?)\s*(%?)\s*(?:;|$)", re.I)


def tags(el) -> list[Tag]:
    return [x for x in el.children if isinstance(x, Tag) and x.name not in ("script", "style", "template", "noscript")]


def loose_text(el) -> bool:
    return any(isinstance(x, NavigableString) and type(x) is NavigableString and x.strip() for x in el.children)


def mark(el) -> str:
    """"yes" for a tick that is only an icon, or whatever its label says."""
    for x in [el, *el.find_all(True, limit=6)]:
        for key in ("aria-label", "title", "alt"):
            if said := squash(str(x.get(key) or "")):
                return said if len(said) <= 60 else ""
    named = " ".join(c for x in [el, *el.find_all(True, limit=6)] for c in [*x.get("class", []), str(x.get("data-icon") or ""), str(x.get("href") or "")])
    named = re.sub(r"[_#]|(?<=[a-z])(?=[A-Z])", " ", named)
    found = [k for k, p in MARKS.items() if p.search(named)]
    return found[0] if len(found) == 1 else ""


def _said(cell) -> str:
    return squash(cell.get_text(" ")) or mark(cell)


def _columns(el) -> int:
    """How many columns a grid's style gives it."""
    style = f"{el.get('data-ff-css', '')};{el.get('style', '')}"
    m = re.search(r"grid-template-columns\s*:\s*([^;]+)", style, re.I)
    if not m:
        return 0
    if r := re.search(r"repeat\(\s*(\d+)\s*,\s*([^()]*(?:\([^()]*\))?[^()]*)\)", m[1]):
        rest = m[1][: r.start()] + m[1][r.end():]
        return int(r[1]) * max(1, len(r[2].split()) if "(" not in r[2] else 1) + len(re.findall(r"[\d.]+(?:fr|px|em|rem|%)|\bauto\b", rest))
    return len(re.findall(r"minmax\([^)]*\)|[\d.]+(?:fr|px|em|rem|ch|%)|\bauto\b|\b(?:max|min)-content\b", re.sub(r"(minmax\()[^)]*", r"\1", m[1])))


def rows_of(el) -> list[list[str]] | None:
    """The cells of a table built from boxes, or None when these boxes are something else."""
    if el.get("role") in ("table", "grid", "treegrid"):
        rows = [r.find_all(attrs={"role": CELLS}) for r in el.find_all(attrs={"role": "row"})]
        rows = [[_said(c) for c in r] for r in rows if r]
        return rows if len(rows) >= 2 and max(map(len, rows)) >= 2 else None
    kids = tags(el)
    if len(kids) < 2 or len(kids) > 600 or loose_text(el) or el.name in ("ul", "ol") and not NAMED.search(_named(el)):
        return None
    cells: list[list[Tag]] = []
    if (n := _columns(el)) >= 2 and len(kids) >= 2 * n and len(kids) % n == 0 and not any(len(tags(k)) > 1 for k in kids):
        cells = [kids[i: i + n] for i in range(0, len(kids), n)]
    else:
        for k in kids:
            parts = tags(k)
            if not parts or loose_text(k):
                return None
            if len(kids) <= 4 and all(len(tags(p)) >= 2 and not loose_text(p) for p in parts):  # one box around the head, one around the body
                cells += [tags(p) for p in parts]
            else:
                cells.append(parts)
    if len(cells) < 3 or not 2 <= len(cells[0]) <= 12 or any(len(r) != len(cells[0]) for r in cells):
        return None
    if any(c.name in BLOCKS or c.find(BLOCKS) or c.name == "p" and len(c.get_text()) > 90 for r in cells[:40] for c in r):
        return None
    said = [[_said(c) for c in r] for r in cells]
    if any(len(x) > 90 for r in said for x in r) or sum(not x for r in said for x in r) > 0.3 * len(said) * len(said[0]):
        return None
    firsts = [r[0] for r in cells]
    if len(cells[0]) == 2 and (all(c.name == "a" or c.find("a") for c in firsts) or any(c.name == "img" or c.find("img") for c in firsts)):  # a list of links with their dates
        return None
    named = bool(NAMED.search(_named(el))) + bool(NAMED.search(_named(kids[-1]))) + bool(NAMED.search(_named(cells[-1][-1])))
    facts = sum(bool(re.search(r"\d|^\W?(?:yes|no|✓|✗|✔|✘|—|-|–|free|unlimited|none)\W?$", x, re.I)) for r in said[1:] for x in r[1:])
    enough = facts >= 0.4 * (len(said) - 1) * (len(said[0]) - 1)
    return said if enough and (named or len(cells[0]) >= 3) or named >= 2 else None


def _named(el) -> str:
    return " ".join([*el.get("class", []), el.get("id") or ""])


def bars_of(el) -> list[tuple[str, str]] | None:
    """(label, value) of a bar chart made of boxes: the value is written in an attribute, or only shows as the bar's length."""
    kids = tags(el)
    if not 3 <= len(kids) <= 60 or loose_text(el):
        return None
    out = []
    for k in kids:
        said, value = squash(k.get_text(" ")), ""
        for x in [k, *k.find_all(True, limit=10)]:
            value = next((str(x[a]).strip() for a in ("data-value", "aria-valuenow", "data-count", "data-percent", "data-amount") if re.fullmatch(r"\s*[$€£]?-?\d[\d.,]*\s*%?\s*", str(x.get(a) or ""))), "")
            if value and x.get("aria-valuetext"):
                value = squash(x["aria-valuetext"])
            if not value and (m := SHARE.search(str(x.get("style") or ""))) and (m[2] or "--" in m[0]):
                value = m[1] + m[2]
            if value:
                said = said or mark(x) or mark(k)
                break
        if not value or not said or len(said) > 80:
            return None
        out.append((said, value))
    if len({v for _, v in out}) < 2 or all(re.search(rf"(?<!\d){re.escape(v.rstrip('%'))}(?!\d)", s.replace(",", "")) for s, v in out):
        return None  # the text already says it
    return out
