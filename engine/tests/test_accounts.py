"""The lines of a financial statement, whatever a company calls them."""
import pytest

from flame import accounts
from flame.filings import _plain

SHEET = ("Consolidated Balance Sheets", "\n".join([
    "(In millions) | December 31, 2031 | December 31, 2030", "Cash and cash equivalents | $410 | $388", "Merchandise inventories | 77 | 70", "Total current assets | 900 | 850",
    "Premises and equipment, net | 1,204 | 1,177", "Goodwill | 55 | 55", "Total assets | $2,300 | $2,210", "Accounts payable | 95 | 91", "Long-term debt, less current portion | 640 | 655",
    "Total liabilities | 1,410 | 1,380", "Accumulated deficit | (120) | (133)", "Total Quack Boats stockholder's equity | 880 | 822", "Total equity | 890 | 830"]))
INCOME = ("Consolidated Statements of Operations", "\n".join([
    "(In millions) | 2031 | 2030", "Operating revenues and other", "Boats | 700 | 650", "Repairs | 90 | 80", "Total | 790 | 730", "Cost of sales | 400 | 390", "Income taxes | 30 | 28", "Net income | 61 | 58"]))
NOTE = ("NOTE 6. OTHER ASSETS", "| December 31, 2031 | December 31, 2030\nIntangible assets | 41 | 44\nDeposits | 6 | 5\nTotal | 47 | 49")
SUMMARY = ("Summarized Combined Balance Sheet", "| December 31, 2031 | December 31, 2030\nInventories | 9 | 8\nTotal current assets | 20 | 19\nTotal assets | 60 | 58\nTotal liabilities | 31 | 30\nTotal equity | 29 | 28")
OTHERS = ("Quack Boats Finance, LLC / Consolidated Balance Sheets", SHEET[1].replace("| 77 |", "| 12 |"))


def lines(tables, query, whose="Quack Boats Inc.", **how):
    return [(tables[n][0], tables[n][1].split("\n")[1:][r].split(" | ")[0]) for n, rows in accounts.statement_rows(tables, query, whose, **how) for r in rows]


@pytest.mark.parametrize("asked, row", [
    ("Property, plant and equipment, net", "Premises and equipment, net"), ("inventory", "Merchandise inventories"), ("Retained earnings", "Accumulated deficit"),
    ("Long-term debt", "Long-term debt, less current portion"), ("Cash and cash equivalents", "Cash and cash equivalents"), ("total current assets", "Total current assets")])
def test_a_line_is_found_under_the_name_the_company_gives_it(asked, row):
    assert lines([SHEET], f"Quack Boats FY2031 Form 10-K Consolidated Balance Sheets {asked} as of December 31, 2031") == [(SHEET[0], row)]


def test_the_owners_part_of_equity_comes_with_the_whole():
    got = lines([SHEET], "Quack Boats 2031 annual report Consolidated Balance Sheets Total shareholders' equity December 31 2031")
    assert [r for _, r in got] == ["Total Quack Boats stockholder's equity", "Total equity"]


def test_a_total_is_named_by_the_heading_above_it():
    assert lines([SHEET, INCOME], "Quack Boats 2031 annual report Consolidated Statements of Income Total revenues fiscal year ended December 31, 2031") == [(INCOME[0], "Total")]


def test_a_line_the_statement_lacks_is_taken_from_the_notes():
    query = "Quack Boats 2031 annual report Consolidated Balance Sheets Accounts payable Intangible assets December 31 2031 December 31 2030"
    assert lines([SHEET, NOTE], query) == [(SHEET[0], "Accounts payable"), (NOTE[0], "Intangible assets")]
    assert lines([SHEET, NOTE], query, strict=True) == []


def test_the_companys_own_statement_is_used_and_not_a_part_of_it():
    query = "Quack Boats FY2031 Form 10-K Consolidated Balance Sheets inventories December 31 2031"
    for tables in ([SUMMARY, SHEET], [OTHERS, SHEET], [SHEET, OTHERS]):
        assert lines(tables, query) == [(SHEET[0], "Merchandise inventories")]


def test_a_question_about_something_more_special_is_left_to_the_ordinary_search():
    assert lines([SHEET], "Quack Boats FY2031 10-K goodwill of the repairs segment December 31 2031") == []


@pytest.mark.parametrize("name", ["QUACK BOATS INC / MA", "QUACK BOATS INC \\PA\\", "Quack Boats Inc/OH/", "Quack Boats, Inc.", "QUACK BOATS INC /DE"])
def test_the_state_of_registration_is_no_part_of_a_name(name):
    assert _plain(name) == _plain("Quack Boats Inc")
