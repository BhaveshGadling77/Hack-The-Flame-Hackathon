"""The lines of a financial statement, whatever a company calls them: "Accumulated deficit" is where its retained earnings stand, "Premises and equipment" its property."""
import math
import re
from collections import Counter
from dataclasses import dataclass

from .text import find_date, squash, words

HOLDERS = r"(?:(?:common )?(?:share|stock)(?:holders?|owners?)|members?|unitholders?|partners?)"
SHEET, INCOME, CASH = "sheet", "income", "cash"
KINDS = {SHEET: re.compile(r"balance sheets?|(?:financial|statements? of) (?:position|condition)|assets and liabilities", re.I), CASH: re.compile(r"cash flows?", re.I),
         INCOME: re.compile(r"statements? of (?:consolidated )?(?:comprehensive )?(?:net )?(?:income|operations|earnings|loss)|income statements?|(?:results of|and) operations|(?:income|earnings|operations) statements?|profit and loss", re.I)}
SIGNS = {SHEET: (r"^total assets$", r"^total (?:current )?liabilities$|^(?:total )?liabilities and\b|^total liabilities, "), CASH: (r"\boperating activities\b|\bprovided by operations\b", r"\binvesting activities\b", r"\bfinancing activities\b"),
         INCOME: (r"\b(?:revenues?|sales)\b", r"\bincome tax|\btaxes\b", r"^(?:consolidated )?net (?:income|earnings|loss|\(loss\))|^profit\b")}
# Tables that look like the statement but are about a part of the company, or about something else.
PARTIAL = re.compile(r"\b(?:locations?|captions?|line items?|classification)\b|\bsummari[sz]ed\b|\baverage\b|\bselected\b|\bparent(?:[- ]company)?(?:[- ]only)?\b|\bcondensed\b|\bconsolidating\b|\bguarantors?\b|\beliminat\w+|\bpro forma\b|\bdiscontinued\b|\bheld[- ]for[- ]sale\b|\bvariable interest\b|\bVIEs?\b|\blevel [123]\b|\bfair value\b|\bsegments?\b"
                     r"|\bquarter(?:ly|s)?\b|\bas previously reported\b|\badjustments?\b|\bacqui(?:red|sition)\b|\bjoint ventures?\b|\bequity method\b|\bunconsolidated\b|\bplan assets\b|\bpercent(?:age)?\b", re.I)


@dataclass(frozen=True)
class Line:
    kind: str
    ask: re.Pattern  # how a question names it
    rows: tuple[re.Pattern, ...]  # how statements name it, the plainest first
    never: re.Pattern | None = None  # rows that sound like it


def _line(kind, ask, *rows, never=None):
    return Line(kind, re.compile(rf"\b(?:{ask})", re.I), tuple(re.compile(r, re.I) for r in rows), re.compile(never, re.I) if never else None)


