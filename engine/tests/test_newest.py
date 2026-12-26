"""Releases: the maker's own announcement, found by the version and roughly the day, and the line of a page that gives them."""
import asyncio
import json

from flame.fetch import Reply
from flame.page import Page, Slice, best_passages, parse
from flame.releases import Releases, addresses, makers_own, recorded
from flame.text import day_said
from flame.web import Hit

ROWS = [{"name": n, "releaseDate": d, "latest": {"name": f"{n}.9", "link": f"https://code.example/quack/v{n}.9"}} for n, d in (("3.4", "2025-01-20"), ("3.3", "2024-10-14"), ("3.2", "2024-04-02"))]


class Index:
    async def get(self, url, session=None, timeout=None):
        links = {"html": "https://quack.org/"}
        body = {"result": [{"name": "quack", "label": "Quack", "aliases": []}]} if url.endswith("/products/") else {"result": {"links": links, "releases": ROWS}}
        return Reply(url, 200, {"content-type": "application/json"}, json.dumps(body).encode())


def _page(url, title, text, day=None):
    return Page(url, title=title, date=day, slices=[Slice("s1", "section", title, f"{title}\n{text}")])


PAGES = {p.url: p for p in [
    _page("https://quack.org/feed/", "Quack news", "Quack 3.3 is out. October 16, 2024. Quack 3.2 is out.", "2024-10-16"),
    _page("https://quack.org/blog/quack-3-3/", "Quack 3.3 is here", "October 16, 2024 by Ada Drake\nToday we are releasing Quack 3.3 for every pond.", "2024-10-16"),
    _page("https://quack.org/blog/quack-3-3-party/", "Quack 3.3 party", "October 12, 2024\nCome and celebrate the upcoming release of Quack 3.3 with us.", "2024-10-12"),
    _page("https://quack.org/blog/quack-3-2/", "Announcing Quack 3.2", "April 2, 2024\nQuack 3.2 is available now.", "2024-04-02"),
    _page("https://quack.org/blog/quack-3-4/", "Quack 3.4 is here", "February 3, 2025\nToday we are releasing Quack 3.4.", "2025-02-03"),
    _page("https://quack.cc/quack-3-3/", "Quack 3.3 released on October 14, 2024", "A friend of the ducks writes about it.", "2024-10-14"),
]}


def _ask(query, found):
    async def load(url):
        return PAGES.get(url) or Page(url, status=404)

    async def search(q):
        return [Hit(u, PAGES[u].title if u in PAGES else "", "", None, i) for i, u in enumerate(found) if any(v in q and v.replace(".", "-") in u or "feed" in u for v in ("3.2", "3.3", "3.4"))]
    return asyncio.run(Releases(Index(), load, search).look_up(query))


FOUND = ["https://quack.cc/quack-3-3/", "https://quack.org/feed/", "https://quack.org/blog/quack-3-3-party/", "https://quack.org/de/blog/quack-3-3/", "https://quack.org/blog/quack-3-2/", "https://quack.org/blog/quack-3-4/"]


def test_the_makers_announcement_is_found_and_its_own_day_counts():
    hits = _ask("newest Quack release as of December 31 2024 official announcement", FOUND)
    assert [h.url for h in hits[:2]] == ["https://quack.org/blog/quack-3-3/", "https://quack.org/blog/quack-3-2/"], "not a fan's site, a feed, a party before the release or the German copy"
    assert "2024-10-16" in hits[0].sure and "maker's own word" in hits[0].sure
    assert hits[0].dated == (("3.3", "2024-10-16"), ("3.2", "2024-04-02"))


def test_a_release_that_came_out_after_the_day_asked_about_is_not_the_newest():
    """The index says January 20, the maker says February 3."""
    assert _ask("newest Quack release as of January 25 2025 official announcement", FOUND)[0].url == "https://quack.org/blog/quack-3-3/"
    assert _ask("newest Quack release as of February 10 2025 official announcement", FOUND)[0].url == "https://quack.org/blog/quack-3-4/"


