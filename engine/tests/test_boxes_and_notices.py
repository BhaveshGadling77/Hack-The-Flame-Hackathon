"""Tables drawn with plain boxes, notices that replace one another, and texts for a certain reader. Everything in here is invented."""
from datetime import date

import pytest

from flame import roles, timeline
from flame.fetch import Reply
from flame.page import Page, Slice, best_passages, parse_html, stamped
from flame.text import words
from flame.versions import asked

INTRO = "<h1>Plans</h1><p>Text about the plans of this pond, for every duck that wants to read about it before it chooses one.</p>"


def _page(body, css=""):
    return parse_html(Reply("http://pond.test/p", 200, {"content-type": "text/html"}, f"<html><head><title>Pond</title><style>{css}</style></head><body><main>{INTRO}{body}</main></body></html>".encode()))


def _row(*cells, tag="div", kind="row"):
    return f"<div class={kind}>{''.join(f'<{tag}>{c}</{tag}>' for c in cells)}</div>"


@pytest.mark.parametrize("body, css, line", [
    ("<div role=table>" + "".join(f"<div role=row><span role=cell>{a}</span><span role=cell>{b}</span></div>" for a, b in (("Plan", "Seats"), ("Free", 3), ("Team", 25))) + "</div>", "", "Team | 25"),
    ("<div class=g>" + "".join(f"<div>{x}</div>" for x in ("Plan", "Seats", "Storage", "Free", "3", "1 GB", "Team", "25", "100 GB")) + "</div>", ".g{display:grid;grid-template-columns:repeat(3,1fr)}", "Team | 25 | 100 GB"),
    ("<div class='price-table'>" + _row("Plan", "Seats", kind="'row head'") + _row("Free", 3) + _row("Team", 25) + "</div>", "", "Team | 25"),
    ("<table><tr><th>Feature<th>Free<th>Team</tr><tr><td>Diving<td><i class='icon icon-cross'></i><td><i class='icon icon-check'></i></tr></table>", "", "Diving | no | yes"),
])
def test_a_table_made_of_boxes_is_read_as_one(body, css, line):
    text = "\n".join(s.content for s in _page(body, css).slices)
    assert line in text, text


@pytest.mark.parametrize("body", [
    "<div class=grid>" + "".join(f"<div class=card><h3>{n}</h3><p>{x} seats</p></div>" for n, x in (("Free", "Three"), ("Team", 25), ("Max", 500))) + "</div>",
    "<div class=people>" + "".join(_row(a, b, tag="span", kind="duck") for a, b in (("Ada Pond", "Editor"), ("Bo Reed", "Writer"), ("Cy Drake", "Photos"))) + "</div>",
    "<div class=list>" + "".join(f"<div class=item><a href=/{i}>{t}</a><span>{d}</span></div>" for i, (t, d) in enumerate((("New pond opens in May", "3 May 2026"), ("Old pond closes", "4 June 2026"), ("Pond of the year", "9 July 2026")))) + "</div>",
])
def test_cards_people_and_news_are_not_tables(body):
    assert not [s for s in _page(body).slices if s.kind in ("table", "chart")]


def test_the_length_of_a_bar_is_its_value():
    bars = "".join(f"<div class=col><div class=bar style='height:{h}%'></div><span>{d}</span></div>" for d, h in (("Mon", 40), ("Tue", 85), ("Wed", 10)))
    found = [s for s in _page(f"<div class=chart>{bars}</div>").slices if s.kind == "chart"]
    assert found and "Tue" in found[0].content and "85" in found[0].content


THIS = date.today().year


def _fees(*notices):
    return [(f"https://pond.test/{i}", f"Fee notice {i}", day, text) for i, (day, text) in enumerate(notices)]


def test_a_notice_that_has_taken_effect_replaces_the_one_before():
    pages = _fees((f"{THIS - 2}-01-05", "The landing fee is 41 euros a week."), (f"{THIS - 1}-01-05", f"From 1 February {THIS - 1} the landing fee is 46 euros a week."), (f"{THIS - 1}-02-05", f"From 1 January {THIS + 1} the landing fee is 52 euros a week."))
    gone = timeline.replaced("what is the landing fee a week", pages)
    assert {i: best for i, (best, _) in gone.items()} == {0: 1, 2: 1} and "only holds from" in gone[2][1]