LINES = [  # longer names before the names inside them
    _line(SHEET, rf"total liabilities and (?:{HOLDERS}['’]?s?['’]? )?(?:equity|deficit)|total liabilities,[^,]*(?:,[^,]*)? and [\w'’ ]*equity", r"^total liabilities\b.*\b(?:equity|deficit|investment|capital)\b", r"^liabilities and .*equity"),
    _line(SHEET, r"(?<!other )(?<!non-)(?<!non )(?:total )?current assets", r"^total current assets$", r"^current assets(?:,? total)?$"),
    _line(SHEET, r"(?<!other )(?:total )?non-?current assets", r"^total (?:non-?current|long-term) assets$"),
    _line(SHEET, r"total assets", r"^total assets$", r"^assets,? total$"),
    _line(SHEET, r"(?<!other )(?<!non-)(?<!non )(?:total )?current liabilities", r"^total current liabilities$", r"^current liabilities(?:,? total)?$"),
    _line(SHEET, r"total liabilities", r"^total liabilities$", r"^liabilities,? total$", r"^total liabilities\b(?!.*equity)"),
    _line(SHEET, r"(?:net )?(?:property|premises)(?:,? plant)?,?(?: and|,|&)? (?:and )?equipment(?:,? (?:at cost,? )?net)?|PP\s?&\s?E(?:,? net)?|plant and equipment(?:,? net)?|(?:net )?fixed assets",
          r"^(?:total )?(?:property|premises|plants?|fixed assets|land|buildings|flight)\b.*\bnet\b(?! of tax)", r"^(?:total )?net (?:property|premises|plants?|fixed assets|investment in (?:property|plant)|utility plant)", r"^total (?:property|premises|plant|fixed assets)",
          r"^(?:property|premises|plant|land)\b.*\bequipment\b", r"^(?:furniture|(?:computer |rental |office )?equipment|buildings?|leasehold)\b.*\bnet\b", r"^fixed assets|^(?:real estate|properties)\b.*\bnet\b", never=r"\bgross\b|under (?:capital|finance|operating) leases?|^(?!(?:total )?net\b).*\bat cost$|^accumulated|\bbefore\b|held for sale|^(?!.*\bnet\b).*\bdepreciation of\b"),
    _line(SHEET, r"(?:total )?(?:merchandise |vehicle |net )?inventor(?:y|ies)(?:,? net)?", r"^(?:total |net |merchandise |vehicle )*inventor(?:y|ies)\b", r"\binventor(?:y|ies)\b", never=r"\b(?:raw|work|finished|reserve|step-up)\b"),
    _line(SHEET, r"(?:deferred|unearned) (?:net )?revenues?", r"^(?:current portion of )?(?:deferred|unearned) (?:net )?revenues?", r"\b(?:deferred|unearned) (?:net )?revenues?|contract liabilities|customer deposits"),
    _line(SHEET, r"(?:(?:net |total )?(?:accounts?|trade|customer|other) (?:and (?:notes|other|trade) )?|net |total )?receivables?(?:,? net)?",
          r"^(?:net |total |trade |customer )*(?:accounts? )(?:and (?:notes|other|trade) )?receivables?\b", r"^(?:net |total |trade |customer |notes and |premiums? |other )*receivables?\b", r"\breceivables?\b",
          never=r"\b(?:tax(?:es)?|long-term|non-?current|financ\w+|loans?|related part\w+|affiliates?|interest|inventor\w+)\b"),
    _line(SHEET, r"(?:other |purchased |acquired |acquisition-related |identifiable |amortizable |net )*intangible(?: assets?)?(?:,? net)?|intangibles", r"^(?!goodwill).*\bintangibles?\b", r"\bintangibles?\b"),
    _line(SHEET, r"goodwill", r"^goodwill(?:,? net)?$", r"^goodwill\b", r"\bgoodwill\b", never=r"\bimpairment\b"),
    _line(SHEET, r"(?:total )?cash,? (?:and )?cash equivalents,? and (?:short-term|marketable)[\w -]*(?:investments|securities)", r"^(?:total )?cash,? .*equivalents.* and .*(?:investments|securities)"),
    _line(SHEET, r"cash and (?:cash )?equivalents", r"^cash (?:and|&) (?:cash |temporary |short-term )?(?:equivalents|investments)$", r"^(?:total )?cash,? (?:and|&) (?:cash |temporary |short-term )?(?:equivalents|investments|cash)\b", r"^cash(?:,|\b)",
          never=r"\brestricted\b(?!.*equivalents)|\bbeginning\b|\bend of\b|\bper share\b"),
    _line(SHEET, r"short-term (?:marketable )?(?:investments?|securities)", r"^(?:short-term|temporary|current) (?:marketable )?(?:investments?|securities)", r"^marketable (?:debt |equity )?securities", r"\b(?:short-term|marketable)\b.*\b(?:investments?|securities)\b", r"^investments?\b", never=r"\blong-term\b|\bnon-?current\b"),
    _line(SHEET, r"marketable (?:debt |equity )?securities", r"^(?:current |short-term )?marketable (?:debt |equity )?(?:securities|investments)", r"\bmarketable\b", r"^(?:short-term|current) investments?\b", r"^(?:total )?(?:debt|investment|available-for-sale) securities\b"),
    _line(SHEET, r"(?:trade )?accounts payable", r"^(?:trade )?accounts payable$", r"^(?:total )?(?:trade |merchandise )?(?:accounts )?payables?\b", r"\baccounts payable\b", never=r"\b(?:tax(?:es)?|notes|dividends?|interest|affiliates?)\b.*payable"),
    _line(SHEET, r"(?:current (?:portion|maturities|installments) of )(?:long-term )?debt", r"^(?:current (?:portion|maturities|installments)|long-term debt.*current|debt.*current)"),
    _line(SHEET, r"(?:total )?long-term (?:debt|borrowings|obligations)(?:,? (?:net|less current\w*|excluding current\w*)(?: (?:portion|maturities|installments))?)?", r"^long-term (?:debt|borrowings|obligations)\b", r"^(?:total )?(?:senior |non-?current |unsecured )*(?:long-term|non-?current) (?:debt|borrowings|notes|portion of (?:long-term )?debt|obligations|indebtedness)\b", r"\blong-term (?:debt|borrowings)\b",
          r"^(?:total )?(?:debt|notes payable|senior notes|borrowings)\b", never=r"^current\b|^(?!.*\b(?:less|net of|excluding|exclusive of|after)\b).*\b(?:due within|current (?:portion|maturities|installments))\b"),
    _line(SHEET, r"(?:retained|reinvested|accumulated) (?:earnings|deficit)|accumulated surplus|earnings (?:retained|reinvested)[\w ]*", r"^(?:retained|reinvested|accumulated) (?:earnings|\(?deficit\)?)", r"\b(?:earnings|income)\b.*\b(?:retained|reinvested)\b|\b(?:retained|reinvested|undistributed)\b.*\b(?:earnings|income)\b|^\(?accumulated deficit|^accumulated (?:earnings|\(?losses)|^accumulated (?:surplus|income|profit)|^earnings (?:employed|invested|used)\b|^income (?:employed|invested)\b|^distributions in excess|^accumulated distributions"),
    _line(SHEET, rf"(?:total )?(?:{HOLDERS}['’]?s?['’]?|common) equity(?: \(deficit\))?|total (?:equity|deficit)", rf"^total .*\b{HOLDERS}['’]?s?['’]? *(?:\(?deficit\)?|equity|investment|interest)", rf"^{HOLDERS}['’]?s?['’]? (?:equity|\(?deficit\)?|investment)$", r"^total (?:equity|capital|\(?deficit\)?)", rf"\b{HOLDERS}['’]?s?['’]? (?:equity|\(?deficit\)?)",
          never=r"\bliabilities\b|\bnon-?controlling\b|\bper share\b|\bnon-?redeemable\b"),
    _line(INCOME, r"(?:costs? of (?:goods sold|products? sold|sales|(?:net )?revenues?|merchandise sold))", r"^(?:total )?costs? of (?:goods|sales|products?|(?:net )?revenues?|merchandise)", r"^(?:cost of|costs? and expenses applicable)"),
    _line(INCOME, r"gross (?:profit|margin)", r"^gross (?:profit|margin|income)(?!.*(?:%|percent|rate))"),
    _line(INCOME, r"(?:operating (?:income|profit|earnings)|(?:income|earnings|profit) from operations)", r"^(?:total )?operating (?:income|profit|earnings|\(?loss\)?)", r"^(?:total |net )?(?:income|earnings|profit|\(?loss\)?).*\bfrom (?:continuing )?operations\b(?!.*\b(?:tax|per)\b)", never=r"\bnon-?operating\b|\bother\b"),
    _line(INCOME, r"research(?: and|,| &) development(?: (?:expenses?|costs?))?|R&D", r"^(?:total )?research\b", r"\bresearch\b.*\bdevelopment\b"),
    _line(INCOME, r"net (?:income|earnings|profit|loss)(?: \(loss\))?(?: attributable to [\w .,&'’]+)?", r"^(?:consolidated )?net (?:income|earnings|profit|\(?loss\)?)(?:[ /]+\(?(?:loss|income|earnings)\)?)?$", r"^net .*\b(?:attributable|applicable|available) to (?!.*\bnon-?controlling)", r"^(?:consolidated )?net (?:income|earnings|profit|\(?loss\)?)", r"^profit\b",
          never=r"\bper\b|\bnon-?controlling interests?$|\bfrom discontinued|\bbefore\b|\badjust"),
    _line(INCOME, r"(?:total |net |operating )*(?:revenues?|sales)(?: and other (?:income|revenues?))?", r"^total (?:net |operating |consolidated )*(?:revenues?|sales)\b(?!.*(?:cost|expense|deduction))", r"^(?:net |operating |consolidated )*(?:revenues?|sales)(?:,? net)?$", r"^(?:net |operating )*(?:revenues?|sales)\b", r"\b(?:revenues?|sales)\b",
          never=r"\b(?:costs?|expenses?|marketing|tax(?:es)?|deferred|unearned|percent\w*|of securities|of businesses)\b"),
    _line(CASH, r"(?:net )?cash (?:provided by|flows? from|from|generated (?:by|from)|used in)[\w ()/]*operating activities|operating cash flows?", r"^(?:total )?(?:net )?cash.*\boperati(?:ng activities|ons)\b"),
    _line(CASH, r"(?:net )?cash (?:provided by|flows? from|from|used in|used for)[\w ()/]*investing activities", r"^(?:total )?(?:net )?cash.*\binvest(?:ing|ment) activities\b"),
    _line(CASH, r"(?:net )?cash (?:provided by|flows? from|from|used in|used for)[\w ()/]*financing activities", r"^(?:total )?(?:net )?cash.*\bfinancing activities\b"),
    _line(CASH, r"capital (?:expenditures?|spending)|capex|(?:purchases?|additions?|payments) (?:of|to|for)[\w ]* property[\w ,]*equipment", r"^(?:total )?capital (?:expenditures?|spending|additions)", r"^(?:purchases?|additions?|payments?|acquisitions?|expenditures?|investments?)\b.*\b(?:property|equipment|fixed assets|plant)\b", r"\b(?:property|plant)\b.*\bequipment\b"),
]
BY_ITEM = {SHEET: re.compile(r"\b(?:assets|liabilities)\b", re.I)}
NOISE = re.compile(r"\b(?:form|10-?k\d*|20-?f|40-?f|annual|report|filing|sec|edgar|fy\s?'?\d+|fiscal|years?|quarters?|ended|ending|end|as|of|at|on|for|in|the|and|to|a|an|by|per|from|with|its|it|what|was|were|is|are|did|does|do|how|much|many|which|according|report(?:s|ed)?"
                   r"|state[sd]?|show[sn]?|consolidated|statements?|balance|sheets?|financial|position|condition|income|operations|earnings|cash|flows?|item|lines?|value|amounts?|figures?|total|net|millions?|billions?|thousands?|usd|dollars?|compared|versus|vs|preceding|previous|prior|both"
                   r"|january|february|march|april|may|june|july|august|september|october|november|december|\d[\d,.]*)\b|[^\w\s]", re.I)
