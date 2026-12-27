"""One result where the first page is the source and has what is asked, more where that is open."""
from types import SimpleNamespace

from flame.cases import CASE
from flame.fetch import Reply
from flame.find import _best_copy, _proven
from flame.page import Slice, _units, best_passages, legal_question, parse
from flame.engine import Engine, _warnings
from flame.web import Hit

HTML = {"content-type": "text/html; charset=utf-8"}
PAD = "".join(f"<h2>Part {n}</h2><p>{'The parties argued about ponds and their banks for a long time. ' * 14}</p>" for n in range(9))


def page(html, url):
    return parse(Reply(url, 200, HTML, html.encode()))


def card(p, hit, **more):
    return {"page": p, "hit": hit, "spam": False, "copy": False, "vouched": False, "fit": 0, "title": p.title} | more


def test_a_standard_at_its_publisher_is_enough():
    p = page(f"<title>RFC 90311: Duck Transfer</title><h1>RFC 90311: Duck Transfer</h1><h2>4.2. Pond size</h2><p>A pond size setting MUST be between 16 and 77 ducks.</p>{PAD}", "https://www.rfc-editor.org/rfc/rfc90311.html")
    hit = Hit(p.url, p.title, sure="The official text of RFC 90311, at its publisher")
    assert _proven(card(p, hit), "RFC 90311 pond size setting ducks", None)
    assert not _proven(card(p, Hit(p.url, p.title)), "RFC 90311 pond size setting ducks", None)  # only found by searching
    assert not _proven(card(p, hit), "RFC 90311 migration of geese over winter mountains", None)  # the page does not speak of it


def test_the_makers_page_with_the_day_is_enough():
    p = page(f"<title>Duck 5.2 released</title><h1>Duck 5.2 released</h1><p>April 2, 2025</p><p>We are happy to announce Duck 5.2.</p>{PAD}", "https://duck.test/news/5.2")
    hit = Hit(p.url, p.title, date="2025-04-02", sure="The maker's own announcement", dated=(("5.2", "2025-04-02"), ("5.1", "2024-08-07")))
    assert _proven(card(p, hit), "newest Duck release", None)
    hit.date = "2025-04-20"
    assert not _proven(card(p, hit), "newest Duck release", None)


def ruling(text, url, title="DUCK v. DRAKE, 77 U.S. 311 (1931)"):
    return page(f"<title>{title}</title><h1>{title}</h1><p>Argued March 3, 1931. Decided June 1, 1931.</p>{PAD}<h2>Opinion</h2><p>{text}</p>{PAD}", url)


def test_the_reporter_the_citation_names_comes_first_and_alone():
    query = "Duck v. Drake 77 U.S. 311 (1931) majority opinion nesting rights on public ponds"
    says = "We hold that nesting rights on public ponds belong to every duck alike, and no drake may sell them."
    scan, cited, poor = ruling(says, "https://www.govinfo.gov/content/pkg/a.pdf"), ruling(says, "https://static.case.law/us/77/html/0311-01.html"), ruling("The clerk noted the time of day.", "https://static.case.law/us/77/html/0311-01.html")
    cards = lambda *pages: [card(p, Hit(p.url, p.title)) for p in pages]
    found, most = _best_copy(cards(scan, cited), query, CASE.search(query), 3)
    assert found[0]["page"] is cited and most == 1
    found, most = _best_copy(cards(scan, scan, poor), query, CASE.search(query), 3)
    assert [c["page"] for c in found] == [scan, poor, scan] and most == 3  # it lacks the sentence, so the better copy leads and both are given
    assert _best_copy(cards(scan), query, CASE.search(query), 3)[1] == 3  # another library alone is not enough


def test_what_is_asked_about_a_ruling():
    assert legal_question("Duck v. Drake 77 U.S. 311 (1931) majority opinion nesting rights on public ponds").split() == ["nesting", "rights", "on", "public", "ponds"]


def test_a_ruling_is_quoted_with_the_day_it_was_decided():
    p = ruling("We hold that nesting rights on public ponds belong to every duck alike. The statute was published on May 5, 1912.", "https://static.case.law/us/77/html/0311-01.html", "DUCK v. DRAKE")
    assert "(decided 1931-06-01)" in best_passages(p, "Duck v. Drake 77 U.S. 311 (1931) nesting rights on public ponds").content


def test_the_head_of_a_proposal_is_read_line_by_line():
    head = "Author: Ann Drake\nStatus: Final\nType: Standards Track\nCreated: 03-Mar-2029\nDuck-Version: 3.9\nResolution: Mail thread"
    assert "Duck-Version: 3.9" in _units(SimpleNamespace(content=head, title="PEP 90311", kind="section"))[1]


def test_a_mailing_list_for_subscribers_holds_nothing_back():
    said = lambda line: [w["code"] for w in page(f"<title>Duck Sets</title><h1>Duck Sets</h1><p>{line}</p>{PAD}", "https://www.iana.org/assignments/ducks").warnings]
    assert said("Requests must be sent to the subscriber-only ducks@iana.org mailing list.") == []
    assert said("The rest of this report is members-only.") == ["login_required"] == said("Subscriber-only content") == said("Members only")


def test_rows_of_a_table_need_no_word_on_a_chart_elsewhere():
    p = SimpleNamespace(warnings=[{"code": "partial", "detail": "A chart on this page is only an image; its description is given, not its values."}, {"code": "outdated", "detail": "x"}])
    assert [w["code"] for w in _warnings(p, "t41.rows.21")] == ["outdated"] and len(_warnings(p, "s3-ducks")) == 2


def test_a_table_that_only_half_fits_is_no_proof():
    p = page(f"<title>Ducks by pond</title><h1>Ducks by pond</h1><p>Counted every spring.</p>{PAD}", "https://en.wikipedia.org/wiki/Ducks_by_pond")
    assert _proven(card(p, Hit(p.url, p.title), vouched=True, fit=5.2), "ducks by pond", None)
    assert not _proven(card(p, Hit(p.url, p.title), vouched=True, fit=4.1), "ducks by pond", None)
    assert not _proven(card(p, Hit(p.url, p.title), fit=5.2), "ducks by pond", None)  # nobody vouches for the page


def test_other_pieces_are_listed_unless_the_first_one_says_it_all():
    engine = Engine.__new__(Engine)
    engine.dated, engine.alone = {}, set()
    p = page(f"<title>Pond sizes</title><h1>Pond sizes</h1><p>A pond may hold 77 ducks.</p>{PAD}", "https://duck.test/ponds")
    half, whole = Slice("s1", "section", "Ponds", "How many ducks a village pond may hold in winter."), Slice("t2.rows.4", "table", "Ponds", "Village pond | 77")
    query = "most ducks village pond may hold during winter storms"
    says = lambda first: engine._says_it_all(p, query, query, first)
    assert says(whole) and not says(half)
    engine.alone.add((p.url, query))  # it was given as the only result, as the source itself
    assert says(half) and not says(Slice("s3", "section", "Geese", "Geese fly south."))


def test_an_amendment_stays_in_sight():
    engine = Engine.__new__(Engine)
    engine.dated, engine.alone = {}, set()
    law = page(f"<title>Pond act</title><h1>Pond act</h1><p>The most ducks a pond may hold is 77.</p><p><a href='/amend'>Amendment to the pond act</a></p>{PAD}", "https://duck.test/law")
    first = Slice("s1", "section", "Pond act", "The most ducks a pond may hold is 77.")
    assert not engine._says_it_all(law, "most ducks pond act may hold", "most ducks pond act may hold", first)
