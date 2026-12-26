"""Company reports: go straight to the original filing in the SEC's public index, instead of pages that copy figures from it."""
import asyncio
import json
import os
import re
import time
from pathlib import Path

from .ledger import STATEMENTS, WHERE
from .text import clip, find_date, squash
from .web import Hit

SEC = "https://www.sec.gov"
FORM = re.compile(r"\b(?:form\s+)?(10-?k|10-?q|20-?f|40-?f)\b(?:/a)?", re.I)
ANNUAL = re.compile(r"\bannual report\b|\bfiscal(?: year)?\s*(?:19|20)\d\d\b|\bfy\s?'?\d\d(?:\d\d)?\b|\b(?:balance sheets?|(?:income|cash flow|financial) statements?|statements? of (?:financial position|operations|income|earnings|cash flows?))\b", re.I)
QUARTER = re.compile(r"\bq([1-4])\b|\b(first|second|third|fourth)[- ]quarter\b", re.I)
TAIL = re.compile(r"(?:[\s,]+(?:inc|incorporated|corp|corporation|co|company|companies|ltd|limited|plc|llc|lp|sa|nv|ag|se|the|group|holdings?|trust|&|and|/?new/?|/\w{2,3}/?|cl(?:ass)? [a-c]|com))+\.?$", re.I)
COMMON = set("target block gap visa ball match key box snap best first general american national united global data energy capital financial open report total net change shell apple progressive "
             "southern dollar public service state street western digital prudential principal annual form fiscal income equity assets cash year".split())
CACHE = Path(__file__).parent.parent / "logs" / "sec-companies.json"


def _plain(name: str) -> str:
    name = squash(re.sub(r"[^\w&/ ]", " ", re.sub(r"[.'’]", "", name.lower())))
    while (short := TAIL.sub("", name).strip()) and short != name:
        name = short
    return name.replace("&", " and ").replace("  ", " ")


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
        text = f" {_plain_words(query)} | {_plain_words(re.sub(r"['’]", "", query))} "  # Nike's is Nike, but McDonald's is McDonalds
        found = [(len(name), name, who) for name, who in self.names.items() if len(name) > 1 and f" {name} " in text]
        rest = FORM.sub(" ", re.sub(r"\b(?:FY|SEC|Form)\b|\bFY(?=\d)", " ", query))
        cased = bool(re.search(r"[A-Z]", rest[1:]) or re.match(r"\W*[A-Z]", rest))
        # Names of several words first. Of the others the earliest: "Microsoft Intelligent Cloud" is about Microsoft, not Intelligent Group.
        for _, name, who in sorted(found, key=lambda f: (0, -f[0]) if " " in f[1] else (1, text.index(f" {f[1]} "), -f[0])):
            # "dividends paid" is not about PAID Inc: a name is written like a name, unless the whole question is in small letters.
            if cased and not any(re.search(r"[A-Z0-9]", m[0]) for m in re.finditer(rf"\b{re.escape(name.split(' ')[0])}", re.sub(r"[.'’]", "", query), re.I)):
                continue
            # A company called "Target" must be written like a name, and not be an ordinary word of the question.
            if " " in name or (name not in COMMON and len(name) > 3) or re.search(rf"\b{re.escape(name)}(?:'s|’s|,? (?:Inc|Corp|Co)\b)", query, re.I) and re.search(rf"\b{re.escape(name.capitalize())}\b", query) \
                    or re.match(rf"\W*(?:what (?:was|were|is) |per )?(?:the )?{re.escape(name.capitalize())}\b", query) or re.search(rf"\b{re.escape(name.upper())}\b", query):
                return who
        for m in re.finditer(r"\b[A-Z]{2,5}\b", query):
            if m[0] in self.tickers and not FORM.fullmatch(m[0]) and m[0] not in ("FY", "PP", "SEC", "US", "USD", "CEO", "CFO", "EPS", "IT", "AI", "ACL"):
                return self.tickers[m[0]]
        lead = re.match(r"\W*(?:what (?:was|were|is) )?([A-Z][\w-]{3,})", re.sub(r"['’]s?\b", "", query))
        if lead and lead[1].lower() not in COMMON:  # "Meta" for Meta Platforms, "Delta" for Delta Air Lines: the largest that starts so
            return next((who for name, who in self.names.items() if name.startswith(f"{lead[1].lower()} ")), None)
        return None

    async def _by_typing(self, query: str) -> tuple[int, str] | None:
        """Companies that are no longer listed are missing from the list above, but not from the search box."""
        query = re.sub(r"\b(?:FY|Q)?\s?\d+\b", " ", query)
        lead = re.findall(r"[A-Z][\w&.'’-]*(?:\s+(?:&\s+)?[A-Z][\w&.'’-]*)*", re.sub(FORM, " ", query))
        for name in lead[:2]:
            name = re.sub(r"['’]s$", "", re.sub(r"\b(?:FY|Form|Per|What|How|SEC|Consolidated|Annual|Fiscal)\w*\b", " ", name)).strip()
            if len(name) < 4 or _plain(name) in COMMON:
                continue
            found = await self._json(f"https://efts.sec.gov/LATEST/search-index?keysTyped={name.replace('&', '%26').replace(' ', '%20')}", 6)
            for hit in found["hits"]["hits"][:3]:
                entity = re.sub(r"\s*\(.*", "", hit["_source"]["entity"])
                if f"{_plain(entity)} ".startswith(f"{_plain(name)} "):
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
        try:
            await self.load_names()
            who = self.company(query) or await self._by_typing(query)
            if not who:
                return []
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
        why = f"The original {asked['form']} that {clip(name, 60)} filed with the SEC on {asked['filed']}, for the period ended {asked['period']}"
        hits = [Hit(f"{folder}/{asked['doc']}", title, "", asked["filed"], 0, sure=why)]
        page, exhibit = await asyncio.gather(self._statement(folder, query), self._exhibit(folder, query))
        if exhibit:  # some companies put the statements in the annual report they attach
            hits.insert(0, Hit(f"{folder}/{exhibit}", f"{title}: annual report (Exhibit 13)", "", asked["filed"], 0,
                               sure=f"The annual report attached to {clip(name, 60)}'s {asked['form']} as Exhibit 13, which holds its financial statements"))
        if page:
            hits.append(Hit(f"{folder}/{page[0]}", f"{title}: {page[1]}", "", asked["filed"], 0, sure=f"The {page[1].lower()} on its own page, from the same filing"))
        return hits

    async def _exhibit(self, folder: str, query: str) -> str | None:
        if not any(re.search(ask, query, re.I) for ask, _ in [*STATEMENTS, *WHERE]):
            return None
        try:
            files = [f["name"] for f in (await self._json(f"{folder}/index.json", 5))["directory"]["item"]]
        except Exception:
            return None
        return next((f for f in files if re.search(r"ex(?:hibit)?[-_]?(?:x)?13(?:[-_.]?[01])?(?:[-_.x][\w-]*)?\.htm$", f, re.I) and not re.search(r"ex(?:hibit)?[-_]?13[2-9a]", f, re.I)), None)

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
