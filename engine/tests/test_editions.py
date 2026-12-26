"""Things that come out every year: which edition is meant, which one a page is about, and who brings it out."""
import asyncio
import json
from datetime import date

import pytest

from flame.editions import Editions, by_year, edition_of, looks_back, stages
from flame.fetch import Reply
from flame.filings import Filings, _plain, typed_names

NOW = date.today().year


@pytest.mark.parametrize("query, back", [
    ("Pond survey number of ducks edition before the most recent", True),
    ("Pond Prize winner of the year before the most recent official", True),
    ("mileage rate for ponds of the year before the current one", True),
    ("Pond Board statement before the most recent target rate", True),
    ("second most recent Pond report", True),
    ("most recent Pond report", False),
    ("the two most recent Pond reports, this and the previous edition, both", False),
    ("Pond report 2019 and the edition before", False),  # it names the year
])
def test_the_one_before_the_newest(query, back):
    assert looks_back(query) is back


def test_the_newest_is_searched_by_its_year():
    assert by_year("most recent Pond survey number of ducks") == [f"Pond survey number of ducks {NOW}", f"Pond survey number of ducks {NOW - 1}"]
    assert by_year("Pond survey number of ducks edition before the most recent")[0] == f"Pond survey number of ducks {NOW - 1}"
    assert by_year("Pond survey 2019") == [] and by_year("how deep is a pond") == []


@pytest.mark.parametrize("title, path, year", [
    ("Pond Survey 2025 | Pond", "/survey", 2025),
    ("Duck counts, 1997 to 2025", "/counts", 0),  # all of them
    ("Pond Prize - Summary", "/prizes/2025/summary/", 2025),
    ("Pond news", "/2025/04/12/news", 0),  # when it was written, not what it is about
    ("Pond is 2025 ducks strong", "/x", 2025),
    ("Pond", "/x", 0),
])
def test_the_edition_a_page_is_about(title, path, year):
    assert edition_of(title, f"https://pond.org{path}") == year


def test_the_edition_asked_about_comes_first():
    pages = [(f"https://pond.org/survey/{y}", f"Pond Survey {y}", f"{y}-05-01", True, 0.8) for y in (NOW, NOW - 1, NOW - 4)]
    better = lambda q: max((s := stages(q, pages)), key=lambda i: s[i][0])
    assert better("most recent Pond survey") == 0 and better("Pond survey edition before the most recent") == 1
    assert stages("Pond survey", pages) == {}
    soon = [*pages, (f"https://blog.example/{NOW}", f"What to expect from the {NOW} Pond Survey", f"{NOW}-01-01", False, 0.9)]
    assert 3 not in stages("most recent Pond survey", soon)


def test_statements_that_come_out_several_times_a_year():
    pages = [(f"https://board.gov/press/{d}", "Board issues Pond statement", f"{NOW - 1}-{d}", True, 0.8) for d in ("12-10", "10-29", "09-17")]
    newest, before = stages("most recent Board Pond statement", pages), stages("Board Pond statement before the most recent", pages)
    assert max(newest, key=lambda i: newest[i][0]) == 0 and max(before, key=lambda i: before[i][0]) == 1


def test_proceedings_are_found_without_the_list_of_editions():
    there = {f"https://aclanthology.org/{y}.acl-long.0.pdf" for y in range(NOW - 3, NOW)}  # this year's is not out yet

    class Site:
        async def get(self, url, session=None, timeout=None, method="GET"):
            if "/venues/" in url:
                raise RuntimeError("no answer")
            assert method == "HEAD"
            return Reply(url, 200 if url in there else 404, {}, b"")
    hits = asyncio.run(Editions(Site()).look_up("most recent ACL main conference proceedings front matter: papers accepted"))
    assert hits[0].url.endswith(f"/{NOW - 1}.acl-long.0.pdf") and "the newest edition" in hits[0].sure


# ---------------------------------------------------------------- whose report

COMPANIES = ["Alphabet Inc.", "BANK OF AMERICA CORP /DE/", "COSTCO WHOLESALE CORP /NEW", "Meta Platforms, Inc.", "Walt Disney Co", "DELTA AIR LINES, INC.", "MCDONALDS CORP", "TARGET CORP", "ROSS STORES, INC.", "LOWES COMPANIES INC",
             "WORLD KINECT CORP", "CITY HOLDING CO", "NEW YORK TIMES CO", "FEDERAL REALTY INVESTMENT TRUST", "INTERNATIONAL BUSINESS MACHINES CORP", "Rossful Acquisition Corp", "CMS ENERGY CORP", "Dow Inc.", "Block, Inc."]


@pytest.fixture
def filings():
    f = Filings(None)
    f.names = {_plain(n): (i, n) for i, n in enumerate(COMPANIES)}
    f.tickers = {"ROSS": (15, "Rossful Acquisition Corp"), "CMS": (16, "CMS ENERGY CORP"), "IBM": (14, "INTERNATIONAL BUSINESS MACHINES CORP")}
    return f


@pytest.mark.parametrize("name, company", [("Costco", "COSTCO WHOLESALE CORP /NEW"), ("Disney", "Walt Disney Co"), ("McDonald's", "MCDONALDS CORP"), ("Lowe's", "LOWES COMPANIES INC"), ("Delta Airlines", "DELTA AIR LINES, INC."),
                                           ("Target", "TARGET CORP"), ("Ross", "ROSS STORES, INC."), ("Google", "Alphabet Inc."), ("IBM", "INTERNATIONAL BUSINESS MACHINES CORP"), ("Dow", "Dow Inc."), ("Square", "Block, Inc.")])
@pytest.mark.parametrize("way", ["Per {}'s FY2021 Form 10-K Consolidated Balance Sheets, what were total assets?", "In its FY2021 10-K, what total current assets did {} report?", "{} FY2021 Form 10-K Consolidated Balance Sheets goodwill",
                                 "According to {}'s fiscal 2021 annual report, what was goodwill?"])
def test_a_company_by_the_name_people_use(filings, name, company, way):
    query = way.replace("{}'s", "{}").format(name) if name.endswith("'s") else way.format(name)
    assert (filings.company(query) or (0, None))[1] == company


@pytest.mark.parametrize("query", ["World Bank annual report 2021 commitments", "Bank of England annual report 2021 balance sheet", "Federal Reserve balance sheet total assets 2022", "New York City annual financial report fiscal 2021",
                                   "International Energy Agency annual report 2022", "CMS annual report 2021 total spending", "What was the U.S. federal deficit in fiscal 2021?"])
def test_a_report_of_somebody_else_is_no_companys(filings, query):
    assert filings.company(query) is None


def test_the_names_in_a_question():
    assert typed_names("Per Costco's FY2021 Form 10-K Consolidated Balance Sheets, what were total assets?") == [["costcos", "costco"]]
    assert typed_names("goodwill of Procter & Gamble and of Merck in 2021") == [["procter and gamble"], ["merck"]]
