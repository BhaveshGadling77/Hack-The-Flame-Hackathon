"""Company reports: go straight to the original filing in the SEC's public index, instead of pages that copy figures from it."""
import asyncio
import json
import os
import re
import time
from pathlib import Path
from unicodedata import combining, normalize
from urllib.parse import quote

from .ledger import STATEMENTS, WHERE
from .text import clip, find_date, squash
from .web import Hit

SEC = "https://www.sec.gov"
FORM = re.compile(r"\b(?:form\s+)?(10-?k|10-?q|20-?f|40-?f)\b(?:/a)?", re.I)
ANNUAL = re.compile(r"\bannual report\b|\bfiscal(?: year)?\s*(?:19|20)\d\d\b|\bfy\s?'?\d\d(?:\d\d)?\b|\b(?:balance sheets?|(?:income|cash flow|financial) statements?|statements? of (?:financial position|operations|income|earnings|cash flows?))\b", re.I)
QUARTER = re.compile(r"\bq([1-4])\b|\b(first|second|third|fourth)[- ]quarter\b", re.I)
TAIL = re.compile(r"(?:[\s,]+(?:inc|incorporated|corp|corporation|co|company|companies|ltd|limited|plc|llc|lp|sa|nv|ag|se|the|group|holdings?|trust|&|and|/?new/?|/\w{2,3}/?|cl(?:ass)? [a-c]|com))+\.?$", re.I)
# Companies whose name is an ordinary word. It must be all of the name that is written: "New York City" is not City Holding Co.
COMMON = set("""target block gap visa ball match key box snap best first general american national united global data energy capital financial open report total net change shell apple progressive
southern dollar public service state street western digital prudential principal annual form fiscal income equity assets cash year northern eastern city news equitable crown freedom wise crane nova elastic popular compass
pool noble able bill nice spire exponent bullish pattern stride post people vertex porch banner buckle frontier inter happen interface enhanced deluxe opera hello scholastic gravity fossil honest star universal quantum root
outdoor team fluent bark joint merlin glow here sound coffee latch aware sentinel reliability track fold genius stem founder angle click lithium highway decent fuse stratum awareness mountain orange canon cosmos authentic
frequency perfect grab icon toast rocket strategy mosaic world bank federal reserve central international social security health university foundation institute college county committee council agency""".split())
# Their letters are also somebody's ticker. In a question about a Form 10-K the company is meant, otherwise the institution.
INSTITUTIONS = set("""WHO IMF WTO OECD UNDP IEA ILO FAO WFP UNEP ICRC MSF EIB EBRD ADB AFDB BIS FIFA IOC UEFA NBA NFL MIT NIH NSF NOAA EPA FAA FDA FTC FCC IRS SSA CMS DOE DOJ DHS VA ONS NHS BBC RBI ECB BOJ CDC FBI CIA NASA UNHCR UNICEF
UNESCO SIPRI DEA TVA OCC ESA TSA FEMA USGS NIST FDIC WWF MLB NHL PBS NPR IPCC NATO OPEC WMO IAEA GAO CBO BLS BEA EIA USDA HHS HUD DOT GDP CPI NPA PPE ROE ROI R&D MD COGS SGA EBIT""".split())
# Words that a question about a report is made of. Written with a capital they still name no company.
OF_REPORTS = set("""per what whats how when which who whose where why according as in its it the a an of on for from at to and or by with based using see under did does do was were is are has had their this that
consolidated balance balances sheet sheets statement statements income cash flow flows operations operating total net current noncurrent assets liabilities goodwill inventory inventories merchandise property plant
equipment intangible intangibles long term short debt revenue revenues sales cost costs goods sold gross profit margin earnings loss losses comprehensive shareholders shareholder stockholders stockholder equity retained
accounts receivable receivables payable deferred tax taxes form fiscal annual quarterly quarter report reports reported filing filings filed item items note notes part year years ended ending end sec edgar usd fy
find give show compare compute calculate determine look get tell list cite quote check verify identify extract retrieve name explain summarize please
research development selling general administrative expense expenses capital expenditures dividend dividends paid share shares diluted basic eps gaap million millions billion thousands financial position company companies
january february march april may june july august september october november december us usa uk eu un america american pp ceo cfo ai it acl""".split())
KNOWN_AS = {"google": "alphabet", "youtube": "alphabet", "facebook": "meta platforms", "square": "block", "raytheon": "rtx", "kellogg": "kellanova", "anthem": "elevance health", "disney": "walt disney", "lilly": "eli lilly",
            "burger king": "restaurant brands international", "snapchat": "snap", "tiktok": "", "weight watchers": "ww international", "booking.com": "booking", "priceline": "booking", "square inc": "block",
            "exxon mobil": "exxonmobil", "exxon": "exxonmobil", "campbell soup": "campbells", "campbell": "campbells", "united technologies": "rtx", "raytheon technologies": "rtx", "dr pepper snapple": "keurig dr pepper", "coach": "tapestry", "hewlett packard": "hp"}
