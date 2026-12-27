"""Financial statements: tidy the split-up cells of company filings, and find the line items a question names."""
import re

from .text import find_date, squash, words

SYMBOL_BEFORE = re.compile(r"[$€£¥]|\(|\$\s*\(|US\$")
SYMBOL_AFTER = re.compile(r"\)|%|\)\s*%|pts?\.?|x")
VALUE = re.compile(r"[-—–]|[$€£¥]?\s*\(?\s*[$€£¥]?\s*\d[\d,]*(?:\.\d+)?\s*\)?\s*(?:%|x)?(?:\s*\(\w\))?")
YEAR = re.compile(r"(?:19|20)\d\d")
FURNITURE = re.compile(r"(?:table of contents|index|page \d+|[^|]{2,70}\| ?\d{1,3}|\d{1,3} ?\|[^|]{2,70}|[ivx\d-]{1,5}|.{0,60}\bnotes\b.{0,80}\b(?:statements|part)\b.{0,30}|\(?continued\)?)\W*", re.I)


def looks_split(rows: list[list[tuple[str, int]]]) -> bool:
    """Currency signs and brackets in cells of their own, or cells stretched over several columns."""
    lone = sum(bool(SYMBOL_BEFORE.fullmatch(t) or SYMBOL_AFTER.fullmatch(t)) for r in rows for t, _ in r)
    wide = sum(any(span > 1 for t, span in r if t) for r in rows)
    return lone >= 2 or wide >= max(2, len(rows) * 0.4)


def tidy(rows: list[list[tuple[str, int]]]) -> str | None:
    """Rows of (text, colspan) to one line per row and one value per column. None if it is text laid out with a table."""
    lines = []
    for r in rows:
        at, cells = 0, []
        for text, span in r:
            if text:
                if cells and (SYMBOL_AFTER.fullmatch(text) or SYMBOL_BEFORE.fullmatch(cells[-1][2])):
                    cells[-1] = (cells[-1][0], at + span, cells[-1][2] + text)
                else:
                    cells.append((at, at + span, text))
            at += span
        if cells:
            lines.append(cells)
    if not lines or max(map(len, lines)) < 2:
        return None
    number = lambda t: bool(VALUE.fullmatch(t)) and not YEAR.fullmatch(t)
    body = next((i for i, cells in enumerate(lines) if any(number(c[2]) for c in cells[1:])), None)
    if body is None:
        return "\n".join(" | ".join(c[2] for c in cells) for cells in lines)
    while body and len(lines[body - 1]) == 1 and lines[body - 1][0][0] == 0:  # "Current assets:" opens the body, it is not a column name
        body -= 1
    groups: list[list[int]] = []
    for a, b in sorted((c[0], c[1]) for cells in lines[body:] for c in cells[1:] if VALUE.fullmatch(c[2])):
        if groups and a < groups[-1][1]:
            groups[-1][1] = max(groups[-1][1], b)
        else:
            groups.append([a, b])
    first = groups[0][0]

    def place(cells, join):
        out = [[] for _ in range(len(groups) + 1)]
        for a, b, text in cells:
            over = [i + 1 for i, (x, y) in enumerate(groups) if a < y and b > x]
            if a < first and not (over and join and a > 0):
                over = [0]
            for i in (over if join else over[:1]) or [min(range(len(groups)), key=lambda i: abs(groups[i][0] - a)) + 1]:
                out[i].append(text)
        return out
    head = [[] for _ in range(len(groups) + 1)]
    for cells in lines[:body]:
        for i, texts in enumerate(place(cells, True)):
            head[i] += [t for t in texts if t not in head[i]]
    out = [" | ".join(" ".join(h) for h in head)]
    for cells in lines[body:]:
        out.append(cells[0][2] if len(cells) == 1 and cells[0][0] < first else " | ".join(" ".join(t) for t in place(cells, False)))
    return "\n".join(out)


