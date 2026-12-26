"""Small text helpers: tokens, BM25, dates, slugs."""
import math
import os
import re
import sys
import traceback
from collections import Counter
from datetime import date, timedelta

STOP = set(
    "a an and are as at be been by can could did do does for from give had has have how i if in into is it its "
    "me my of on one or our should so some than that the their them then there these they this to us use was we "
    "were what when where which who why will with would you your about any only please tell find".split()
)
WORD = re.compile(r"[^\W_]+(?:[-.'][^\W_]+)*")


def stem(w: str) -> str:
    if len(w) > 5 and w.endswith("ies"):
        return w[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix) and not w.endswith("ss"):
            w = w[: -len(suffix)]
            break
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def words(text: str, keep_stop: bool = False) -> list[str]:
    out = []
    for m in WORD.finditer(text.lower().replace("’", "'")):
        w = m.group().removesuffix("'s")
        parts = [w] + (re.split(r"[-.']", w) if re.search(r"[-.']", w) else [])
        for p in parts:
            if p and (keep_stop or p not in STOP):
                out.append(stem(p))
    return out


def est_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def bm25(query: list[str], docs: list[list[str]], k1: float = 1.4, b: float = 0.6) -> list[float]:
    if not docs:
        return []
    n, avg = len(docs), (sum(map(len, docs)) / len(docs)) or 1
    counts = [Counter(d) for d in docs]
    terms = Counter(query)
    idf = {t: math.log(1 + (n - df + 0.5) / (df + 0.5)) for t in terms for df in [sum(t in c for c in counts)]}
    return [
        sum(idf[t] * c[t] * (k1 + 1) / (c[t] + k1 * (1 - b + b * len(d) / avg)) for t in terms if c[t])
        for c, d in zip(counts, docs)
    ]


def coverage(query: list[str], doc: list[str]) -> float:
    q = set(query)
    return len(q & set(doc)) / len(q) if q else 0.0


def slug(text: str, limit: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit].strip("-")


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def clip(text: str, limit: int) -> str:
    text = squash(text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_ISO = re.compile(r"\b(19\d\d|20\d\d)-(\d\d)-(\d\d)")
_DMY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MON},?\s+(19\d\d|20\d\d)\b", re.I)
_MDY = re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(19\d\d|20\d\d)\b", re.I)
_YMD = re.compile(rf"(?<![a-z,.] )(?<!\d )\b(19\d\d|20\d\d)[ -]{_MON}[ -](\d{{1,2}})\b(?!,? ?(?:19|20)\d\d)", re.I)  # "2023 September 12", "2024-Jun-09"


def find_date(text: str | None) -> str | None:
    """First full calendar date in the text as YYYY-MM-DD. Ambiguous forms like 03/04/26 are ignored."""
    if not text:
        return None
    hits = []
    if m := _ISO.search(text):
        hits.append((m.start(), int(m[1]), int(m[2]), int(m[3])))
    if m := _DMY.search(text):
        hits.append((m.start(), int(m[3]), MONTHS[m[2][:3].lower()], int(m[1])))
    if m := _MDY.search(text):
        hits.append((m.start(), int(m[3]), MONTHS[m[1][:3].lower()], int(m[2])))
    if m := _YMD.search(text):
        hits.append((m.start(), int(m[1]), MONTHS[m[2][:3].lower()], int(m[3])))
    for _, y, mo, d in sorted(hits):
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            continue
    return None


def past_date(text: str | None) -> str | None:
    """Like find_date, but a page can't have been published in the future."""
    d = find_date(text)
    return d if d and date.fromisoformat(d) <= date.today() + timedelta(days=1) else None


_IN_ADDRESS = re.compile(r"(?<!\d)(20[0-3]\d)([-/]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?!\d)")


def address_date(url: str) -> str | None:
    """Press releases and news often carry their date in the address: /2026/12/09/ or statement20261209a.htm"""
    m = _IN_ADDRESS.search(url)
    return past_date(f"{m[1]}-{m[3]}-{m[4]}") if m else None