FILLERS = re.compile(r"\b(?:form|10-?k\w*|20-?f|40-?f|annual|reports?|filing|sec|edgar|fy\s?'?\d+|fiscal|years?|quarters?|ended|ending|as|of|at|on|for|in|the|a|an|by|per|from|with|its|it|what|was|were|is|are|did|does|do|how|much|many|which|according|reported|states?|shows?"
                     r"|consolidated|statements?|items?|lines?|amounts?|figures?|value|millions?|billions?|thousands?|usd|dollars?|compared|versus|vs|preceding|previous|prior|both|january|february|march|april|may|june|july|august|september|october|november|december|\d[\d,.]*)\b", re.I)
TAX_COST = r"(?:provision|benefit|expense|credit)s?"
# One thing under several names, for the lines that are looked up by the company's own wording.
ALIKE = [(re.compile(p, re.I), f" {to} ") for p, to in (
    (r"\bfuture (?:income )?tax benefits?\b", "deferred income taxes"),
    (rf"(?:\b{TAX_COST}\)?(?:[\s(/]+{TAX_COST}\)?)*\s+(?:for|from|on)\s+)?\b(?:income )?(?:taxes(?: on income)?|tax(?:[\s(/]+{TAX_COST}\)?)*)(?!\w)", "tax"),  # "Provision for income taxes", "Income tax expense (benefit)"
    (r"\baccumulated other comprehensive\b[\s()/]*(?:(?:income|loss(?:es)?|earnings|items|deficit)\b[\s()/]*){0,3}", "aoci"), (r"\btreasury (?:stock|shares)\b|\b(?:common )?(?:stock|shares)(?: held)? in treasury\b", "treasury"),
    (r"\b(?:capital|amounts?) in excess of (?:par|stated)(?: value)?\b|\badditional (?:paid[- ]in )?capital\b|\b(?:other )?paid[- ]in capital\b|\bcapital surplus\b", "apic"),
    (r"\bselling\b[\w ,&]*\badministrative\b|\bSG\s?&\s?A\b", "sga"), (r"\b(?:share|stock|equity)[- ]based\b", "sharebased"), (r"\bnon[- ]?current\b|\blong[- ]term\b", "longterm"), (r"\bshort[- ]term\b", "shortterm"),
    (r"\bright[- ]of[- ]use\b|\bROU\b", "rou"), (r"\bnon[- ]?controlling\b|\bminority\b", "noncontrolling"), (r"\baccrued (?:and other )?(?:current )?(?:expenses|liabilities|charges)\b", "owed accruals"),
    (r"\b(?:salaries|wages|payroll|compensation|(?:employee )?benefits?)\b(?:,? ?(?:and |& )?(?:related )?(?:salaries|wages|payroll|compensation|(?:employee )?benefits?)\b)*", "pay"),
    (r"\b(?:loans?|notes?)(?: and (?:loans?|notes?))? payable\b|\bborrowings?\b|\bdebt\b", "debt"), (r"\bunearned\b", "deferred"), (r"\b(?:accrued|payables?)\b", "owed"), (r"\b(?:share|stock)(?:holders?|owners?)['’]?s?\b", "owners"))]