# Companies that report under a new number since some day. The older reports are filed under the old one.
UNTIL_THEN = {1744489: ("2018-12-31", 1001039), 1652044: ("2014-12-31", 1288776), 2115436: ("2025-12-31", 34088)}  # Walt Disney, Alphabet (Google), ExxonMobil
CACHE = Path(__file__).parent.parent / "logs" / "sec-companies.json"


def _plain(name: str) -> str:
    name = re.sub(r"\s*[/\\]\s*(?:[a-z]{2,3}\s*[/\\]?)?\s*$", "", name.lower())  # the state it is registered in: "INC / MA", "CORP/OH/"
    name = squash(re.sub(r"[^\w&/ ]", " ", re.sub(r"[.'’]", "", name.lower())))
    while (short := TAIL.sub("", name).strip()) and short != name:
        name = short
    return name.replace("&", " and ").replace("  ", " ")


def typed_names(query: str) -> list[list[str]]:
    """The names in a question, each in the forms to look for: "Per Costco's FY2021 Form 10-K" -> [["costcos", "costco"]]."""
    text = re.sub(r"\b(?:FY|Q)\s?['’]?\d+\b|(?<![\w-])\d[\d,.]*(?![\w-])", " | ", FORM.sub(" | ", query))
    names, run = [], []
    for w in [*re.findall(r"[^\s,;:()\"“”?!|/]+|[,;:()|?!/]", text), "|"]:
        bare = re.sub(r"['’]s$", "", w.strip(".'’"))
        if re.search(r"[A-Z]", w) and bare.lower().strip(".") not in OF_REPORTS:
            run.append(w)
            if not re.search(r"['’]s?$", w):  # with "'s" the name ends
                continue
        elif w in ("&", "and", "of") and run and run[-1] not in ("&", "and", "of"):  # "of Merck and of Pfizer" are two
            run.append(w)
            continue
        while run and run[-1] in ("&", "and", "of"):
            run.pop()
        if run:
            whole = " ".join(run)
            names.append(list(dict.fromkeys(n for n in (_plain(whole), _plain(re.sub(r"['’]s$", "", whole))) if n)))  # McDonald's is McDonalds, Costco's is Costco
        run = []
    return names


def _date_wanted(query: str) -> str | None:
    dates = [d for m in re.finditer(r"[A-Z][a-z]+\.? \d{1,2},? \d{4}|\d{1,2} [A-Z][a-z]+ \d{4}|\d{4}-\d\d-\d\d", query) if (d := find_date(m[0]))]
    return max(dates, default=None)


def _year_wanted(query: str) -> int | None:
    if m := re.search(r"\b(?:fy|fiscal(?: year)?)\s?'?(\d{4}|\d\d)\b", query, re.I):
        return int(m[1]) if len(m[1]) == 4 else 2000 + int(m[1])
    years = [int(y) for y in re.findall(r"\b((?:19|20)\d\d)\b", query)]
    return max(years, default=None)


