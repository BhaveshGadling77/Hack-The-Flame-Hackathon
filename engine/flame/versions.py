"""Manuals come in one edition per version: /docs/18/, /refman/8.4/, /en/5.2/. The version named in the question is the one to open."""
import re

NAMED = re.compile(r"\b([A-Z][A-Za-z+#.]*[A-Za-z+#])\s+(?:v(?:ersion )?\s?)?(\d{1,2}(?:\.\d+){0,2})\b(?!\s*(?:%|million|billion|bytes?|[KMG]i?B\b))")
NOT_SOFTWARE = {"section", "article", "chapter", "page", "part", "rfc", "pep", "form", "group", "type", "level", "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
                "season", "round", "phase", "stage", "title", "act", "table", "figure", "iso", "ecma", "http", "tls", "week", "day", "grade", "step", "wcag", "top", "war", "world", "bcp", "std", "note", "the", "in", "of"}
IN_WORDS = re.compile(r"(?:([\w.+#-]+)\s+)?\b(?:(?i:version|release) |v)(\d{1,2}(?:\.\d+){0,2})\b")  # "in version 2.1", "the v3 API"
STANDARDS = {"http", "https", "tls", "ssl", "wcag", "usb", "ip", "html", "css", "oauth", "bluetooth", "iso", "rfc", "unicode", "level"}  # these have versions too, but no manual per version
SEGMENT = re.compile(r"(?<=/)(v?)(\d{1,2}(?:\.\d+){0,2}|current|latest|stable|devel|dev|main|master)(?=/)")


def asked(query: str) -> str:
    """"18" for "PostgreSQL 18 numeric types"."""
    return next((m[2] for m in NAMED.finditer(query) if m[1].lower() not in NOT_SOFTWARE), "") or next((m[2] for m in IN_WORDS.finditer(query) if (m[1] or "").lower() not in STANDARDS), "")


def differs(a: str, b: str) -> bool:
    """8.1 is not 18. 3.12.1 is 3.12, and "latest" may be any."""
    x, y = a.split("."), b.split(".")
    return b[:1].isdigit() and x[: len(y)] != y[: len(x)]


def edition(url: str) -> str:
    """The version in a manual's address, or nothing."""
    m = SEGMENT.search(re.sub(r"^https?://[^/]+", "", url))
    return m[2] if m else ""


def same_page_for(url: str, version: str) -> str:
    """This page's address in the edition of that version, if its address names an edition at all."""
    site, path = re.match(r"(https?://[^/]+)(.*)", url).groups()
    m = SEGMENT.search(path)
    return site + path[: m.start()] + m[1] + version + path[m.end():] if m and m[2] != version and (not m[2][:1].isdigit() or m[2].count(".") <= version.count(".") + 1) else ""


def of_another(query: str, url: str, title: str) -> str:
    """The version this page is about, when the question names another one."""
    wanted = asked(query)
    if not wanted:
        return ""
    here = edition(url)
    if not here[:1].isdigit():
        here = next((m[1] for m in re.finditer(r"\b(?:documentation|manual|docs|version|v)\W{1,3}(\d{1,2}(?:\.\d+){0,2})\b|\b\d{1,2}(?:\.\d+){0,2}(?= (?:documentation|manual))", title, re.I) if m[1]), "")
    return here if here and differs(wanted, here) else ""
