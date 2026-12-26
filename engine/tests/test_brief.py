"""What an agent is sent is short, in the order asked for, and holds the fact."""
import json

from flame.cases import CASE, is_ruling, plain_law
from flame.editions import Editions
from flame.ledger import line_items
from flame.page import DATELINE, _events
from flame.people import ties
from flame.reference import phrases
from flame.releases import Releases, series_in
from flame.rows import named_rows
from flame.text import words
from test_blockers import find, read

CASH = ("BALANCE SHEETS", """BALANCE SHEETS
(In millions) | June 30, 2023 | June 30, 2022
Cash and cash equivalents | $ 34 | $ 13
Short-term investments | 76 | 90
Total cash, cash equivalents, and short-term investments | 110 | 103
Total current assets | 184 | 169
Total assets | 411 | 364""")


def test_both_lines_asked_for_beat_the_line_that_adds_them_up():
    assert line_items([CASH], "Balance Sheets Cash and cash equivalents Short-term investments 2023 2022") == [(0, [0, 1])]
    assert line_items([CASH], "Consolidated Balance Sheets total current assets June 30, 2023") == [(0, [3])]


def test_the_older_release_comes_first_when_it_is_the_one_asked_for():
    pick = Releases(None, None).choose
    releases = [{"name": n, "releaseDate": d} for n, d in (("3.4", "2024-12-25"), ("3.3", "2023-12-25"), ("3.2", "2022-12-25"))]
    names = lambda q: [r["name"] for r in pick(q, releases)]
    assert names("newest Ruby 3.x series release as of January 31 2025") == ["3.4", "3.3"]
    assert names("previous to newest Ruby 3.x series release as of January 31 2025") == ["3.3", "3.4"]
    assert names("the two newest Ruby series and their releases") == ["3.4", "3.3"]


def test_a_publishers_own_list_gives_each_series_its_first_day():
    listed = {r["name"]: r["releaseDate"] for r in series_in("Date | Version\n2025-06-06 | 3.50.1\n2025-05-29 | 3.50.0\n2025-02-18 | 3.49.1\n2025-02-06 | 3.49.0")}
    assert listed == {"3.50": "2025-05-29", "3.49": "2025-02-06"}


def test_article_names_are_read_off_the_question():
    assert "2010 United States census" in phrases("2010 United States census state rankings Michigan population 2010 compared to preceding census")
    assert "2000 Summer Olympics medal table" in phrases("2000 Sydney Summer Olympics overall medal table Ukraine total medals country row")


def test_the_table_of_the_year_asked_about_wins():
    old = ("Population", "Province | Population 2016 | Change\nOntario | 13,448 | 596\nYukon | 35 | 2\nManitoba | 1,278 | 70")
    new = ("Growth", "Name | 2021 census | 2016 census | Change\nOntario | 14,223 | 13,448 | +5%\nYukon | 40 | 35 | +12%\nManitoba | 1,342 | 1,278 | +5%")
    q = "2016 Canadian census population by province Manitoba population change"
    assert named_rows([old], q, "2016 Canadian census")[0] > named_rows([new], q, "Population of Canada by province")[0]
    assert named_rows([("Bridge", "Old Bridge | Old Bridge\nDesigner | Ada Stone\nOpened | 1901\nManitoba | 3")], q, "Old Bridge") is None  # a fact box has no column names


def test_a_judgment_is_searched_in_its_own_words():
    q = words("indigent defendant fair trial counsel supplied orthodoxy")
    said = plain_law([words("too poor to hire a lawyer, cannot be assured a fair trial unless counsel is provided"), words("what shall be orthodox")], q)
    assert {"indigent", "counsel", "suppli", "fair", "trial"} <= set(said[0]) and "orthodoxy" in said[1]


def test_a_courts_teaching_page_is_not_its_ruling():
    case = CASE.search("Gideon v. Wainwright 372 U.S. 335 (1963)")
    assert is_ruling("https://static.case.law/us/372/html/0335-01.html", "GIDEON v. WAINWRIGHT", "x" * 5000, case)
    assert not is_ruling("https://www.uscourts.gov/educational-resources/facts-and-case-summary-gideon-v-wainwright", "Facts and Case Summary - Gideon v. Wainwright", "x" * 5000, case)


def test_the_year_of_what_is_asked():
    assert _events("Statue of Liberty dedication year history") == ("dedica",) and _events("Harvard University year founded") == ("found",)
    assert not ties("Harvard University year founded history") and ties("founder of Harvard University")
    assert DATELINE.search("Dmitri Shuralyov, on behalf of the Go team\n13 August 2024") and not DATELINE.search("On August 13, 2024 we shipped it.")


def test_one_question_costs_little(call, site):
    results = find(call, site, "how many uploads per minute")
    seen, got = read(call, site + "/api", "how many uploads per minute")
    assert len(seen["outline"]) <= 5 and all(len(s["title"]) <= 80 for s in seen["outline"])
    assert all(len(json.dumps(r)) < 520 for r in results), results