def test_without_an_announcement_the_table_leads():
    hits = _ask("newest Quack release as of December 31 2024 official announcement", [])
    assert hits[0].url.endswith("/quack") and hits[0].sure and hits[0].dated[0] == ("3.3", "2024-10-14")


def test_whose_site_it_is():
    sites = {"quack.org"}
    assert makers_own("https://blog.quack.org/3-3", "Quack", sites) and makers_own("https://quack-project.net/news", "Quack", set()) and makers_own("https://quacklang.org/news", "Quack", set())
    assert not makers_own("https://quack.cc/3-3", "Quack", sites), "the maker is at quack.org"
    assert not makers_own("https://quackatpoint.com/3-3", "Quack", set()) and not makers_own("https://news.example/quack-3-3", "Quack", sites)
    assert makers_own("https://downloads.apache.org/quack/3.3", "Apache Quack", set()), "a foundation's site with the name in the address"


def test_a_day_or_its_neighbour():
    assert day_said("Released on May 20, 2024", "2024-05-20") == "2024-05-20"
    assert day_said("2024-05-21T01:00", "2024-05-20") == "2024-05-21" and day_said("19 May 2024", "2024-05-20") == "2024-05-19"
    assert day_said("May 25, 2024", "2024-05-20") == ""


def test_a_recorded_release_leads_to_the_page_it_was_recorded_from():
    row = lambda v, day, link: {k: {"value": x} for k, x in {"item": "Q1", "v": v, "day": f"{day}T00:00:00Z", "link": link, "site": "https://quack.org"}.items()}
    rows = recorded([row("8.12.1", "2025-01-24", "https://code.example/quack/v8.12.1"), row("8.12", "2024-12-20", "https://code.example/quack/v8.12.0")])
    assert rows[0]["releaseDate"] == "2024-12-20" and rows[0]["site"] == "https://quack.org"
    assert "https://code.example/quack/v8.12.0" in addresses("quack", rows[0])


FILL = "Many ponds were tidied up and the reeds were cut back so that boats can pass again without trouble. " * 5


def test_the_line_of_the_known_release_beats_that_of_a_newer_one():
    rows = [("5.6.1", "17 Dec 2026"), ("5.5.0", "20 Nov 2025"), ("5.4.1", "21 Nov 2024"), ("5.3.0", "23 Nov 2023")]
    page = Page("https://quack.org/changes", title="Quack 5 changes", slices=[Slice(f"s{i}", "section", f"Version {v}", f"Version {v}\n{day}\n{FILL}") for i, (v, day) in enumerate(rows, 1)])
    best = best_passages(page, "newest Quack release as of December 31 2024 official release date", dated=(("5.4", "2024-11-21"), ("5.3", "2023-11-23")))
    assert "Version 5.4.1\n21 Nov 2024" in best.content


def test_a_day_that_stands_alone_is_sent_with_what_came_out():
    page = Page("https://quack.org/blog/quack-15", title="Quack 15", date="2024-10-21", slices=[
        Slice("s1", "section", "Quack 15", "21 Oct 2024\nBlog"),
        Slice("s2", "section", "Ada Drake", f"Ada Drake\nQuack 15 is officially stable and ready for the pond.\n{FILL}"),
        *(Slice(f"s{i}", "section", f"Part {i}", f"Part {i}\n{FILL}") for i in range(3, 8))])
    best = best_passages(page, "newest Quack major release as of December 31 2024 official announcement", dated=(("15", "2024-10-21"),))
    assert "21 Oct 2024" in best.content and "Quack 15 is officially stable" in best.content


def test_a_short_day_is_completed_from_the_code():
    html = "<title>Release 2.2</title><h1>Quack 2.2</h1><p>ada released this <relative-time datetime='2024-01-20T03:33:00Z'>20 Jan</relative-time></p><p>Seen <time datetime='2024-01-22'>January 22, 2024</time>.</p>"
    text = parse(Reply("https://code.example/quack/v2.2", 200, {"content-type": "text/html"}, html.encode())).text
    assert "20 Jan (2024-01-20)" in text and "January 22, 2024 (" not in text
