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


def test_a_heading_above_the_line_with_the_day():
    from flame.ledger import caption
    assert caption(["ITEM 8. FINANCIAL STATEMENTS", "CONSOLIDATED STATEMENTS OF INCOME", "FOR THE YEARS ENDED DECEMBER 31,", "Quack Corporation and Subsidiaries", "(Millions of Dollars, except share data)"]) \
        == "CONSOLIDATED STATEMENTS OF INCOME / FOR THE YEARS ENDED DECEMBER 31, / Quack Corporation and Subsidiaries / (Millions of Dollars, except share data)"
    assert caption(["CONSOLIDATED BALANCE SHEETS", "At December 31,", "(in millions)"]).startswith("CONSOLIDATED BALANCE SHEETS")
    assert caption(["The board met in June,", "(in millions)"]) == "(in millions)"


def test_the_parent_companys_own_schedule_is_not_the_statement():
    schedule = [("Quack Corporation / SCHEDULE I - CONDENSED FINANCIAL INFORMATION OF PARENT / CONDENSED BALANCE SHEETS / (in millions)",
                 " | Balance at December 31, 2013 | Balance at December 31, 2012\nCash and cash equivalents | 231 | 207\nTotal current assets | 1,200 | 1,100\nTotal assets | 15,000 | 14,000\nAccounts payable - other | 66 | 48\nTotal current liabilities | 900 | 800\nReinvested earnings | 4,742 | 4,747")]
    ask = "Quack Corporation FY2013 Form 10-K Consolidated Balance Sheets Accounts payable December 31 2013 December 31 2012"
    from flame.accounts import statement_rows
    assert statement_rows(schedule, ask, "Quack Corporation", strict=True) == [] and statement_rows(schedule, ask, "Quack Corporation")


def test_net_property_at_cost():
    from flame.accounts import statement_rows
    sheet = [("CONSOLIDATED BALANCE SHEETS", "Amounts in thousands | January 31, 2015 | February 1, 2014\nTotal current assets | 6,715,121 | 5,955,975\nLand and buildings | 888,580 | 723,535\nTotal property at cost | 8,346,540 | 7,713,000\nLess accumulated depreciation and amortization | 4,478,175 | 4,118,499\nNet property at cost | 3,868,365 | 3,594,501\nTOTAL ASSETS | 11,128,381 | 10,201,022\nTotal current liabilities | 3,930,000 | 3,517,000")]
    assert statement_rows(sheet, "Quack Companies FY2014 annual report Consolidated Balance Sheets Net property, plant and equipment January 31 2015", "Quack Companies") == [(0, [4])]


def test_the_attached_report_is_found_by_its_type():
    import asyncio
    from types import SimpleNamespace
    from flame.filings import Filings
    row = lambda n, about, file, kind, size: f'<tr class="x"><td scope="row">{n}</td><td scope="row">{about}</td><td scope="row"><a href="/x/{file}">{file}</a> &nbsp;&nbsp; iXBRL</td><td scope="row">{kind}</td><td scope="row">{size}</td></tr>'
    page = "<table>" + row(1, "FORM 10-K", "form10k.htm", "10-K", 1414325) + row(2, "SELECTED DATA", "part1.htm", "EX-13.1", 9000) + row(3, "ANNUAL REPORT", "annualreport.htm", "EX-13.2", 4032547) + row(4, "CONSENT", "ex23.htm", "EX-23.0", 3354) + "</table>"

    class Net:
        async def get(self, url, **kw):
            assert url.endswith("/0001-14-000023-index.htm"), url
            return SimpleNamespace(status=200, text=lambda: page)
    found = Filings.__new__(Filings)
    found.fetcher = Net()
    assert asyncio.run(found._exhibit("https://www.sec.gov/Archives/edgar/data/1/000114000023", "0001-14-000023", "Consolidated Balance Sheets total assets")) == "annualreport.htm"


def test_a_row_without_a_name_is_known_by_its_numbers():
    from flame.accounts import statement_rows
    sheet = [("Quack Zone, Inc. Consolidated Balance Sheets", "(in thousands) | August 27, 2022 | August 28, 2021\nCurrent assets:\nCash and cash equivalents | $264 | $1,171\nMerchandise inventories | 5,638 | 4,639\n | 5,902 | 5,810\nProperty and equipment:\nLand | 1,300 | 1,261\nEquipment | 8,153 | 7,546\nProperty and equipment | 9,453 | 8,807\nLess: Accumulated depreciation and amortization | (4,283) | (3,950)\n | 5,170 | 4,857\nGoodwill | 302 | 302\nOther long-term assets | 203 | 181\n | 505 | 483\nTotal assets | $11,577 | $11,150\nTotal current liabilities | 900 | 800")]
    ask = lambda what: statement_rows(sheet, f"Quack Zone Inc. FY2022 Form 10-K Consolidated Balance Sheets {what} August 27 2022", "Quack Zone, Inc.")
    assert ask("Property, plant and equipment, net") == [(0, [7, 8, 9])]  # with the two rows that explain it
    assert ask("Total current assets") == [(0, [3])]