DATE_LINE = re.compile(r"(?:(?:as )?(?:of|at)|(?:for )?(?:the |each of the )?(?:\w+ )?(?:fiscal )?(?:years?|periods?|months|weeks)(?: then)? ended)(?: (?:on|the last \w+ (?:in|of)))? [a-z]+(?: \d{1,2})?,", re.I)  # "For the years ended December 31,": the years stand above the columns


def running_head(rows: list[list[tuple[str, int]]]) -> list[str]:
    """Some companies set the top of a page as a table of one row: "46 | Consolidated Balance Sheet; Quack Boats Corporation". Its lines, without the page number, or nothing if it is a real table."""
    filled = [cells for r in rows if (cells := list(dict.fromkeys(x.strip() for x, _ in r if x.strip())))]
    if not filled or len(filled) > 2 or any(re.search(r"\d", re.sub(r"\b(?:19|20)\d\d\b|\b\d{1,2}(?=, (?:19|20)\d\d)", "", x)) and not re.fullmatch(r"\W*\d{1,3}\W*", x) for r in filled for x in r):
        return []
    lines = [y.strip() for r in filled for x in r if not re.fullmatch(r"\W*\d{0,3}\W*", x) for y in re.split(r"; |\n", x) if y.strip()]
    return list(dict.fromkeys(lines)) if sum(map(len, lines)) < 260 else []


def caption(before: list[str]) -> str:
    """The lines just above an untitled table: "Consolidated Balance Sheets", "$ in millions"."""
    out = []
    for text in reversed(before[-7:]):
        if FURNITURE.fullmatch(text):
            if out:
                break  # the page before
            continue
        if len(text) > 130 or len(out) == 4 or text.endswith((".", ";", ",")) and not DATE_LINE.fullmatch(text):
            break
        out.append(text.rstrip(":"))
    return " / ".join(dict.fromkeys(reversed(out)))


def cover(text: str, named: str = "") -> tuple[str, str] | None:
    """Whose filing this is, from its first page: ("Acme Corp 10-K, period ended August 29, 2021", "2021-08-29")."""
    form = re.search(r"\bform\s+(10-?[KQ](?:/A)?|20-?F|40-?F|8-?K)\b", text, re.I)
    who = re.search(r"(?:^|\n)([^\n\[\]]{2,90})\n+(?:\[image[^\n]*\n+)*\s*\(?exact name of (?:the )?(?:registrant|company)", text, re.I)
    if not form or not (who or named):
        return None
    when = re.search(r"(?:year|period|quarter)\s+ended:?\s+([A-Z][a-z]+\s+\d{1,2},?\s+\d{4})", text, re.I)
    name = f"{named or squash(who[1].replace('|', ' '))} {form[1].upper()}"
    return (f"{name}, period ended {squash(when[1])}", find_date(when[1]) or "") if when else (name, "")


# ---------------------------------------------------------------- the line items a question names

SAME = {"sal": "revenue", "sale": "revenue", "earning": "income", "earn": "income", "profit": "income", "stockholder": "shareholder", "shareowner": "shareholder",
        "stockholders": "shareholder", "ppe": "property", "capex": "capital", "inventori": "inventory", "liabiliti": "liability"}
LOOSE = set(words("net total consolidated company and other's attributable"))
STATEMENTS = [
    (r"balance sheets?|(?:financial|statements? of) (?:position|condition)", r"balance sheets?|(?:financial|statements? of) (?:position|condition)"),
    (r"cash flows?", r"cash flows?"),
    (r"income statements?|statements? of (?:consolidated )?(?:income|operations|earnings)|profit and loss", r"statements? of (?:consolidated )?(?:comprehensive )?(?:income|operations|earnings)|income statements?"),
    (r"(?:share|stock)(?:holders|owners)'?s?'? equity", r"equity"),
]


