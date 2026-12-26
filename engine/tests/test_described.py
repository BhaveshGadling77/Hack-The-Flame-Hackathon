"""People and events a question only describes: the partner of a firm, the first of a nation, both dates of a treaty."""
import asyncio

import pytest

from flame.fetch import Reply
from flame.find import SEARCH_PAGE
from flame.laureates import in_results, named
from flame.page import best_passages, parse
from flame.people import look_up
from flame.web import Hit

WIKI = "https://en.wikipedia.org/wiki/"


def _page(url, title, html):
    return parse(Reply(url, 200, {"content-type": "text/html; charset=utf-8"}, f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{html}</body></html>".encode()))


def _article(name, html):
    return _page(WIKI + name.replace(" ", "_"), f"{name} - Wikipedia", html)


def _link(name):
    return f'<a href="{WIKI}{name.replace(" ", "_")}">{name}</a>'


def _life(name, year):
    return _article(name, f"<table><tr><th>Born</th><td>May 1, {year}</td></tr></table><p>{name} (May 1, {year} – 1960) built things.</p>")


FILL = "<p>" + "The lobby was painted again and the lifts were renewed so that visitors reach the top in under a minute. " * 6 + "</p>"
ARTICLES = {p.url: p for p in [
    _article("Drake Tower", f"<p>The Drake Tower is a skyscraper in Duckburg. The Drake Tower was designed by {_link('Swan, Teal and Heron')}.</p>{FILL}<h2>Design</h2>{FILL}"
             f"<p>The plans were drawn by {_link('Ada Teal')}, of the architectural firm Swan, Teal and Heron, in two weeks.</p>"),
    _article("Drake Tower (Pondville)", f"<p>The Drake Tower is an office block in Pondville. The Drake Tower was designed by {_link('Bo Goose')}.</p>"),
    _article("Swan, Teal and Heron", "<p>Swan, Teal and Heron was a firm of architects founded in 1920.</p>"),
    _article("Old Reed Bridge", f"<p>The Old Reed Bridge crosses the Quack. {_link('Cy Mallard')} served as chief engineer, with {_link('Di Loon')} as adviser. The bridge was designed by {_link('Di Loon')}.</p>"),
    _life("Ada Teal", 1883), _life("Bo Goose", 1901), _life("Cy Mallard", 1870), _life("Di Loon", 1872)]}


def _who(query, seen=()):
    class Fetcher:
        async def request(self, method, url, *a, **kw):
            return Reply(url, 200 if url in ARTICLES else 404, {}, b"")

        async def get(self, url, *a, **kw):
            return Reply(url, 404, {}, b"{}")

    async def load(url):
        return ARTICLES[url]

    async def found():
        return list(seen)
    return asyncio.run(look_up(Fetcher(), load, query, seen=found))


def test_the_partner_who_drew_the_plans_and_not_only_the_firm():
    hits = _who("Drake Tower architect biography birth year")
    assert hits[0].url == WIKI + "Ada_Teal" and hits[0].who == "Ada Teal"
    assert "Swan, Teal and Heron" in hits[0].sure


def test_a_role_can_come_after_the_name():
    assert _who("chief engineer of the Old Reed Bridge birth year")[0].who == "Cy Mallard"
    assert _who("Old Reed Bridge designer birth year")[0].who == "Di Loon"


def _laureate(first, last, city, land, year, reason, field="literature", gender="male", works=None):
    return {"id": last, "firstname": first, "surname": last, "bornCity": city, "bornCountry": land, "gender": gender,
            "prizes": [{"year": year, "category": field, "motivation": reason, "affiliations": [{"country": works or land}]}]}


LAUREATES = [
    _laureate("Ed", "Rook", "Calcutta", "India", "1902", "for his work on fevers", "medicine", works="United Kingdom"),
    _laureate("Fay", "Lark", "Uppsala", "Sweden", "1909", "for the lofty imagination of her writings", gender="female"),
    _laureate("Gil", "Finch", "Calcutta", "India", "1913", "because of his sensitive verse"),
    _laureate("Hal", "Wren", "Pongaroa", "New Zealand", "1962", "for their discoveries on the structure of acids", "medicine"),
    _laureate("Ian", "Crane", "Northampton", "United Kingdom", "1962", "for their discoveries on the structure of acids", "medicine"),
]
OTHERS = [_laureate(f"P{n}", f"Bird{n}", f"Town{n}", "Norway", str(1914 + n % 40), f"for study number{n}", "medicine") for n in range(300)]


@pytest.mark.parametrize("query, who", [
    ("first woman Nobel literature laureate birth year", "Fay"),
    ("first Indian Nobel literature laureate birthplace", "Gil"),
    ("Nobel twisted ladder medicine laureate born in Pongaroa birth year", "Hal"),  # the Foundation never says "twisted ladder"
])
def test_a_laureate_known_by_being_first_or_by_birthplace(query, who):
    assert [x["firstname"] for x, _ in named(query, LAUREATES + OTHERS)] == [who]


def test_the_first_of_a_nation_is_left_open_when_the_records_disagree():
    """Born in India or at work there: these are two different people, so nothing is claimed."""
    mixed = [LAUREATES[0], LAUREATES[2] | {"bornCountry": "British India (now Bangladesh)", "prizes": [LAUREATES[2]["prizes"][0] | {"affiliations": [{"country": "India"}]}]}]
    assert named("first Indian Nobel laureate birthplace", mixed) == []


def test_a_laureate_the_results_name():
    hits = [Hit("https://a.example", "The twisted ladder and Hal Wren", "Hal Wren and Ian Crane shared the prize.", None, 0), Hit("https://b.example", "Who was Hal Wren?", "Hal Wren was born in Pongaroa.", None, 1)]
    assert [x["firstname"] for x, _ in in_results("Nobel twisted ladder laureate born in Pongaroa", LAUREATES, hits)] == ["Hal"]
    assert in_results("Nobel twisted ladder laureate birth year", LAUREATES, [Hit("https://c.example", "Hal Wren and Ian Crane", "", None, 0)]) == [], "either of them could be meant"


def test_the_address_of_a_search_is_no_answer():
    assert SEARCH_PAGE.search("https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=quack+tower&format=json")
    assert not SEARCH_PAGE.search("https://en.wikipedia.org/wiki/Quack_Tower")


def test_a_note_to_editors_is_not_part_of_an_article():
    page = _article("Quack Lake", "<table class='ambox'><tr><td>This article needs additional citations for verification.</td></tr></table><p>Quack Lake is a lake in Norway.</p>")
    assert "additional citations" not in page.text and "Quack Lake is a lake" in page.text


def test_both_dates_of_a_treaty():
    far = "".join(f"<h2>Part {n}</h2>{FILL}" for n in range(8))
    page = _article("Pond Agreement", f"<p>The Pond Agreement is a treaty on clean water. It was adopted by 40 ponds on 12 December 2015.</p>{far}<h2>Entry into force</h2>"
                    f"<p>The Pond Agreement entered into force on 4 November 2016, when 20 ponds had joined.</p>{far}")
    best = best_passages(page, "Pond Agreement adoption date and entry into force date")
    assert "12 December 2015" in best.content and "4 November 2016" in best.content


def test_an_amendment_is_found_under_its_roman_number():
    from flame.text import amendment, roman
    assert [amendment(x) for x in ("text of the Twenty-second Amendment", "15th Amendment ratified", "First Amendment", "the zoning Amendment")] == [22, 15, 1, 0]
    assert [roman(n) for n in (4, 9, 14, 22, 27)] == ["IV", "IX", "XIV", "XXII", "XXVII"]
    parts = "".join(f"<h2>AMENDMENT {roman(n)}</h2><h3>Section 1.</h3><p>The right of the ducks to vote in pond number{n} shall not be limited, and no person shall be elected there more than {n} times.</p>{FILL}" for n in range(11, 28))
    best = best_passages(_page("https://archives.example.gov/11-27", "The Constitution: Amendments 11-27", parts), "text of the Twenty-second Amendment election limits")
    assert "pond number22" in best.content and "pond number14" not in best.content


def test_the_archives_own_transcript_answers_for_the_constitution():
    from flame.find import founding
    pages = [asyncio.run(founding(q)) for q in ("US Constitution senator minimum age", "Fourth Amendment searches", "Twenty-fourth Amendment poll tax", "amendment to the zoning plan")]
    assert [p[0].url.rsplit("/", 1)[1] if p else "" for p in pages] == ["constitution-transcript", "bill-of-rights-transcript", "amendments-11-27", ""]