SMALL = set("inc incorporated corp corporation co company companies ltd limited plc llc lp group holding holdings trust and the of".split())


def plain_label(label: str) -> str:
    """ "Property and equipment, net (Notes 1 and 4)" without its notes and marks."""
    label = re.sub(r"\((?:see )?notes?\b[^)]*\)|\bnotes? \d+(?:,? (?:and )?\d+)*|\[[^\]]*\]|\^\S+|[*†‡]+|\((?:\d{1,2}|[a-z])\)|\bmillions? of dollars\b", " ", label, flags=re.I)
    label = squash(re.sub(r"[:;\s—–-]+$", "", squash(re.sub(r"[’`‘]", "'", label))))
    return re.sub(r"(?<=[a-z)])(?<!\bClass)(?<!\bSeries)(?<!\bPart) [A-Z](?: ?[,&] ?[A-Z])*$", "", label)  # "Deferred taxes H": see note H


def asked_lines(query: str) -> tuple[list[tuple[Line, str]], str]:
    """The lines a question names, each with its wording there, and what is left of the question without them."""
    rest = re.sub(r"\b(?:consolidated )?(?:balance sheets?|statements? of (?:consolidated )?(?:comprehensive )?(?:income|operations|earnings|cash flows?|financial (?:position|condition))|income statements?|cash flow statements?)\b", " ; ", query, flags=re.I)
    found = []
    for line in LINES:
        for m in list(line.ask.finditer(rest)):
            found.append((m.start(), line, squash(m[0])))
            rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
    found.sort(key=lambda x: x[0])
    return [(line, said) for _, line, said in found], rest


