"""Court rulings: find the published text of a cited case, and tell trusted copies from reposts."""
import re

from .fetch import host
from .web import Hit

CASE = re.compile(r"\b([A-Z][\w'-]+) vs?\.? ([A-Z][\w'-]+)")
COURT = re.compile(r"(?:^|\.)(?:\w*uscourts|supremecourt|courts?|judiciary|judicial)\.|\.(?:courts?|judiciary)\.", re.I)  # a court's own site
ARCHIVE = re.compile(r"(?:^|\.)govinfo\.gov$")  # the US government's permanent archive of court opinions
LIBRARY = re.compile(r"(?:^|\.)(?:case\.law|caselaw\.findlaw\.com|courtlistener\.com|law\.justia\.com|law\.cornell\.edu|bailii\.org|canlii\.org|austlii\.edu\.au)$")
CITATION = re.compile(r"\b(\d{1,4}) (U\. ?S\.|S\. ?Ct\.|F\.(?: ?(?:2d|3d))?|F\. ?Supp\.(?: ?[23]d)?) (\d{1,5})\b")

SHELF = {"us": "us", "sct": "s-ct", "f": "f", "f2d": "f2d", "f3d": "f3d", "fsupp": "f-supp", "fsupp2d": "f-supp-2d", "fsupp3d": "f-supp-3d"}


def official_copy(url: str) -> bool:
    return bool(COURT.search(host(url)) or ARCHIVE.search(host(url)))


def archived(url: str) -> bool:
    return bool(ARCHIVE.search(host(url)))


def trusted(url: str) -> bool:
    return official_copy(url) or bool(LIBRARY.search(host(url)))


def worth_reading_first(url: str) -> bool:
    """Trusted, and lets automated readers in."""
    return trusted(url) and not re.search(r"(?:courtlistener|justia)\.com$", host(url))


def names_case(text: str, case) -> bool:
    return bool(case) and all(n.lower() in text.lower() for n in case.groups())


def by_citation(query: str) -> list[Hit]:
    """A reporter citation is an address: Harvard's open Caselaw Access Project files each ruling by volume and page."""
    case, out = CASE.search(query), []
    for vol, reporter, page in CITATION.findall(query)[:2]:
        shelf = SHELF[re.sub(r"[. ]", "", reporter).lower()]
        name = f"{case[0]}, " if case else ""
        out.append(Hit(f"https://static.case.law/{shelf}/{vol}/html/{int(page):04d}-01.html", f"{name}{vol} {reporter} {page}"))
    return out


def readable(url: str) -> str:
    """The archive's pages about an opinion hold no text, so go to the opinion itself."""
    m = ARCHIVE.search(host(url)) and re.search(r"/(USCOURTS-[\w-]+?-\d\d-\d+)(?:/|$)", url)
    return f"https://www.govinfo.gov/content/pkg/{m[1]}/pdf/{m[1]}-0.pdf" if m and "/pdf/" not in url else url
