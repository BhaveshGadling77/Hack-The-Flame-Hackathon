"""Court rulings: citation lookup, trusted copies, and quotes that match the original."""
from types import SimpleNamespace

from flame.cases import CASE, archived, by_citation, names_case, official_copy, readable, trusted
from flame.find import _copies
from flame.page import parse_html


def test_a_citation_is_turned_into_an_address():
    def shelf(q):
        return [h.url.removeprefix("https://static.case.law/") for h in by_citation(q)]
    assert shelf("Alder v. Finch, 12 F.3d 34 (9th Cir. 1994)") == ["f3d/12/html/0034-01.html"]
    assert shelf("Alder v. Finch, 585 U.S. 296 (2018)") == ["us/585/html/0296-01.html", "https://www.govinfo.gov/content/pkg/USREPORTS-585/pdf/USREPORTS-585-296.pdf"]
    assert shelf("see 44 F. Supp. 2d 1007") == ["f-supp-2d/44/html/1007-01.html"]
    assert shelf("which 3 F grade steels are best") == [] == shelf("Alder v. Finch")


def test_archive_info_pages_lead_to_the_opinion():
    pdf = "https://www.govinfo.gov/content/pkg/USCOURTS-ca8-07-02406/pdf/USCOURTS-ca8-07-02406-0.pdf"
    assert readable("https://www.govinfo.gov/app/details/USCOURTS-ca8-07-02406/context") == pdf == readable(pdf)
    assert readable("https://www.govinfo.gov/metadata/pkg/USCOURTS-ca8-07-02406/mods.xml") == pdf
    assert readable("https://example.org/USCOURTS-ca8-07-02406") == "https://example.org/USCOURTS-ca8-07-02406"


def test_which_sites_are_trusted_for_rulings():
    assert official_copy("https://ecf.ca8.uscourts.gov/x.pdf") and archived("https://www.govinfo.gov/x") and trusted("https://static.case.law/x")
    assert not any(trusted(u) for u in ("https://reposts.example/x", "https://notcase.law.example/x", "https://fakegovinfo.gov.example/x"))


def test_reposts_and_double_filings_count_as_copies():
    text = " ".join(f"The court said point {i} about removal and counsel." for i in range(30))
    card = lambda url: {"hit": SimpleNamespace(url=url), "date": "2008-08-05", "title": "Alder v. Finch", "body": text}
    cards = [card(u) for u in ("https://ecf.ca8.uscourts.gov/1.pdf", "https://www.govinfo.gov/a.pdf", "https://www.govinfo.gov/b.pdf", "https://reposts.example/1")]
    assert sorted(_copies(cards, CASE.search("Alder v. Finch, 1 F.3d 2"))) == [0, 2, 3], "the archive's first copy is the original"


def test_printed_page_numbers_do_not_break_a_quote():
    html = """<section><h4 class="parties">Ann ALDER, Petitioner, v. Ben FINCH, Respondent.</h4><p>Submitted: March 13, 2008.</p><p>Filed: Aug. 5, 2008.</p>
      <p>The form did not include a water<a class="page-label" href="#p857">*857</a>mark that would appear on a real one.</p></section>"""
    page = parse_html(SimpleNamespace(url="https://static.case.law/f3d/1/html/0002-01.html", status=200, rendered=False, charts=[], text=lambda: html, headers={}, ctype="text/html", body=html.encode()))
    assert "did not include a watermark that would appear" in page.text
    assert names_case(page.title, CASE.search("Alder v. Finch")) and page.date == "2008-08-05"