def _values(row: str) -> list[str]:
    return [c for c in row.split(" | ")[1:] if re.search(r"\d", c)]


def _amount(cell: str) -> float:
    m = re.search(r"\d[\d,]*(?:\.\d+)?", cell)
    return (-1 if "(" in cell else 1) * float(m[0].replace(",", "")) if m else 0.0


def _unnamed(rows: list[str]) -> dict[int, tuple[str, list[int]]]:
    """Rows a company leaves without a name, where the numbers say what they are: "Property and equipment | 900", "Less: accumulated depreciation | (400)", " | 500"."""
    out, group, since = {}, "", []
    for i, r in enumerate(rows):
        label, cells = plain_label(r.split(" | ")[0]), _values(r)
        if not cells:
            group, since = label or group, []
        elif label:
            since.append((i, label, _amount(cells[0])))
        else:
            k = len(since)
            while k and re.search(r"^less\b|\baccumulated\b|\ballowances?\b", since[k - 1][1], re.I):
                k -= 1
            left, taken, is_it = _amount(cells[0]), sum(abs(v) for *_, v in since[k:]), lambda x: abs(x - left) <= 2
            if k and k < len(since) and is_it(since[k - 1][2] - taken):
                out[i] = f"{since[k - 1][1]}, net", [n for n, *_ in since[k - 1:]]
            elif group and k < len(since) and is_it(sum(v for *_, v in since[:k]) - taken):
                out[i] = f"{group}, net", [n for n, *_ in since[k:]]
            elif group and len(since) > 1 and is_it(sum(v for *_, v in since)):
                out[i] = f"Total {group}", []
            since = []
    return out


