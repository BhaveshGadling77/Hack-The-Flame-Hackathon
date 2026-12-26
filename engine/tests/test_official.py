"""Facts for each step come from the page people would cite: one address per article, the subject's own site, and a sentence that says it."""
import asyncio

import pytest

from flame.fetch import Reply
from flame.find import _names_its_site
from flame.guard import sentences
from flame.page import MAX_SLICE, _finish_pdf, best_passages, parse, Block
from flame.people import _called, _named_in, look_up as person, names_person, ties
from flame.web import Hit, one_address


@pytest.mark.parametrize("url, address", [
    ("https://en.wikipedia.org/w/index.php?title=Old_Bridge&oldid=47145326", "https://en.wikipedia.org/wiki/Old_Bridge"),
    ("https://en.wikipedia.org/w/rest.php/v1/page/Old_Bridge", "https://en.wikipedia.org/wiki/Old_Bridge"),
    ("https://en.wikipedia.org/api/rest_v1/page/summary/Old_Bridge", "https://en.wikipedia.org/wiki/Old_Bridge"),
    ("https://en.wikipedia.org/wiki/en:Old_Bridge#History", "https://en.wikipedia.org/wiki/Old_Bridge"),
    ("https://en.m.wikipedia.org/wiki/Old_Bridge", "https://en.wikipedia.org/wiki/Old_Bridge"),
    ("https://en.wikipedia.org/wiki/AC/DC", "https://en.wikipedia.org/wiki/AC/DC"),
    ("https://simple.wikipedia.org/wiki/Old_Bridge", "https://simple.wikipedia.org/wiki/Old_Bridge"),
    ("https://site.com/w/index.php?title=Old_Bridge&oldid=3", "https://site.com/w/index.php?title=Old_Bridge&oldid=3"),
])
def test_an_article_has_one_address(url, address):
    assert one_address(url) == address


def test_about_a_year_stays_in_its_sentence():
    assert len(sentences("Sir Alder Finch (c. 1764 – 12 March 1820) was an explorer. He sailed north.")) == 2
    assert len(sentences("See No. 5 of the list. It is short.")) == 2
    assert len(sentences("The answer is no. 5 people said so.")) == 2


def test_a_thing_that_is_only_described_gets_its_name_from_the_results():
    hits = [Hit("https://a.com", "Willow River: Longest river in Alderland", "The Willow River is the longest river entirely within Alderland."),
            Hit("https://b.com", "Rivers of Alderland", "The Birch River rises in the east. The longest river within Alderland is the Willow River.")]
    assert _called("longest river located entirely within Alderland namesake", hits)[0] == "Willow River"
    peak = [Hit("https://a.com", "Mount Alder - the highest mountain on Earth", "Mount Alder is the highest mountain on Earth.")]
    assert "Mount Alder" in _called("highest mountain on Earth namesake surveyor", peak)


def page(url, title, body):
    html = f"<html><head><title>{title}</title></head><body><main><h1>{title}</h1>{body}</main></body></html>"
    return parse(Reply(url, 200, {"content-type": "text/html; charset=utf-8"}, html.encode()))


FILLER = "".join(f"<h2>Part {n}</h2><p>{'The span carries traffic over the river every day of the year. ' * 9}</p>" for n in range(12))


@pytest.mark.parametrize("sentence", [
    "The arms of Eli <a href='/wiki/Yarrow_family'>Yarrow</a>, for whom the college was named in 1718.",
    "It was renamed Yarrow College in honour of <a href='/wiki/Yarrow_family'>Eli Yarrow</a>, a merchant.",
    "The hall was referred to as Yarrow Hall after president <a href='/wiki/Yarrow_family'>Eli Yarrow</a> for years.",
])
def test_who_it_was_named_after_can_be_said_in_many_ways(sentence):
    p = page("https://en.wikipedia.org/wiki/Yarrow_College", "Yarrow College - Wikipedia", f"<p>{sentence}</p>")
    [tie] = ties("Yarrow College namesake")
    assert [a for _, a, _ in _named_in(p, tie)] == ["https://en.wikipedia.org/wiki/Yarrow_family"]


def test_the_sentence_that_names_the_designer_beats_the_one_about_his_son():
    p = page("https://en.wikipedia.org/wiki/Old_Bridge", "Old Bridge - Wikipedia",
             "<p>Plans made in the early years grew into what is now the Old Bridge, designed by John A. Reed.</p>"
             "<p>The chief engineer, his son Walter Reed, designed the towers and was helped by his wife, the engineer Emily Reed, "
             "after the father fell ill. Work was run by the Bridge Company, which the city controlled for many years after that.</p>" + FILLER)
    best = best_passages(p, "Old Bridge original designer father of chief engineer", who="John A. Reed")
    assert "designed by John A. Reed" in best.content


def test_a_person_is_known_by_first_and_last_name():
    assert names_person("John A. Reed", "John Augustus Reed | Biography") and names_person("John A. Reed", "Reed, John: an engineer")
    assert not names_person("John A. Reed", "Emily Reed") and not names_person("John A. Reed", "John Alder")


def test_the_year_given_is_their_own_and_not_their_fathers():
    p = page("https://en.wikipedia.org/wiki/Alder_Finch", "Alder Finch - Wikipedia",
             "<table><tr><th>Born</th><td>c. 1764</td></tr><tr><th>Died</th><td>1820</td></tr></table>"
             "<p>Alder Finch (c. 1764 – 12 March 1820) was an explorer.</p>"
             "<h2>Early life</h2><p>Finch was born in the north, the third child of Kenneth Finch (1731–1780), who was born into a family of merchants.</p>" + FILLER)
    assert "1764" in best_passages(p, "birth year of the explorer the river is named after biography", who="Alder Finch").content