WHERE = [  # the statement a line item belongs to, when the question does not name one
    (r"capital (?:expenditures?|spending)|capex|(?:operating|investing|financing) activities|free cash flow|depreciation", STATEMENTS[1][1]),
    (r"\b(?:total |current )?(?:assets|liabilities)\b|inventor(?:y|ies)|receivables?|payables?|goodwill|property, plant|PP&E|equity|deposits|debt|(?:deferred|unearned) (?:net )?revenues?", STATEMENTS[0][1]),
    (r"revenues?|net sales|net (?:income|earnings|loss)|per share|\bEPS\b|gross (?:profit|margin)|operating income|cost of", STATEMENTS[2][1]),
]
SIGNS = [  # rows that give away an untitled statement
    (STATEMENTS[0][1], (r"^total assets\b", r"^total (?:current )?liabilities\b|^(?:total )?liabilities and\b")),
    (STATEMENTS[1][1], (r"\boperating activities\b|\bprovided by operations\b", r"\binvesting activities\b|\bfinancing activities\b")),
    (STATEMENTS[2][1], (r"\b(?:revenues?|sales)\b", r"\bincome tax|\btaxes on income\b", r"\bnet (?:income|earnings|loss|\(loss\))|^profit\b")),
]
DATED = re.compile(r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b(?: \d{1,2})?,?|\([^)]*\)", re.I)


PHRASES = [(re.compile(p, re.I), f" {name} ") for p, name in (  # one thing, many names
    (r"\bcosts? of (?:goods sold|products? sold|sales|(?:net )?revenues?|merchandise sold|goods)\b", "costofrevenue"),
    (r"\b(?:(?:provision|benefit) (?:\(benefit\) )?(?:for|from) )?income tax(?:es)?(?: (?:expense|provision)s?)?\b", "incometax"),
    (r"\b(?:selling|marketing), general,? (?:and|&) administrative(?: expenses?)?\b|\bSG&A\b", "sellinggeneral"),
    (r"\bresearch(?: and|,| &) development\b(?: (?:expenses?|costs?))?|\bR&D\b", "researchdevelopment"),
    (r"\b(?:income|earnings|profit|loss) from operations\b|\boperating (?:income|profit|earnings)\b", "operatingincome"),
    (r"\bnet (?:income|earnings|profit)\b", "netincome"),
    (r"\bPP\s?&\s?E\b", "property plant equipment"),
)]


ORDINARY = set()  # the words of accounting itself, filled in below


def _terms(text: str) -> list[str]:
    text = squash(DATED.sub(" ", text))
    for pattern, name in PHRASES:
        text = pattern.sub(name, text)
    return [SAME.get(w, w) for w in words(text) if not w.isdigit()]


ORDINARY |= set(_terms("current noncurrent assets liabilities equity revenues sales income loss expenses costs operating investing financing activities cash flows shares stock "
                       "dividends tax interest inventories receivables payables debt property goodwill earnings per share basic diluted capital other"))


def looks_like(rows: list[str], wanted: str) -> bool:
    """An untitled table that is the wanted statement, judged by its rows."""
    labels = [r.split(" | ")[0] for r in rows]
    return wanted == next((kind for kind, signs in SIGNS if all(any(re.search(s, x, re.I) for x in labels) for s in signs)), None)