def _best_row(rows: list[str], line: Line, said: str, most: int = 9) -> list[int]:
    """The row that is this line. Where a company gives its owners' part and the whole, both."""
    named, group, unnamed = [], "", _unnamed(rows)
    for i, r in enumerate(rows):
        label = plain_label(r.split(" | ")[0])
        if not _values(r):
            group = label or group
        elif i in unnamed:
            named.append((i, unnamed[i][0]))
        else:  # "Total", below "Operating revenues and other"
            named.append((i, f"{label} {group}" if group and re.fullmatch(r"(?:sub)?total|net", label, re.I) else label))
    same = re.sub(r"\W+", " ", said.lower().replace("’", "'")).strip()
    pair = line.kind == SHEET and "equity" in same or line.kind == INCOME and re.match(r"net (?:income|earnings|profit|loss)", same)  # the owners' part and the whole, often both called just that
    out = [i for i, label in named if re.sub(r"\W+", " ", label.lower()).strip() == same][:1]
    for pattern in line.rows[:most]:
        fits = [(i, label) for i, label in named if i not in out and pattern.search(label) and not (line.never and line.never.search(label))]
        if fits and not out:
            out = [min(fits, key=lambda f: (len(f[1]) > 90, f[0]))[0]]
        if out and not pair:
            break
        out += [i for i, _ in fits if i not in out and abs(i - out[0]) <= 6][:2 - len(out)] if pair and out else []
        if len(out) > 1:
            break
    return sorted({*out, *(n for i in out if i in unnamed for n in unnamed[i][1])})


def _bare(word: str) -> str:
    return re.sub(r"\W", "", re.sub(r"['’]s$", "", word.lower()))


def _of_another(title: str, own: set[str]) -> bool:
    """ "Quack Boats Finance, LLC / Consolidated Balance Sheets" in the report of Quack Boats: a part of it that reports as well."""
    named = re.search(r"((?:[A-Z][\w&.'’-]*,? )+)(?:LLC|L\.L\.C\.|L\.?P\.?|N\.A\.|Inc\b|INC\b|Corp|CORP|Company\b|COMPANY|Co\.|Ltd|plc|PLC)", title)
    parts = [w for w in named[1].split() if _bare(w) and _bare(w) not in SMALL] if named else []
    strange = [w for w in parts if _bare(w) not in own and not {_bare(x) for x in re.split(r"[/&.'’-]+", w)} - {""} <= own]
    if strange:
        joined = {a + b for a in own for b in own}  # "COCA-COLA" and "Walmart" in the reports of "COCA COLA CO" and "WAL MART STORES"
        strange = [w for w in strange if _bare(w) not in joined]
    return bool(strange) and "".join(_bare(w)[:1] for w in parts) not in own  # International Business Machines is IBM


def _elsewhere(split, line: Line, said: str, dates, years, but) -> tuple[int, int] | None:
    """A line the statement does not have by itself ("Goodwill" within "Other assets") is in one of the notes, with the same dates above it."""
    best = None
    for n, (title, head, rows) in enumerate(split):
        if n in but or PARTIAL.search(f"{title} {head}"):
            continue
        cells = head.split(" | ")
        when = sum(d in {find_date(x) for x in cells} for d in dates) + 0.5 * sum(any(y in x for x in cells) for y in years)
        if not when or not (picked := _best_row(rows, line, said, 2)):
            continue
        label = plain_label(rows[picked[0]].split(" | ")[0])
        score = 2 * when - 0.03 * len(label) - 0.25 * max(0, len(_values(rows[picked[0]])) - 2) + 0.5 * bool(line.rows[0].search(title))
        if best is None or score > best[0]:
            best = (score, n, picked[0])
    return best and best[1:]


def _alike(text: str) -> str:
    for pattern, name in ALIKE:
        text = pattern.sub(name, text)
    return text


def _own_name(text: str, head: bool = False) -> list[str]:
    """The words that make a line's name. head: of "Common stock, $0.01 par value; 900 shares authorized" only what comes before the details."""
    text = _alike(text)
    first = re.split(r"[,;:($\d]|[—–]|\s-\s", text.strip())[0]
    return words(first if head and words(first) else text)


PLAIN = {w for x in ("assets", "liabilities", "equity", "total", "net", "other", "current", "longterm", "expenses", "accounts", "company", "common") for w in words(x)}  # say little by themselves