def test_a_banks_statement_of_condition():
    from flame.accounts import statement_rows
    rows = "\nCash and due from banks | $1,314 | $1,207\nInvestment securities | 61,998 | 70,070\nPremises and equipment | 2,062 | 1,894\nGoodwill | 5,814 | 5,671\nTotal assets | $242,698 | $245,155\nTotal liabilities | 221,479 | 224,000"
    tables = [("TABLE 20: AVERAGE STATEMENT OF CONDITION", "(In millions) | Years Ended December 31, 2016 Average Balance | Years Ended December 31, 2015 Average Balance" + rows.replace("5,814", "5,731")),
              ("Quack Street Corporation / CONSOLIDATED STATEMENT OF CONDITION", "(Dollars in millions) | December 31, 2016 | December 31, 2015" + rows),
              ("STATEMENT OF CONDITION - PARENT COMPANY", "(In millions) | December 31, 2016 | December 31, 2015" + rows.replace("5,814", "11"))]
    assert statement_rows(tables, "Quack Street Corporation FY2016 Form 10-K Consolidated Balance Sheets Goodwill Property and equipment, net December 31 2016 December 31 2015", "Quack Street Corporation") == [(1, [2, 3])]


def test_property_under_two_more_names():
    from flame.accounts import statement_rows
    for row in ("Premises and equipment (net of accumulated depreciation of $3,333 and $4,820)", "Computer equipment, software, furniture and leasehold improvements, net"):
        sheet = [("CONSOLIDATED BALANCE SHEETS", f"(In millions) | December 31, 2016 | December 31, 2015\nCash and due from banks | 1,314 | 1,207\n{row} | 2,062 | 1,894\nDepreciation of equipment | 5 | 6\nTotal assets | 242,698 | 245,155\nTotal liabilities | 221,479 | 224,000")]
        assert statement_rows(sheet, "Quack Street FY2016 Form 10-K Consolidated Balance Sheets Property and equipment, net December 31 2016", "Quack Street") == [(0, [1])], row


def test_the_foot_of_a_page_is_not_part_of_a_title():
    from flame.ledger import caption
    assert caption(["Some words end here.", "Quack Street Corporation | 126", "QUACK STREET CORPORATION", "CONSOLIDATED STATEMENT OF CONDITION"]) == "QUACK STREET CORPORATION / CONSOLIDATED STATEMENT OF CONDITION"


FULL = ("Consolidated Balance Sheets", "\n".join([
    "(In millions) | December 31, 2031 | December 31, 2030", "Cash and cash equivalents | $410 | $388", "Inventories | 77 | 70", "Vendor non-trade receivables | 21 | 19", "Other current assets | 33 | 31", "Total current assets | 900 | 850",
    "Deferred taxes H | 66 | 62", "Operating lease right-of-use assets, net | 120 | 118", "Other long-term assets | 48 | 44", "Total assets | $2,300 | $2,210", "Accrued payroll and employee benefits | 95 | 91",
    "Operating lease liabilities | 14 | 13", "Total current liabilities | 300 | 290", "Operating lease liabilities | 108 | 107", "Deferred taxes P | 9 | 8", "Total liabilities | 1,410 | 1,380",
    "Common stock, $0.01 par value; 900 shares authorized; 410 shares issued | 4 | 4", "Common stock held in treasury, at cost, 31 shares | (77) | (70)", "Accumulated other comprehensive (loss) income | (12) | 3", "Total equity | 890 | 830"]))


@pytest.mark.parametrize("asked, rows", [
    ("Other current assets", ["Other current assets"]), ("Vendor non-trade receivables", ["Vendor non-trade receivables"]), ("Other non-current assets", ["Other long-term assets"]),
    ("Operating lease right-of-use assets", ["Operating lease right-of-use assets, net"]), ("Treasury stock", ["Common stock held in treasury, at cost, 31 shares"]),
    ("Accrued salaries and benefits", ["Accrued payroll and employee benefits"]), ("Accumulated other comprehensive loss", ["Accumulated other comprehensive (loss) income"]),
    ("Common stock", ["Common stock, $0.01 par value; 900 shares authorized; 410 shares issued"]), ("asset Deferred taxes", ["Deferred taxes H"]), ("Operating lease liabilities", ["Operating lease liabilities"] * 2),
    ("Inventories Vendor non-trade receivables", ["Inventories", "Vendor non-trade receivables"])])
def test_any_line_is_found_by_the_companys_own_wording(asked, rows):
    got = lines([INCOME, FULL], f"Quack Boats FY2031 Form 10-K Consolidated Balance Sheets {asked} as of December 31, 2031", strict=True)
    assert got[:len(rows)] == [(FULL[0], r) for r in rows] and len(got) <= len(rows) + 1