def line_items(tables: list[tuple[str, str]], query: str, whose: str = "", most: int = 2) -> list[tuple[int, list[int]]]:
    """Which rows of which statements hold the items named in the question: [(table number, row numbers), ...], best first."""
    asked, said = set(_terms(query)), f" {' '.join(_terms(query))} "
    if re.search(r"\bcapital (?:expenditures?|spending)\b|\bcapex\b", query, re.I):
        asked |= set(_terms("purchases additions payments of property plant and equipment capital expenditures"))
    dates = {find_date(m[0]) for m in re.finditer(r"[A-Z][a-z]+ \d{1,2},? \d{4}|\d{1,2} [A-Z][a-z]+ \d{4}|\d{4}-\d\d-\d\d", query)} - {None}
    years = set(YEAR.findall(query))
    wants = [found for ask, found in STATEMENTS if re.search(ask, query, re.I)] or [found for item, found in WHERE if re.search(item, query, re.I)][:1]
    company = set(_terms(whose)) | {"compani", "company"} | set(_terms("corporation corp incorporated inc co limited ltd plc group holdings"))  # "NVIDIA Corporation" in a share price table is not a line item
    company |= {w for w in asked if set(re.split(r"[-.']", w)) <= company}
    scored = []
    for n, (title, content) in enumerate(tables):
        lines = content.split("\n")
        at = next((i for i, x in enumerate(lines) if " | " in x), None)
        if at is None:
            continue
        rows, found, group, under, word_for_word = lines[at + 1:], {}, set(), set(), set()
        for i, row in enumerate(rows):
            label, *values = row.split(" | ")
            if not any(VALUE.fullmatch(v.strip()) and re.search(r"\d", v) for v in values):
                group = under = set(_terms(label)) - LOOSE if len(label) < 50 else set()  # "AWS", with its own net sales below it
                if group - asked or group & ORDINARY or group <= company:
                    group = set()
                continue
            name, part = set(_terms(label)) | group, under
            solid = name - LOOSE
            if re.match(r"\W*total\b", label, re.I):  # the sum closes its group
                group = under = set()
            if not solid or solid - asked or solid <= company or solid <= {"balance", "report", "form", "year", "end"} or any(re.search(s, label, re.I) for s, _ in STATEMENTS):
                continue
            weight = len(solid) + 0.4 * len(name & asked & LOOSE) - 0.3 * len((name - asked) & LOOSE)
            weight += bool(part and part <= asked and part & ORDINARY and not solid & ORDINARY)  # "Intelligent Cloud", in the part headed "Revenue"
            if weight > found.get(frozenset(solid), (0,))[0]:  # the first of two equal rows is the statement's own
                found[frozenset(solid)] = (weight, i)
                word_for_word.discard(frozenset(solid))
                if len(terms := _terms(label)) > 1 and f" {' '.join(terms)} " in said:  # "Assets" alone is in every such question
                    word_for_word.add(frozenset(solid))
        # "Total assets" also matches the "Assets" inside a longer name that matched better, so keep the longest.
        # But "Cash and cash equivalents" and "Short-term investments", both asked for by name, are not to be answered with a line that adds them up.
        keep = {k: v for k, v in found.items() if not any(k < other and (other in word_for_word or k not in word_for_word) for other in found)}
        if len(named_lines := [k for k in keep if k in word_for_word]) > 1:
            keep = {k: v for k, v in keep.items() if k in word_for_word or not k <= frozenset().union(*named_lines)}
        if not keep or max(w for w, _ in keep.values()) < 1:
            continue
        head = f"{title} {lines[at]}"
        score = sum(w for w, _ in keep.values())
        score += 1.6 * any(re.search(w, title, re.I) or looks_like(rows, w) for w in wants) + 0.8 * bool(re.search(r"\bconsolidated\b.{0,40}\b(?:statements?|balance)", title, re.I))
        score += 0.5 * sum(d in {find_date(x) for x in lines[at].split(" | ")} for d in dates) + 0.3 * sum(y in head for y in years)
        score -= 0.8 * bool(re.search(r"\b(?:parent|condensed|unaudited|pro forma|segment)\b", title, re.I))
        scored.append((score, -n, keep))
    scored.sort(reverse=True)
    if scored:  # "iPhone net sales": the statement has net sales, but another table has a row for the iPhone
        rest = asked - {w for k in scored[0][2] for w in k} - company - {w for w in asked if re.fullmatch(r"form|report|annual|quarter\w*|fiscal|year|end\w*|statement|sheet|balanc|10-?[kq]|k|q", w)}
        named = {w for _, _, keep in scored[1:] for k in keep for w in k} & rest
        if named:
            others = asked - named - company
            scored = sorted(((score + (2.2 if others & set(_terms(f"{tables[-n][0]} {tables[-n][1][:1500]}")) else 0.8) * any(k & named for k in keep), n, keep) for score, n, keep in scored), reverse=True)
    out, seen = [], set()
    for score, n, keep in scored:
        new = {k: v for k, v in keep.items() if k not in seen and not any(k < s for s in seen)}
        if score < 1.6 or len(out) == most or (out and max((len(k) for k in new), default=0) < 2):
            continue
        out.append((-n, sorted(i for _, i in new.values())))
        seen |= set(keep)
    return out
