"""Court rulings: citation lookup, trusted copies, and quotes that match the original."""
from types import SimpleNamespace

import pytest

from flame.cases import CASE, archived, by_citation, names_case, official_copy, own_words, readable, separate_opinion, trusted
from flame.fetch import Reply
from flame.find import _copies
from flame.page import best_passages, parse, parse_html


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


@pytest.mark.parametrize("text, after, name", [
    ("Justice Teal,", "dissenting. The court today sinks the boat.", "Dissenting opinion: Justice Teal"),
    ("JUSTICE TEAL, with whom JUSTICE DRAKE joins, dissenting.", "", "Dissenting opinion: JUSTICE TEAL"),
    ("*413 Mr. Justice Teal,", "whom Mr. Justice Drake joins, concurring in part and dissenting in part.", "Opinion dissenting in part: Justice Teal"),
    ("MALLARD, Circuit Judge,", "concurring in the judgment:", "Concurring opinion: MALLARD, Circuit Judge"),
    ("Justice Teal delivered the opinion of the Court, in which Drake joined. Mallard filed a dissenting opinion.", "", ""),
    ("MALLARD, Circuit Judge.", "Quack appeals from a decision dissenting shareholders won.", ""),
    ("The dissenting shareholders own two boats.", "", "")])
def test_a_judge_who_writes_alone_is_told_from_the_court(text, after, name):
    assert separate_opinion(text, after) == name


def test_a_list_of_other_cases_is_not_the_courts_own_reasoning():
    assert own_words("See Quack v. Drake, 970 F.2d 501 (9th Cir. 1991); Teal v. Mallard, 12 F.3d 44 (2d Cir. 1993).") == 0
    assert own_words("A pond owner breaches the duty of fair dealing only when the conduct toward the ducks is arbitrary or in bad faith. See Quack v. Drake, 375 U.S. 335 (1964).") == 1


def test_the_answer_comes_from_the_court_and_not_from_the_dissent():
    filler = "".join(f"<p>The ducks came back to the harbour in week {n}, and the harbour master wrote down how many boats of paper were lost that week in the storm.</p>" for n in range(40))
    html = f"""<html><head><title>Quack v. Drake, 512 F.3d 44 (8th Cir. 2008)</title></head><body><h1>Quack v. Drake</h1><p>TEAL, Circuit Judge.</p>{filler}
        <p>We hold that a paper boat is a vessel for the purposes of harbour fees, because it floats and carries ducks.</p>{filler}
        <p>MALLARD, Circuit Judge,</p><p>dissenting.</p><p>I would hold that a paper boat is not a vessel for the purposes of harbour fees, whatever a paper boat carries, and harbour fees are not owed on a paper boat vessel.</p></body></html>"""
    page = parse(Reply("https://law.example.org/quack-v-drake", 200, {"content-type": "text/html"}, html.encode()))
    best = best_passages(page, "Quack v. Drake, 512 F.3d 44 (8th Cir. 2008) paper boat vessel harbour fees")
    assert "We hold that a paper boat is a vessel" in best.content
    assert best.content.find("We hold that") < (best.content + "Dissenting opinion").find("Dissenting opinion")
    assert any("Dissenting opinion: MALLARD" in s.title for s in page.slices)


def test_a_rule_followed_by_its_sources_is_still_the_courts_own():
    from flame.cases import own_words
    rule = "First, the statute must have a pond-related purpose; second, its main effect must neither help nor harm ducks, Board of Ponds v. Drake, 392 U. S. 236, 243 (1968);"
    listed = "See Quack v. Drake, 970 F.2d 501 (9th Cir. 1991); Teal v. Mallard, 12 F.3d 44 (2d Cir. 1993)."
    assert own_words("A pond belongs to its ducks.") == 1 > own_words(rule) > 0.5 > own_words(listed) == 0


def test_the_whole_name_of_a_case_is_no_part_of_the_legal_question():
    from flame.page import Page, Slice, best_passages
    talk = "See Anglo-Drake Anti-Pollution Committee v. Quack, 70 F. 3d 1045 (CA9 1995). The Anglo-Drake Anti-Pollution Committee complained about the Committee of ponds and its many reports."
    point = "The pond warden retains discretion to decide whether to bring drainage proceedings against a nest at all."
    fill = [Slice(f"s{i}", "section", f"Page {i}", f"Counsel for the parties filed paper number {i} on a rainy morning, and the clerk wrote it down in the usual book. " * 6) for i in range(3, 9)]
    page = Page("https://law.test/1", "Quack v. Anglo-Drake Anti-Pollution Committee", slices=[Slice("s1", "section", "Page 1", talk), *fill[:3], Slice("s2", "section", "Page 9", point), *fill[3:]])
    best = best_passages(page, "Quack v. Anglo-Drake Anti-Pollution Committee, 525 U.S. 471 (1999) warden retains discretion bring drainage proceedings")
    assert point in best.content and best.content.index(point) < (best.content.find("many reports") % 10**6)