def test_the_day_of_the_question_decides():
    pages = _fees(("2023-01-05", "The landing fee is 41 euros a week."), ("2024-01-05", "From 1 February 2024 the landing fee is 46 euros a week."))
    assert timeline.replaced("landing fee a week on 1 June 2023", pages) == {1: (0, "only holds from 2024-02-01")}


def test_pages_about_different_things_do_not_replace_each_other():
    pages = _fees((f"{THIS - 2}-01-05", "The landing fee is 41 euros a week."), (f"{THIS - 1}-01-05", "The pond has 300 ducks and nine swans."))
    assert timeline.replaced("what is the landing fee a week", pages) == {}


def test_two_pages_that_say_the_same_do_not_replace_each_other():
    pages = _fees((f"{THIS - 3}-01-05", "1962: The year the pond opened for the fair."), (f"{THIS - 1}-06-05", "The pond opened in 1962, the year of the fair, with 40 ducks."))
    assert timeline.replaced("year the pond opened", pages) == {}
    moved = _fees((f"{THIS - 1}-01-05", f"The pond opens for ducks on 3 May {THIS}."), (f"{THIS - 1}-06-05", f"The pond opens for ducks on 10 May {THIS}."))
    assert 0 in timeline.replaced("when does the pond open for ducks", moved)


def test_a_newer_sentence_about_something_else_replaces_nothing():
    pages = _fees((f"{THIS - 1}-01-05", "The free plan of the pond includes 100,000 swims per day."), (f"{THIS - 1}-06-05", "The free plan of the pond includes 1,000 dives per day."))
    assert timeline.replaced("pond free plan swims per day", pages) == {}


def test_the_same_page_in_the_manual_of_an_older_version():
    pages = [(f"https://docs.pond.test/{v}/limits", "Limits", None, f"A nest holds {n} eggs at most.") for v, n in (("2.1", 9), ("3.0", 12))]
    assert timeline.replaced("how many eggs does a nest hold", pages)[0][0] == 1
    assert 0 not in timeline.replaced("how many eggs does a nest hold in version 2.1", pages)
    rooms = [(f"https://pond.test/rooms/{n}/price", "Price", None, f"This room is {x} euros a night.") for n, x in ((12, 90), (14, 95))]
    assert timeline.replaced("what does the room cost a night", rooms) == {}  # neither replaces the other


@pytest.mark.parametrize("query, version", [("Pond 2.1 nest limits", "2.1"), ("nest limits in version 2.1", "2.1"), ("nest limits of the v3 API", "3"), ("which TLS version 1.3 ciphers", ""), ("room 12 on 3 May", ""), ("nest limits", "")])
def test_the_version_in_a_question(query, version):
    assert asked(query) == version


def test_a_text_suits_the_reader_whose_words_it_uses():
    texts = ["Pupils in class learn how a pond works. The lesson has homework for every grade.", "The pond pump needs 230 volts. Check the wire, the breaker and the ground of the panel.", "A pond has water, plants and fish in it, and many people like that."]
    best = lambda role: max(range(3), key=roles.fit(roles.related(role), [words(t) for t in texts], {"pond"}).__getitem__)
    assert best("primary school teacher") == 0 and best("electrician who works alone") == 1


def test_words_that_only_turn_up_for_this_reader():
    heard = roles.echo(["duck pension relief", "pension rules for ducks"], ["duck food", "duck ponds and rules"])
    assert heard["pension"] > heard.get("rules", 0) and "duck" not in heard


def test_the_day_of_the_page_goes_along_when_the_piece_does_not_say_it():
    text = "Quack 3.4 is here\nToday we are releasing Quack 3.4 for every pond."
    page = Page("https://quack.org/blog/quack-3-4", title="Quack 3.4 is here", date="2025-02-03", slices=[Slice("s1", "section", "Quack 3.4 is here", text)])
    page.stated = "Published 2025-02-03"
    piece = page.slices[0]
    assert "2025-02-03" in stamped(page, piece, ["2025-02-03"]).content
    assert stamped(page, piece, ["2024-01-01"]).content == piece.content  # another day is not the answer
