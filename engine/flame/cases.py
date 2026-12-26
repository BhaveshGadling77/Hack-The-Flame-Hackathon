"""Court rulings: find the published text of a cited case, and tell trusted copies from reposts."""
import re

from .fetch import host
from .web import Hit

# ---- who against whom
_PARTY = r"(?:\d*[A-Z][\w'’&-]*(?:\.(?:[A-Z]\.)*)?|[a-z]{1,3}[A-Z]\w*)"
_PARTIES = rf"{_PARTY}(?:,? (?:{_PARTY}|of|the|and|for|&|ex rel\.|de|la|van|von)(?![\w]))*"
VERSUS = re.compile(rf"\b({_PARTIES}),? (v\.|vs\.|v|vs) (?:the )?({_PARTIES})")
ALONE = re.compile(rf"\b(In re|Ex parte|Matter of|In the Matter of) (?:the )?({_PARTIES})", re.I)
LEGAL = re.compile(r"\b(?:court|case|ruling|ruled|opinion|judg(?:e|ment)|held|holding|plaintiff|defendant|appeal|cir\.|cite[sd]?|brief|filing|supreme|overruled)\b|\b\d{1,4} (?:U\.|S\.|F\.|[NSP]\.)", re.I)
# Words that many parties share, and words that open a question, do not tell one case from another.
SHARED = set("""inc incorporated corp corporation co company cos ltd limited llc llp lp plc int'l intl international national nat'l ass'n association assoc bros brothers group holdings
    united states state states of the and for a an city county town village board education department dept commission comm'r commissioner bureau agency secretary people commonwealth
    school district dist university univ bank insurance ins indus industries mfg manufacturing systems sys servs services pharm pharmaceuticals labs laboratories
    does did do is was in see under per what how whether case cite cites cited brief filing claim opinion ruling the per and re about did when why who which find show read summarize explain
    first second third fourth fifth sixth seventh eighth ninth tenth eleventh amendment""".split())


class Case:
    """A named case. [0] is the name as written, [1] and [2] the word that identifies each side."""

    def __init__(self, text: str, one: str, two: str):
        self.text, self.sides = text, (one, two)

    def __getitem__(self, i: int) -> str:
        return (self.text, *self.sides)[i]

    def groups(self) -> tuple[str, str]:
        return self.sides


def _key(side: str) -> str:
    """The word that tells this party from others: "KSR" in "KSR Int'l Co.", "Boerne" in "City of Boerne"."""
    names = [w.strip(".,’'") for w in side.replace(",", " ").split()]
    own = [w for w in names if w.lower().replace("’", "'").replace(".", "") not in SHARED and len(w) > 1]
    if own:
        return own[0]
    if re.search(r"United States", side):
        return "United States"
    return next((w for w in reversed(names) if len(w) > 3), names[-1])


def _whole(side: str, key: str) -> str:
    """The party's name without capitalised words that follow it: "Mukasey" in "Mukasey Fifth Amendment"."""
    at = side.find(key) + len(key)
    tail = re.match(r"(?: [A-Z][\w'’&-]+){0,3}?(?:\.?,? (?:Inc|Corp|Co|Ltd|LLC|L\.L\.C)\b\.?)+", side[at:]) or re.match(r"(?:\.?,? (?:Inc|Corp|Co|Company|Corporation|Ltd|LLC|L\.L\.C|LLP|LP|L\.P|Int'l|Bros)\b\.?)*\.?", side[at:])
    return side[:at + tail.end()]


def find_case(text: str) -> Case | None:
    for m in VERSUS.finditer(text):
        if m[2] == "v." or LEGAL.search(text):  # "Postgres vs MySQL" is a comparison, not a lawsuit
            one, two = _key(m[1]), _key(m[3])
            lead = m[1].split()
            while len(lead) > 1 and lead[0].lower() in SHARED and lead[0].lower() in ("does", "did", "do", "is", "was", "in", "see", "under", "per", "what", "how", "whether", "case", "the"):
                lead.pop(0)
            return Case(f"{' '.join(lead)} {m[2]} {_whole(m[3], two)}", one, two)
    if (m := ALONE.search(text)) and (m[1][0].isupper()) and LEGAL.search(text):
        key = _key(m[2])
        return Case(f"{m[1]} {_whole(m[2], key)}", key, key)
    return None


class CASE:
    search = staticmethod(find_case)