class Filings:
    def __init__(self, fetcher):
        self.fetcher = fetcher
        self.names: dict[str, tuple[int, str]] = {}  # plain name -> (company number, listed name)
        self.tickers: dict[str, tuple[int, str]] = {}
        self.lists: dict[int, list[dict]] = {}
        self.lock = asyncio.Lock()

    async def _json(self, url: str, timeout: float = 12):
        reply = await self.fetcher.get(url, timeout=timeout)
        if reply.status != 200:
            raise RuntimeError(f"HTTP {reply.status}")
        return json.loads(reply.text())

    async def load_names(self):
        """The SEC's list of companies, kept on disk for a week."""
        async with self.lock:
            if self.names:
                return
            data = None
            if CACHE.exists() and time.time() - CACHE.stat().st_mtime < 7 * 86400:
                try:
                    data = json.loads(CACHE.read_text())
                except ValueError:
                    data = None
            if not data:
                data = [[v["cik_str"], v["ticker"], v["title"]] for v in (await self._json(f"{SEC}/files/company_tickers.json")).values()]
                try:
                    CACHE.parent.mkdir(exist_ok=True)
                    part = CACHE.with_suffix(f".{os.getpid()}")
                    part.write_text(json.dumps(data))
                    part.replace(CACHE)
                except OSError:
                    pass
            for number, ticker, title in data:  # the largest companies come first, so they keep the name
                self.names.setdefault(_plain(title), (number, title))
                self.tickers.setdefault(ticker, (number, title))

    def company(self, query: str) -> tuple[int, str] | None:
        text = f" {_plain_words(query)} | {_plain_words(re.sub(r"['’]", "", query))} | {_plain_words(re.sub(r"\bCorporation\b", "Corp", query))} "  # Nike's is Nike, but McDonald's is McDonalds
        found = [(len(name), name, who) for name, who in self.names.items() if len(name) > 1 and f" {name} " in text]
        rest = FORM.sub(" ", re.sub(r"\b(?:FY|SEC|Form)\b|\bFY(?=\d)", " ", query))
        cased = bool(re.search(r"[A-Z]", rest[1:]) or re.match(r"\W*[A-Z]", rest))
        # Names of several words first. Of the others the earliest: "Microsoft Intelligent Cloud" is about Microsoft, not Intelligent Group.
        for _, name, who in sorted(found, key=lambda f: (0, -f[0]) if " " in f[1] else (1, text.index(f" {f[1]} "), -f[0])):
            # "dividends paid" is not about PAID Inc: a name is written like a name, unless the whole question is in small letters.
            if cased and not any(re.search(r"[A-Z0-9]", m[0]) for m in re.finditer(rf"\b{re.escape(name.split(' ')[0])}", re.sub(r"[.'’]", "", query), re.I)) and who[1][:1].isupper():
                continue  # but "lululemon athletica" and "monday.com" write themselves small
            # A company called "Target" must be written like a name, and not be an ordinary word of the question.
            if " " in name or (name not in COMMON and len(name) > 3) or re.search(rf"\b{re.escape(name)}(?:'s|’s|,? (?:Inc|Corp|Corporation|Co|Company|Companies|Incorporated)\b)", query, re.I) and re.search(rf"\b{re.escape(name.capitalize())}\b", query) \
                    or re.match(rf"\W*(?:what (?:was|were|is) |per )?(?:the )?{re.escape(name.capitalize())}\b", query) or re.search(rf"\b{re.escape(name.upper())}\b", query):
                return who
        by_ticker = lambda w: w in self.tickers and not FORM.fullmatch(w) and w.lower() not in OF_REPORTS and (FORM.search(query) or w not in INSTITUTIONS)
        for forms in typed_names(query):
            for form in forms if FORM.search(query) or forms[-1].upper() not in INSTITUTIONS else ():
                if who := self._short_for(form, bool(re.search(rf"\b{re.escape(form.upper())}\b", query)) and by_ticker(form.upper())):
                    return who
        if who := next((self.tickers[m[0]] for m in re.finditer(r"\b[A-Z]{2,5}\b", query) if by_ticker(m[0])), None):
            return who
        leads = [forms[-1].split()[0] for forms in typed_names(query)] if FORM.search(query) else []  # "Meta Reality Labs operating loss, 10-K": only companies file one, so the first word names it
        return next((who for w in leads if len(w) > 3 and (who := self._short_for(w, False))), None)

    def _short_for(self, form: str, ticker: bool) -> tuple[int, str] | None:
        """The largest company that people mean by this: Costco for Costco Wholesale, Disney for Walt Disney, AMD by its ticker."""
        form = KNOWN_AS.get(form, form)
        if len(form) < 2:
            return None
        if form in self.names:
            return self.names[form]
        if ticker:  # "ROSS" is somebody else than Ross
            return self.tickers[form.upper()]
        first, *more = form.split()
        if not more and (form in COMMON or len(form) < 3):
            return None
        together = form.replace(" ", "")
        for fits in (lambda n: n.startswith(f"{form} "), lambda n: len(together) > 6 and n.replace(" ", "").startswith(together), lambda n: len(form) > 4 and n.endswith(f" {form}"),
                     lambda n: more and first not in COMMON and n.startswith(f"{first} ") and all(any(len(a) > 2 < len(b) and (a.startswith(b) or b.startswith(a)) for b in n.split()[1:]) for a in more)):  # Delta Airlines is listed as Delta Air Lines
            if who := next((who for n, who in self.names.items() if fits(n)), None):
                return who
        return None

    async def _by_typing(self, query: str) -> tuple[int, str] | None:
        """Companies that are no longer listed are missing from the list above, but not from the search box."""
        for name in [forms[-1] for forms in typed_names(query)][:2]:
            if len(name) < 4 or name in COMMON:
                continue
            found = await self._json(f"https://efts.sec.gov/LATEST/search-index?keysTyped={quote(name)}", 6)
            for hit in found["hits"]["hits"][:3]:
                entity = re.sub(r"\s*\(.*", "", hit["_source"]["entity"])
                if f"{_plain(entity)} ".startswith(f"{name} "):
                    return int(hit["_id"]), entity
        return None

    async def _by_search(self, number: int, since: str, forms: str = "10-K,10-K405,20-F,40-F") -> list[dict]:
        """The reports of one kind that a company filed around a date, from the search over all filings."""
        since = since or f"{time.gmtime().tm_year - 2}-01-01"
        found = await self._json(f"https://efts.sec.gov/LATEST/search-index?q=%22{'quarterly' if forms == '10-Q' else 'annual'}%20report%22&forms={forms}&ciks={number:010d}"
                                 f"&dateRange=custom&startdt={since}&enddt={int(since[:4]) + 2}-03-31")
        rows = [(h["_id"].partition(":"), h["_source"]) for h in found["hits"]["hits"]]
        rows = [{"form": s["file_type"], "period": s["period_ending"] or "", "filed": s["file_date"], "id": i, "doc": doc} for (i, _, doc), s in rows
                if s["file_type"] in forms.split(",")]
        return sorted(rows, key=lambda r: r["filed"], reverse=True)

    async def _list(self, number: int, since: str, quarter: bool = False) -> list[dict]:
        """A company's periodic reports, newest first, going back far enough to hold the date asked for."""
        if number not in self.lists:
            try:
                self.lists[number] = [await self._json(f"https://data.sec.gov/submissions/CIK{number:010d}.json")]
            except Exception:  # the list is refusing us or out of order; the search is a service of its own
                return await self._by_search(number, since, "10-Q" if quarter else "10-K,10-K405,20-F,40-F")
        book = self.lists[number]
        first = book[0]["filings"]
        if since and (not first["recent"]["filingDate"] or first["recent"]["filingDate"][-1] > since):
            older = [f["name"] for f in first["files"] if f["filingTo"] >= since]
            if len(older) > 3:  # banks file thousands of papers a year, so ask for the annual reports alone
                return await self._by_search(number, since)
            older = [n for n in older if n not in [b.get("name") for b in book[1:]]]
            for name, page in zip(older, await asyncio.gather(*(self._json(f"https://data.sec.gov/submissions/{n}") for n in older))):
                book.append({"name": name, "rows": page})
        out = []
        for r in [first["recent"], *(b["rows"] for b in book[1:])]:
            out += [{"form": f, "period": p, "filed": d, "id": a, "doc": x} for f, p, d, a, x in
                    zip(r["form"], r["reportDate"], r["filingDate"], r["accessionNumber"], r["primaryDocument"]) if re.fullmatch(r"(?:10-K|10-Q|20-F|40-F)(?:405|/A)?", f) and x]
        return out

    async def look_up(self, query: str) -> list[Hit]:
        form, asked = FORM.search(query), None
        if not form and not ANNUAL.search(query):
            return []
        query = "".join(c for c in normalize("NFD", query) if not combining(c))  # Estée Lauder is listed as Estee Lauder
        try:
            await self.load_names()
            who = self.company(query) or await self._by_typing(query)
            if not who:
                return []
            last, before = UNTIL_THEN.get(who[0], ("", 0))
            if (_date_wanted(query) or f"{_year_wanted(query) or 9999}-12-31") <= last:
                who = before, who[1]
            quarter = not form and QUARTER.search(query) or form and form[1].lower().replace("-", "") == "10q"
            day, year = _date_wanted(query), _year_wanted(query)
            listed = await self._list(who[0], f"{day[:4] if day else year}-01-01" if day or year else "", bool(quarter))
            kinds = ("10-Q",) if quarter else ("10-K", "10-K405", "20-F", "40-F")
            rows = [r for r in listed if r["form"] in kinds] or [r for r in listed if not r["form"].endswith("/A")]
            asked = await self._pick(rows, day, year, bool(quarter), query, who[0])
        except Exception:
            return []  # the web search is still running
        if not asked:
            return []
        folder = f"{SEC}/Archives/edgar/data/{who[0]}/{asked['id'].replace('-', '')}"
        name = re.sub(r"\s*/\s?\w+/?$", "", who[1])
        title = f"{name} {asked['form']}, period ended {asked['period'] or asked['filed']}"
        why = f"The original {asked['form']}, as filed with the SEC"
        hits = [Hit(f"{folder}/{asked['doc']}", title, "", asked["filed"], 0, sure=why)]
        page, exhibit = await asyncio.gather(self._statement(folder, query), self._exhibit(folder, asked["id"], query))
        if exhibit:  # some companies put the statements in the annual report they attach
            hits.insert(0, Hit(f"{folder}/{exhibit}", f"{title}: annual report (Exhibit 13)", "", asked["filed"], 0,
                               sure=f"The annual report attached to the {asked['form']}, with the financial statements"))
        if page:
            hits.append(Hit(f"{folder}/{page[0]}", f"{title}: {page[1]}", "", asked["filed"], 0, sure=f"The {page[1].lower()} on its own page, from the same filing"))
        return hits

    async def _exhibit(self, folder: str, number: str, query: str) -> str | None:
        """The file of the filing that is its Exhibit 13, the annual report to shareholders. Its name can be anything, its type is on the SEC's index page."""
        if not any(re.search(ask, query, re.I) for ask, _ in [*STATEMENTS, *WHERE]):
            return None
        try:
            index = await self.fetcher.get(f"{folder}/{number}-index.htm", timeout=5)
            rows = [[squash(re.sub(r"<[^>]+>|&nbsp;", " ", c)) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)] for r in re.split(r"<tr\b", index.text())]
            reports = [(int(r[4]), r[2].split()[0]) for r in rows if len(r) == 5 and r[4].isdigit() and re.fullmatch(r"EX-13(?:\.\w+)?", r[3]) and re.match(r"\S+\.(?:html?|txt)\b", r[2])]
            if index.status == 200 and any(len(r) == 5 for r in rows):
                return max(reports)[1] if reports else None  # in several parts, the statements with their notes are the longest
        except Exception:
            pass
        try:
            files = [f["name"] for f in (await self._json(f"{folder}/index.json", 5))["directory"]["item"]]
        except Exception:
            return None
        return next((f for f in files if re.search(r"ex(?:hibit)?[-_]?(?:x)?13(?:[-_.]?[01])?(?:[-_.a-z][\w-]*)?\.htm$", f, re.I) and not re.search(r"ex(?:hibit)?[-_]?13(?:[2-9]|a(?!nn))", f, re.I)), None)

    async def _statement(self, folder: str, query: str) -> tuple[str, str] | None:
        """Newer filings also publish each statement as a small page of its own."""
        want = next((found for ask, found in STATEMENTS if re.search(ask, query, re.I)), None) or next((found for item, found in WHERE if re.search(item, query, re.I)), None)
        if not want:
            return None
        try:
            text = (await self.fetcher.get(f"{folder}/FilingSummary.xml", timeout=5)).text()
        except Exception:
            return None
        for m in re.finditer(r"<Report\b.*?</Report>", text, re.S):
            name, file = re.search(r"<ShortName>(.*?)</ShortName>", m[0], re.S), re.search(r"<HtmlFileName>(R\d+\.htm)<", m[0])
            if name and file and re.search(want, name[1], re.I) and not re.search(r"parenthetical|detail|policies|polic|tables?\)", name[1], re.I):
                return file[1], squash(name[1].replace("&amp;", "&")).title()
        return None

    async def _pick(self, rows, day, year, quarter, query, number) -> dict | None:
        if not rows:
            return None
        if day and (same := [r for r in rows if r["period"][:7] == day[:7]]):
            return same[0]
        if quarter:
            m = QUARTER.search(query)
            n = int(m[1]) if m and m[1] else ["first", "second", "third", "fourth"].index(m[2].lower()) + 1 if m and m[2] else None
            of_year = sorted((r for r in rows if not year or r["period"].startswith(str(year))), key=lambda r: r["period"])
            return of_year[n - 1] if n and len(of_year) >= n else of_year[-1] if of_year else rows[0]
        if not year:
            return rows[0]
        # A year that ends in January may be called by either year. The filing itself says which.
        close = [r for r in rows if r["period"][:4] == str(year) and r["period"][5:7] > "02"] + [r for r in rows if r["period"][:7] in (f"{year}-01", f"{year}-02", f"{year + 1}-01", f"{year + 1}-02")]
        if len(close) < 2:
            return (close or [r for r in rows if r["filed"].startswith(str(year))] or [None])[0]
        early = min(close, key=lambda r: r["period"])
        late = max(close, key=lambda r: r["period"])
        if early["period"][5:7] > "02":
            return early
        folder = f"{SEC}/Archives/edgar/data/{number}/{early['id'].replace('-', '')}"
        stated, report = await asyncio.gather(self.fetcher.get(f"{folder}/R1.htm", timeout=9), self.fetcher.get(f"{folder}/{early['doc']}", timeout=9), return_exceptions=True)
        if not isinstance(stated, Exception) and (m := re.search(r"Document Fiscal Year Focus.{0,400}?>\s*((?:19|20)\d\d)\s*<", stated.text(), re.S)) and int(m[1]) == year:
            return early
        if isinstance(report, Exception):
            return late
        # Some companies fill that field in differently, but the report's own words settle it.
        last, this = (len(re.findall(rf"\bfiscal(?:&#160;|&nbsp;|\s)+(?:year(?:&#160;|&nbsp;|\s)+)?{y}\b", report.text(), re.I)) for y in (year - 1, year))
        return early if this >= 10 and this > last * 0.5 else late


def _plain_words(query: str) -> str:
    text = re.sub(r"['’]s\b", "", query.lower()).replace(".com", " com").replace("j.p. morgan", "jpmorgan")
    return squash(re.sub(r"[^\w/ ]", " ", re.sub(r"[.'’]", "", text.replace("&", " and "))))