def test_a_line_that_no_row_explains_is_not_taken_for_certain():
    assert lines([FULL], "Quack Boats FY2031 Form 10-K Consolidated Balance Sheets Pond maintenance reserve as of December 31, 2031", strict=True) == []


def test_a_company_known_by_its_initials():
    own = ("Consolidated Balance Sheet / Quack Boat Machines Corporation and Subsidiary Companies", FULL[1])
    part = ("Financial Position", "\n".join(SUMMARY[1].split("\n")).replace("Inventories | 9", "Deferred taxes | 1"))
    assert lines([part, own], "QBM 2031 annual report Consolidated Balance Sheet Other current assets December 31 2031", "qbm-20311231_d2") == [(own[0], "Other current assets")]


def test_the_top_of_a_page_set_as_a_table():
    from flame.ledger import running_head
    head = [[("46", 1), ("46", 1), ("Consolidated Balance Sheet; Quack Boat Machines Corporation", 1), ("Consolidated Balance Sheet; Quack Boat Machines Corporation", 1)]]
    assert running_head(head) == ["Consolidated Balance Sheet", "Quack Boat Machines Corporation"]
    assert running_head([[("Total assets", 1), ("2,300", 1), ("2,210", 1)]]) == [] == running_head([[("Assets", 1)], [("Cash", 1)], [("Goodwill", 1)]])


def test_a_table_that_says_where_something_stands_is_not_the_statement():
    where = ("QUACK COLA CO 10-K, period ended December 31, 2031", "Derivatives Designated as Hedging Instruments Balance Sheet Location1 | Fair Value December 31, 2031 | Fair Value December 31, 2030\nAssets:\nForeign currency contracts | Prepaid expenses | $64 | $39\nInterest rate contracts | Other assets | 75 | 422\nTotal assets | $139 | $461\nLiabilities:\nForeign currency contracts | Accounts payable | $30 | $19\nTotal liabilities | $85 | $118")
    own = ("THE QUACK-COLA COMPANY AND SUBSIDIARIES / CONSOLIDATED BALANCE SHEETS / (In millions except par value)", "December 31, | 2031 | 2030\n" + SHEET[1].split("\n", 1)[1].replace("Total liabilities |", "Total Liabilities and Equity |"))
    assert lines([own, where], "Quack-Cola FY2031 Form 10-K Consolidated Balance Sheets total assets December 31 2031", "QUACK COLA CO") == [(own[0], "Total assets")]


@pytest.mark.parametrize("title, whose, other", [
    ("THE QUACK-COLA COMPANY AND SUBSIDIARIES", "QUACK COLA CO", False), ("Quackmart Inc.", "QUACK MART STORES INC", False), ("Quack Cola Refreshments, Inc.", "QUACK COLA CO", True),
    ("Quack Business Machines Corporation", "QBM", False), ("Drake Holdings LLC", "QUACK COLA CO", True), ("Quack & Drake Company", "QUACK DRAKE & CO", False)])
def test_whose_statement_it_is(title, whose, other):
    own = {accounts._bare(w) for by in (r"[\s/]+", r"[\s/&.'’-]+") for w in __import__("re").split(by, whose)} - accounts.SMALL - {""}
    assert accounts._of_another(title + " / CONSOLIDATED BALANCE SHEETS", own) is other


DEBT = ("Consolidated Balance Sheets", "\n".join([
    "(In millions) | December 31, 2031 | December 31, 2030", "Cash and cash equivalents | $410 | $388", "Land, buildings, and equipment | 1,204 | 1,177", "Future income tax benefits | 66 | 62", "Total assets | $2,300 | $2,210",
    "Current maturities of long-term debt, finance leases, and other financial liabilities | 31 | 29", "Long-term debt | 640 | 655", "Total liabilities | 1,410 | 1,380", "Total Quack Boats Inc. stockholders' equity | 880 | 822",
    "Noncontrolling interests | 10 | 8", "Total stockholders' equity | 890 | 830"]))


@pytest.mark.parametrize("asked, rows", [
    ("Current portion of long-term debt", ["Current maturities of long-term debt, finance leases, and other financial liabilities"]), ("Long-term debt", ["Long-term debt"]),
    ("Property and equipment, net", ["Land, buildings, and equipment"]), ("Deferred tax assets", ["Future income tax benefits"]),
    ("Total stockholders' equity", ["Total Quack Boats Inc. stockholders' equity", "Total stockholders' equity"])])
def test_what_well_known_companies_call_it(asked, rows):
    assert [r for _, r in lines([DEBT], f"Quack Boats FY2031 Form 10-K Consolidated Balance Sheets {asked} as of December 31, 2031", strict=True)] == rows