def _by_own_name(split, near: list[int], said: list[str]) -> tuple[list[tuple[int, int]], list[str]]:
    """Lines that are not on the list ("Treasury stock", "Operating lease right-of-use assets"), found by the statement's own wording. Also the words of the question that no line explains."""
    rows, below = [], 0
    for n in sorted(near):
        for i, r in enumerate(split[n][2]):
            label = plain_label(r.split(" | ")[0])
            if _values(r) and (name := _own_name(label, head=True)):
                rows.append((n, i, frozenset(name), below))
            below += bool(re.match(r"total assets\b", label, re.I))  # from here on it is what the company owes
    count = Counter(w for *_, name, _ in rows for w in name)
    weight = {w: math.log(1 + len(rows) / count[w]) for w in count}
    owns, owes = words("asset")[0] in said, words("liability")[0] in said
    said, out = list(said), []
    while said and len(out) < 5:
        best = None
        for n, i, name, side in rows:
            if (n, i) in out:
                continue
            whole = sum(weight[w] for w in name)
            for start in range(len(said)):
                if said[start] not in name:
                    continue
                window = said[start:start + len(name) + 1]
                hits = [start + k for k, w in enumerate(window) if w in name and w not in window[:k]]
                got = sum(weight[said[k]] for k in hits)
                if got < 0.6 * whole or set(said[k] for k in hits) <= PLAIN and len(hits) < len(name):
                    continue
                score = got - 0.6 * (whole - got) - 0.05 * (hits[-1] - hits[0] + 1 - len(hits)) + 0.3 * (owns != owes and side == int(owes))
                if best is None or score > best[0] + 1e-9:
                    best = (score, n, i, name, hits, side)
        if best is None:
            break
        _, n, i, name, hits, side = best
        out.append((n, i))
        out += [(m, k) for m, k, other, where in rows if other == name and (m, k) != (n, i) and (owns == owes or where == side)][:1]  # "Operating lease liabilities" stands there twice: what is due soon, and the rest
        said = [w for k, w in enumerate(said) if k not in hits]
    return out, [w for w in said if w not in PLAIN]


def _statement(split, kind: str, own: set[str], dates, years, whose: str) -> list[int]:
    """The tables that are this statement of the whole company, the surest first: it can run over two pages, and a report has parts of it in other places."""
    scored = []
    for n, (title, head, rows) in enumerate(split):
        labels = [plain_label(r.split(" | ")[0]) for r in rows if _values(r)]
        signs = sum(any(re.search(s, x, re.I) for x in labels) for s in SIGNS[kind])
        named = bool(KINDS[kind].search(f"{title} ; {' ; '.join(head.split(' | ')[:2])[:200]}"))  # some have their name in the first cell
        if len(labels) < 4 or not signs and not (named and len(labels) >= 12) or not named and signs < len(SIGNS[kind]) and not (kind == SHEET and signs):
            continue  # some leave their totals without a name
        if whose and title.startswith(whose):
            title = ""  # that is the page's own title, for a table without one
        score = 2.5 * named + 2 * signs / len(SIGNS[kind]) + 0.8 * bool(re.search(r"consolidated", f"{title} {head[:160]}", re.I)) + min(len(labels), 20) / 20
        score += 0.7 * bool({find_date(x) for x in head.split(" | ")} & dates) + 0.6 * (sum(y in head for y in years) > 0)
        score += 0.8 * any(re.search(rf"\b{re.escape(w)}", title, re.I) for w in own if len(w) > 2) - 1.5 * _of_another(title, own) - 3 * bool(PARTIAL.search(f"{title} {head}"))
        scored.append((round(score * 4) / 4, -n))
    if not scored:
        return []
    top, first = max(scored)
    return [-n for score, n in sorted(scored, reverse=True) if score > top - 2.2 and abs(n - first) <= 2]  # assets on one page, liabilities on the next


PART_OF = re.compile(r"\b(?:(?:portion|maturities|installments|proceeds|repayments?|payments?|allowance|net) (?:of|from|on|for)|less|other|non|accrued|prepaid|deferred|unearned)[\s-]*$", re.I)  # "current portion of" long-term debt is another line
OWNERS_SHARE = re.compile(rf"\b{HOLDERS}['’]?s?['’]? *(?:equity|deficit|investment)|^total (?:equity|deficit)", re.I)  # with and without what others hold of its parts: both are shown