COURT = re.compile(r"(?:^|\.)(?:\w*uscourts|supremecourt|courts?|judiciary|judicial)\.|\.(?:courts?|judiciary)\.", re.I)  # a court's own site
ARCHIVE = re.compile(r"(?:^|\.)govinfo\.gov$|^tile\.loc\.gov$")  # the US government's permanent archives of court opinions
ABOUT_IT = re.compile(r"/educational-|case-summar|/DocketPDF/|\b(?:amicus|petition|brief|re-?enactment|monologue|lesson|discussion questions|scenario|activity)\b", re.I)  # a court's site also has these
LIBRARY = re.compile(r"(?:^|\.)(?:case\.law|caselaw\.findlaw\.com|courtlistener\.com|law\.justia\.com|law\.cornell\.edu|bailii\.org|canlii\.org|austlii\.edu\.au)$")
CITATION = re.compile(r"\b(\d{1,4}) ((?:[A-Z][A-Za-z]*\.? ?(?:App['’]x|[2345](?:d|th))? ?){1,5}?) ?(\d{1,5})\b(?![\d,.]*\s*(?:%|million|billion))")
# Law reports in Harvard's open library, by their usual abbreviation without dots and spaces.
SHELF = {k: v for k, _, v in (x.partition(":") for x in """us:us sct:s-ct f:f f2d:f2d f3d:f3d fappx:f-appx fsupp:f-supp fsupp2d:f-supp-2d fsupp3d:f-supp-3d br:br fedcl:fed-cl tc:tc led2d:l-ed-2d
    a2d:a2d a3d:a3d p2d:p2d p3d:p3d ne2d:ne2d ne3d:ne3d nw2d:nw2d se2d:se2d sw2d:sw2d sw3d:sw3d cal2d:cal-2d cal3d:cal-3d cal4th:cal-4th calapp4th:cal-app-4th
    calrptr3d:cal-rptr-3d ny3d:ny3d ill2d:ill-2d wash2d:wash-2d mass:mass nj:nj pa:pa va:va tex:tex""".split())}


def official_copy(url: str) -> bool:
    return bool(COURT.search(host(url)) or ARCHIVE.search(host(url)))


def archived(url: str) -> bool:
    return bool(ARCHIVE.search(host(url)))


def trusted(url: str) -> bool:
    return official_copy(url) or bool(LIBRARY.search(host(url)))


def worth_reading_first(url: str) -> bool:
    """Trusted, and lets automated readers in."""
    return trusted(url) and not re.search(r"(?:courtlistener|justia)\.com$", host(url))


def year_decided(query: str) -> int | None:
    """The year in a citation's brackets: "(Fed. Cir. 2005)"."""
    m = re.search(r"\((?:[^()]{0,40}\s)?((?:17|18|19|20)\d\d)\)", query)
    return int(m[1]) if m else None


def another_decision(query: str, title: str, date: str | None) -> bool:
    """A case can be decided more than once. A page dated to another year is about another of its rulings."""
    asked = year_decided(query)
    shown = re.search(r"\(((?:17|18|19|20)\d\d)\)", title)
    found = int(shown[1]) if shown else int(date[:4]) if date else None
    return bool(asked and found and found != asked)


def is_ruling(url: str, title: str, text: str, case) -> bool:
    """The decision itself, in full, at a court, a government archive or an established law library."""
    return trusted(url) and names_case(title, case) and len(text) > 4000 and not ABOUT_IT.search(f"{url} {title}")


# Words a brief and a judgment use for the same thing.
SAME = {"indigent": "poor", "needy": "poor", "impoverish": "poor", "lawyer": "counsel", "attorney": "counsel", "suppli": "provid", "supply": "provid", "furnish": "provid", "accus": "defendant", "suspect": "defendant"}


def plain_law(texts: list[list[str]], question: list[str]) -> list[list[str]]:
    """The same texts with near forms written like the question writes them: "orthodox" for "orthodoxy", "poor" for "indigent"."""
    mine = {SAME.get(w, w): w for w in reversed(question)}
    known: dict[str, str] = {}

    def as_asked(w: str) -> str:
        if w not in known:
            same = mine.get(SAME.get(w, w))
            known[w] = same or next((x for x in question if len(x) > 4 and len(w) > 4 and w[:4] == x[:4] and len(_shared(w, x)) >= max(5, min(len(w), len(x)) - 1)), w)
        return known[w]
    return [[as_asked(w) for w in t] for t in texts]


def _shared(a: str, b: str) -> str:
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[:n]


def names_case(text: str, case) -> bool:
    return bool(case) and all(n.lower() in text.lower() for n in case.groups())


def by_citation(query: str) -> list[Hit]:
    """A reporter citation is an address: Harvard's open Caselaw Access Project files each ruling by volume and page."""
    case, out = CASE.search(query), []
    for vol, reporter, page in CITATION.findall(query):
        shelf = SHELF.get(re.sub(r"[.'’ ]", "", reporter).lower())
        if shelf and "." in reporter and len(out) < 2:
            name = f"{case[0]}, " if case else ""
            out.append(Hit(f"https://static.case.law/{shelf}/{vol}/html/{int(page):04d}-01.html", f"{name}{vol} {reporter.strip()} {page}"))
            if shelf == "us":
                out.append(Hit(us_reports(vol, int(page)), f"{name}{vol} {reporter.strip()} {page}"))
    return out


def us_reports(volume, page) -> str:
    """The Supreme Court's own reports, as the government publishes them."""
    return f"https://www.govinfo.gov/content/pkg/USREPORTS-{volume}/pdf/USREPORTS-{volume}-{page}.pdf"