_DAY_ASKED = re.compile(r",?\s*\b(?:as of|as at)\s+(?:the )?(?:end of )?((?:[A-Z][a-z]{2,8}\.? )?(?:\d{1,2}(?:st|nd|rd|th)?,? )?(?:[A-Z][a-z]{2,8}\.?,? )?(?:19|20)\d\d(?:-\d\d-\d\d)?)\b")
_IN_A_SERIES = re.compile(r"\b(?:newest|latest|most recent|current|previous|prior|preceding|last|LTS|second[- ](?:newest|latest))\b", re.I)


def as_of(query: str) -> str:
    """The day for which the newest one is asked, "2025-12-31" for "latest edition as of December 31, 2025". Empty if there is none: a balance sheet "as of September 30, 2023" is about that day itself."""
    m = _DAY_ASKED.search(query)
    if not m or not _IN_A_SERIES.search(query[:m.start()] + query[m.end():]):
        return ""
    month = re.match(r"([A-Za-z]{3})[a-z]*\.? \d{4}$", m[1])
    day = find_date(m[1]) or (f"{m[1][-4:]}-{MONTHS[month[1].lower()]:02d}-31" if month and month[1].lower() in MONTHS else f"{re.search(r'(?:19|20)[0-9]{2}', m[1])[0]}-12-31")
    return min(day, date.today().isoformat())


def undated(query: str) -> str:
    """The question without that day, which says when to look and nothing about the subject."""
    return re.sub(r"\s+", " ", _DAY_ASKED.sub(" ", query)).strip() if as_of(query) else query


def age_days(iso: str | None) -> int | None:
    return (date.today() - date.fromisoformat(iso)).days if iso else None


def says(text: str, day: str) -> bool:
    """Is this calendar date written in the text, in any of the usual ways? The next day counts too: it is already tomorrow somewhere."""
    return _written(text, day) or _written(text, next_day(day))


def next_day(day: str, by: int = 1) -> str:
    return (date.fromisoformat(day) + timedelta(days=by)).isoformat()


def day_said(text: str, day: str) -> str:
    """The day the text gives, if it is this one or a neighbour of it."""
    return next((d for d in (day, next_day(day), next_day(day, -1)) if _written(text, d)), "")


def version_form(version: str) -> str:
    """A pattern for this version as people write it: 12.0 is also just called 12, but 12.1 is not."""
    whole = re.sub(r"(?:\.0)+$", "", version)
    return rf"(?<![\d.]){re.escape(whole)}(?:\.0)*(?!\.?\d)" if whole != version else rf"(?<![\d.]){re.escape(version)}(?!\d)"


def _written(text: str, day: str) -> bool:
    y, m, d = day.split("-")
    month = next(k for k, n in MONTHS.items() if n == int(m))
    return bool(re.search(rf"\b{month}[a-z]*\.?\s+0?{int(d)}(?:st|nd|rd|th)?,?\s+{y}\b|\b0?{int(d)}(?:st|nd|rd|th)?\s+{month}[a-z]*\.?,?\s+{y}\b|\b{y}[-/.]{m}[-/.]{d}(?:\b|(?=T\d))|\b{y}[ -]{month}[a-z]*\.?[ -]0?{int(d)}\b(?!,? ?(?:19|20)\d\d)", text, re.I))


_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split()
NTH_AMENDMENT = re.compile(r"\b(?:(\d{1,2})(?:st|nd|rd|th)|(twenty)-(\w+)|(\w+)) Amendment\b", re.I)


def amendment(text: str) -> int:
    """22 for "the Twenty-second Amendment" or "22nd Amendment", 0 if none is named."""
    m = NTH_AMENDMENT.search(text)
    word = ((m[3] or m[4]) if m and not m[1] else "") or ""
    return 0 if not m else int(m[1]) if m[1] else 20 * bool(m[2]) + _ORDINALS.index(word.lower()) + 1 if word.lower() in _ORDINALS else 0


def roman(n: int) -> str:
    return "".join(("X" * (n // 10), ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")[n % 10]))


def steady(step, *given, otherwise=None, **how):
    """One step that goes wrong on some odd page must not cost the whole answer. It is written down, and in tests it is an error."""
    try:
        return step(*given, **how)
    except Exception:
        if os.environ.get("FLAME_STRICT") == "1":
            raise
        traceback.print_exc(file=sys.stderr)
        return otherwise