def _word_for_word(split, near: list[int], query: str) -> tuple[list[tuple[int, int]], str]:
    """Lines whose whole name stands in the question after the name of the statement, the longest first, and the question without them."""
    named = max((m.end() for name in KINDS.values() for m in name.finditer(query)), default=0)
    text, found = re.sub(r"[’`‘]", "'", query[named:]), []
    rows = [(n, i, plain_label(r.split(" | ")[0])) for n in sorted(near) for i, r in enumerate(split[n][2]) if _values(r)]
    for label in sorted({x for *_, x in rows if len(x) > 3}, key=len, reverse=True):
        said = re.search(r"(?<![\w'-])" + r"[\W_]+".join(map(re.escape, re.findall(r"[\w']+", label))) + r"(?![\w'-])", text, re.I) if re.search(r"\w", label) else None
        if not said:
            continue
        beside = re.findall(r"[^\W\d]+", FILLERS.sub(" , ", text[:said.start()]).rpartition(",")[2]) + re.findall(r"[^\W\d]+", FILLERS.sub(" , ", text[said.end():]).partition(",")[0])
        if len(label.split()) < 2 and beside or PART_OF.search(text[:said.start()]) or OWNERS_SHARE.search(label):  # "Debt" is not "debt securities held to maturity"
            continue
        found += [(n, i) for n, i, x in rows if x == label][:2]
        text = f"{text[:said.start()]} , {text[said.end():]}"
    return found, query[:named] + text


def statement_rows(tables: list[tuple[str, str]], query: str, whose: str = "", strict: bool = False) -> list[tuple[int, list[int]]]:
    """[(table number, row numbers)] of the lines a question names, taken from the statement they stand in. Empty when the question also names something else.
    strict: only if all of them stand in that statement."""
    kinds = [k for k, name in KINDS.items() if name.search(query)]
    split = []
    for title, content in tables:
        lines = content.split("\n")
        at = next((i for i, x in enumerate(lines) if " | " in x), None)
        split.append((title, "", []) if at is None else (title, " ".join(lines[:at + 1]), lines[at + 1:]))
    dates = {find_date(m[0]) for m in re.finditer(r"[A-Z][a-z]+ \d{1,2},? \d{4}|\d{1,2} [A-Z][a-z]+ \d{4}|\d{4}-\d\d-\d\d", query)} - {None}
    years = {d[:4] for d in dates} | set(re.findall(r"\b((?:19|20)\d\d)\b", query))
    whole = []
    if kinds:
        named = min(m.start() for name in KINDS.values() if (m := name.search(query)))
        near = _statement(split, kinds[0], {_bare(w) for w in re.split(r"[\s/&.'’-]+", f"{whose} {query[:named]}")} - SMALL - {""}, dates, years, whose)
        whole, query = _word_for_word(split, near, query)
    asked, rest = asked_lines(query)
    before, _, after = rest.partition(";")  # a statement is named there
    if kinds and words(FILLERS.sub(" ", after)):
        rest, free = before, words(FILLERS.sub(" ", _alike(after)))
    else:
        free = []
    if (asked or whole) and set(free) <= PLAIN:
        free = []  # "asset Deferred taxes": the line is found, and that it is an asset says no more
    if not asked and not free and not whole:
        return []
    company = {_bare(w) for by in (r"[\s/]+", r"[\s/&.'’-]+") for w in re.split(by, whose)} | SMALL
    left = [w for w in re.findall(r"[\w&'’.-]+", NOISE.sub(" ", rest)) if _bare(w) not in company and len(_bare(w)) > 1]
    if [w for w in left if w[:1].islower()]:
        return []  # "goodwill of the cloud segment": not simply a line of the statement
    own = (company | {_bare(w) for w in left}) - SMALL - {""}
    if not kinds and left and not {_bare(w) for w in left} & {_bare(w) for w in whose.split()} and whose:
        return []
    out: dict[int, set[int]] = {}
    for n, i in whole:
        out.setdefault(n, set()).add(i)
    for kind in dict.fromkeys([line.kind for line, _ in asked] + kinds[:1] * bool(free or whole)):
        near = _statement(split, kind, own, dates, years, whose)
        if not near:
            continue
        if strict and PARTIAL.search(f"{split[near[0]][0]} {split[near[0]][1]}"):
            return []  # only a schedule of the parent company: the statement itself is on another page of the report
        if free and kind == kinds[0]:
            found, unexplained = _by_own_name(split, near, free)
            if strict and (unexplained or not found):
                return []
            for n, i in found:
                out.setdefault(n, set()).add(i)
        for line, said in asked:
            if line.kind != kind:
                continue
            for n in near:
                if picked := _best_row(split[n][2], line, said):
                    out.setdefault(n, set()).update(picked)
                    break
            else:
                if strict:
                    return []  # another page of the same report may have it by name
                if other := _elsewhere(split, line, said, dates, years, near):
                    out.setdefault(other[0], set()).add(other[1])
    return [(n, sorted(rows)) for n, rows in sorted(out.items())]