def cited_report(query: str, url: str) -> bool:
    """Is this the official report at the very volume and page the question cites?"""
    return any(url == us_reports(vol, int(page)) for vol, reporter, page in CITATION.findall(query) if re.sub(r"[.'’ ]", "", reporter).lower() == "us")


def readable(url: str) -> str:
    """The archive's pages about an opinion hold no text, so go to the opinion itself. And a manual's plain-text copy is not the page to cite."""
    if host(url) == "docs.aws.amazon.com" and url.endswith(".md"):
        return url[:-3] + ".html"
    if ARCHIVE.search(host(url)) and "/pdf/" not in url and (m := re.search(r"/USREPORTS-(\d+)-(\d+)(?:/|$)", url)):
        return us_reports(m[1], m[2])
    m = ARCHIVE.search(host(url)) and re.search(r"/(USCOURTS-[\w-]+?-\d\d-\d+)(?:/|$)", url)
    return f"https://www.govinfo.gov/content/pkg/{m[1]}/pdf/{m[1]}-0.pdf" if m and "/pdf/" not in url else url


# ---------------------------------------------------------------- whose words they are

JUDGE = r"(?:(?:M[a-z]{1,2}[.!]?\s+)?(?:Chief\s+)?Justice\s+[A-Z][\w’'.-]+(?:\s+[A-Z][\w’'.-]+)?|[A-Z][\w.’' -]{2,50},\s+(?:[A-Z]\w+\s+){0,3}(?:Judge|Justice)s?)"
SPEAKER = re.compile(rf"\W*(?:\d{{1,4}}\s*)?{JUDGE}\s*,?(?:\s*(?:(?:with\s+)?whom|joined\s+by)\b[^.:]{{3,220}}?,?)?\s*", re.I)
SEPARATE = re.compile(rf"\W*(?:\d{{1,4}}\s*)?({JUDGE})\s*,?(?:\s*(?:(?:with\s+)?whom|joined\s+by)\b[^:]{{3,260}}?,)?\s*((?:specially\s+)?concur(?:ring|s)|dissent(?:ing|s))\b([^.:]{{0,140}})[.:]?", re.I)
COURTS_OWN = re.compile(r"\bdissent|\bconcurr", re.I)
CITED = re.compile(r"\b\d{1,4}\s+(?:U\. ?S\.|S\. ?Ct\.|L\. ?Ed\.(?: ?2d)?|F\. ?(?:2d|3d|4th|Supp\.|App[’']?x\.?)?|Fed\. ?(?:Appx?\.|Reg\.|R\. ?Evid\.)|B\. ?R\.|[A-Z][\w.]{0,8}\.(?: ?[23]d)?)(?: ?[23]d)?\s+\d+|\bId\.(?: at \d+)?|\bsupra\b|\((?:[\w.]{1,6} ?){1,3}\d{4}\)")


def separate_opinion(text: str, after: str = "") -> str:
    """ "Justice Drake, with whom Justice Teal joins, dissenting." opens the opinion of a judge who did not write for the court."""
    m = SEPARATE.match(text) or SPEAKER.fullmatch(text) and SEPARATE.match(f"{text} {after}")
    if not m or len(m[0]) > 460:
        return ""
    both = f"{m[2]}{m[3]}".lower()
    kind = "Opinion dissenting in part" if "concur" in both and "dissent" in both else "Dissenting opinion" if "dissent" in both else "Concurring opinion"
    return f"{kind}: {re.sub(r'(?i)^m[a-z]{1,2}[.!]? ', '', re.sub(r'\s+', ' ', m[1]))}"


NAMED_CASE = r"(?:\b[A-Z][\w.&'’-]*,?\s+(?:(?:of|the|for|and|&|ex rel\.?|de|in|on|[A-Z][\w.&'’-]*),?\s+){0,9}v\.\s+[^,;]{2,70},\s*)?"
SIGNAL = r"(?:\b(?:[Ss]ee|[Cc]f|[Aa]ccord|[Cc]ompare|[Qq]uoting|[Cc]iting|[Aa]lso|[Ee]\. ?g)\b[.,]*\s*)*"


def own_words(text: str) -> float:
    """1 for a court's own sentences, 0 for a list of other cases. A rule followed by the cases it comes from is still a rule, only not as clearly its own."""
    if not CITED.search(text):
        return 1.0
    said = re.sub(rf"{SIGNAL}{NAMED_CASE}(?:{CITED.pattern})(?:,\s*[\d-]+)*(?:\s*\([^)]{{2,60}}\))?", " \x00 ", text)
    count = lambda s: len(re.findall(r"\b[a-z]{2,}\b", s))
    parts = [(count(s), "\x00" in s) for s in re.split(r"(?<=[.;])\s+", said)]
    alone, with_source = sum(n for n, cited in parts if n > 4 and not cited), sum(n for n, _ in parts if n > 4)
    return max(min(1.0, alone / 12), min(0.7, with_source / 17))