def test_raw_data_on_one_line_is_cut_into_pieces():
    text = '{"title": "Old Bridge", "source": "' + "The bridge crosses the river near the mill. " * 2500 + '"}'
    p = parse(Reply("https://site.com/api/page/1", 200, {"content-type": "application/json"}, text.encode()))
    assert len(p.slices) > 20 and max(s.tokens for s in p.slices) <= MAX_SLICE * 1.5


def test_a_document_says_which_edition_it_is():
    blocks = [Block("Page 1", 1, "heading"), Block("SMC 2026\nThe 64th Meeting of the Society\nProceedings of the Meeting"), Block("We accepted 2,296 papers this year, as the chairs report.")]
    reply = Reply("https://site.org/2026.pdf", 200, {}, b"")
    assert _finish_pdf(reply, {"Title": "Proceedings of the 64th Meeting of the Society"}, blocks).title == "Proceedings of the 64th Meeting of the Society (SMC 2026)"


def test_how_an_encyclopedia_points_to_the_subjects_own_site():
    assert _names_its_site("https://www.oldbridge.org/", "Official website") and _names_its_site("https://www.oldbridge.org/", "www.oldbridge.org")
    assert _names_its_site("https://oldbridge.org", "oldbridge.org") and not _names_its_site("https://news.com/story", "The Old Bridge at 50")


WIKI = "https://en.wikipedia.org/wiki/"


def article(name, body):
    return page(WIKI + name.replace(" ", "_"), f"{name} - Wikipedia", body)


def link(name):
    return f'<a href="{WIKI}{name.replace(" ", "_")}">{name}</a>'


@pytest.mark.parametrize("query, expected", [
    ("longest river located entirely within Alderland namesake", "Willow River"),
    ("birth year of the explorer the longest river in Alderland is named after", "Simon Finch"),
])
def test_the_river_that_is_said_to_be_the_longest_is_the_one(query, expected):
    """Two rivers turn up. Only one article says "the longest", and the slow second search is not waited for."""
    pages = {p.url: p for p in (
        article("Willow River", f"<p>The Willow River is the longest river within Alderland. It is named after the explorer {link('Simon Finch')}.</p>"),
        article("Birch River", f"<p>The Birch River is a river of Alderland, and the largest river of the north. It is named after the captain {link('Robert Oak')}.</p>"),
        article("Simon Finch", "<table><tr><th>Born</th><td>20 May 1776</td></tr></table><p>Simon Finch (20 May 1776 – 18 August 1862) was an explorer.</p>"),
        article("Robert Oak", "<table><tr><th>Born</th><td>10 May 1755</td></tr></table><p>Robert Oak (10 May 1755 – 1806) was a captain.</p>"),
    )}
    results = [Hit("https://a.com", "Birch River and Willow River", "The Birch River is a river of Alderland. The Birch River runs north. The longest river in Alderland is the Willow River.")]

    class Fetcher:
        async def request(self, method, url, *a, **kw):
            return Reply(url, 200 if url in pages else 404, {}, b"")

        async def get(self, *a, **kw):
            await asyncio.sleep(60)

    class Slow:
        async def within(self, *a):
            await asyncio.sleep(60)

    async def load(url):
        return pages[url]

    async def seen():
        return results
    hits = asyncio.run(asyncio.wait_for(person(Fetcher(), load, query, Slow(), seen), 5))
    assert hits[0].title.startswith(expected) and hits[0].who == "Simon Finch"


def _card(url, title, score, vouched, doc="pond depth and duck count of the lake"):
    from flame.text import words
    from flame.web import Hit
    from flame.page import Page
    page = Page(url, title)
    return {"hit": Hit(url, title), "page": page, "title": title, "score": score, "vouched": vouched, "spam": False, "copy": False, "doc": words(doc)}


def test_a_source_people_can_cite_comes_before_sites_nobody_knows():
    from flame.find import _established_first
    from flame.text import words
    q = words("lake pond depth duck count")
    blogs = [_card(f"https://blog{i}.test/lake", "All about the lake", 1.6 - i / 10, False) for i in range(3)]
    aside, sheet, thin = _card("https://nasa.test/a", "Algae on the lake shore", 1.3, True), _card("https://nasa.test/pond-depth", "Lake Fact Sheet", 1.2, True), _card("https://gov.test/x", "Lake", 0.4, True)
    got = _established_first([*blogs, aside, sheet, thin], q, 3)
    assert [c["hit"].url for c in got[:3]] == ["https://nasa.test/pond-depth", "https://nasa.test/a", "https://blog0.test/lake"]
    assert _established_first([*blogs, thin], q, 3) == [*blogs, thin]  # it hardly says anything about it


def test_an_archived_page_is_known_by_its_title():
    from flame.find import SHELVED
    assert SHELVED.search("[Archived] Pond Rules 2.2") and SHELVED.search("Pond Rules (superseded)") and not SHELVED.search("How ducks archived their pond") and not SHELVED.search("National Archives")


def test_the_note_on_top_of_government_sites_is_not_content():
    html = """<html><body><div id="top"><div class="own"><img alt="US Flag"><div>An official website of the United States Government</div><p>A .gov website belongs to an official government organization in the United States.</p>
      <p>A lock means you've safely connected to the .gov website.</p></div></div><h1>Pond statement</h1><p>The committee keeps the pond at 4 feet, and it said so on the first page of its report.</p>
      <h2>Vote</h2><p>All twelve members of the committee voted for it, which is what the rules of the pond ask for.</p></body></html>"""
    said = "\n".join(s.content for s in parse(Reply("https://pond.gov/a", 200, {"content-type": "text/html"}, html.encode())).slices)
    assert "4 feet" in said and "twelve members" in said and "official government" not in said and "safely connected" not in said
