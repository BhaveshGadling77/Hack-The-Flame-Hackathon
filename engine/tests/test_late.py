"""A lookup of the original source that takes long still counts, and none waits for more than it needs."""
import asyncio
import json
import time
from types import SimpleNamespace

from flame import find as finding
from flame import releases as release_notes
from flame.engine import Engine
from flame.page import Page, Slice
from flame.releases import Releases
from flame.web import Hit

DAY = "On 2025-02-06 Quack 3.2.0 was released."


def _page(url, title, text):
    return Page(url, title=title, slices=[Slice("s1", title, "section", text)])


def _found(monkeypatch, looked_up, took=0.6, searched=("https://talk.example.com/quack", "Quack 3.2 release talk"), then=None):
    """The addresses found for a question whose lookup is still under way when the reading starts."""
    monkeypatch.setattr(finding, "LOOKUPS_BY", 0.2)
    texts = {"https://quack.example.org/notes/3.2": ("Quack 3.2 release notes", DAY), "https://talk.example.com/quack": ("Quack 3.2 release talk", "People talk about the Quack 3.2 release here."),
             "https://quack.example.org/ada": ("Ada Pond, who made Quack", "Ada Pond made the first Quack release in 1998.")}

    async def go():
        engine = Engine()
        finder = finding.Finder(engine)

        async def load(url, *_, **__):
            return _page(url, *texts[url])

        async def search(query, days=None, main=True):
            return [Hit(*then)] if then and query == "Ada Pond" else [Hit(*searched)] if searched else []

        async def look_up(query):
            await asyncio.sleep(took)
            return looked_up()
        engine.load, finder.web.search, finder.releases.look_up = load, search, look_up
        try:
            return await finder.find("Quack 3.2 release date", "engineer")
        finally:
            await engine.close()
    return [r["url"] for r in asyncio.run(go()).get("results", [])]


def _notes():
    return [Hit("https://quack.example.org/notes/3.2", "Quack 3.2 release notes", "", "2025-02-06", sure="Quack's own page about 3.2")]


def test_a_lookup_that_ends_while_pages_are_read_still_comes_first(monkeypatch):
    assert _found(monkeypatch, _notes)[:2] == ["https://quack.example.org/notes/3.2", "https://talk.example.com/quack"]


def test_a_late_lookup_is_waited_for_when_the_search_found_nothing(monkeypatch):
    assert _found(monkeypatch, _notes, searched=None) == ["https://quack.example.org/notes/3.2"]


def test_a_name_found_late_is_still_searched_for(monkeypatch):
    found = _found(monkeypatch, lambda: [Hit("https://talk.example.com/quack", "Quack 3.2 release talk", then="Ada Pond")], then=("https://quack.example.org/ada", "Ada Pond, who made Quack"))
    assert "https://quack.example.org/ada" in found


def test_a_late_page_keeps_its_place_among_the_looked_up_ones():
    hits = [Hit("https://b.example.org/", sure="second", place=4), Hit("https://a.example.org/", sure="first", place=1), Hit("https://b.example.org/#top", place=0)]
    assert [(h.url, h.place) for h in sorted(finding._dedupe(hits), key=lambda h: h.place)] == [("https://a.example.org/", 1), ("https://b.example.org/", 4)]
    searched_first = finding._dedupe([Hit("https://c.example.org/"), Hit("https://c.example.org/", sure="looked up", place=3)])
    assert [(h.sure, h.place) for h in searched_first] == [("looked up", 3)]


def _asked(pages):
    """What the notes on a release turn out to be, and how long that took. `pages`: address -> (seconds, text)."""
    async def go():
        async def load(url):
            wait, text = next((v for k, v in pages.items() if k in url), (0, ""))
            await asyncio.sleep(wait)
            return _page(url, "SQLite 3.49", text) if text else Page(url, status=404)
        start = time.monotonic()
        release = {"name": "3.49", "releaseDate": "2025-02-06", "latest": {"name": "3.49.2", "link": "https://sqlite.example.org/log/3_49_2.html"}}
        return await Releases(None, load)._notes("sqlite", release, "https://sqlite.example.org/support"), time.monotonic() - start
    return asyncio.run(go())


def test_the_right_page_does_not_wait_for_the_others(monkeypatch):
    monkeypatch.setattr(release_notes, "A_LITTLE", 0.3)
    told = "SQLite 3.49.0 was released on 2025-02-06."
    best, support, moved = "www.sqlite.org/releaselog/3_49_0", "example.org/support", "example.org/log/3_49_0"
    found, took = _asked({best: (0.05, told), support: (5, told)})
    assert best in found[0] and found[1] and took < 1
    found, took = _asked({best: (0.2, told), moved: (0.05, told)})  # a better address may take a little longer
    assert best in found[0] and took < 1
    found, took = _asked({best: (5, told), moved: (0.05, told)})  # but not forever
    assert moved in found[0] and took < 1
    found, _ = _asked({best: (0.05, "SQLite 3.49 is here."), support: (0.1, "SQLite 3.49 is supported.")})  # no page states the date
    assert best in found[0] and not found[1]
    assert _asked({})[0] is None


def test_the_index_and_the_makers_own_list_are_fetched_together():
    begun = {}

    async def get(url, timeout=None):
        begun[url] = time.monotonic()
        await asyncio.sleep(0.3)
        if "chronology" in url:
            return SimpleNamespace(status=200, text=lambda: "<tr><td><a href='x'>2025-05-29</a></td>\n<td><a href='y'>3.50.0</a></td></tr><tr><td><a href='x'>2025-02-06</a></td>\n<td><a href='y'>3.49.0</a></td></tr>")
        return SimpleNamespace(status=200, text=lambda: json.dumps({"result": {"releases": [{"name": "3", "releaseDate": "2004-06-18"}]}}))

    async def go():
        lookups = Releases(SimpleNamespace(get=get), None)
        return await lookups._about("sqlite"), await lookups._about("sqlite")
    first, again = asyncio.run(go())
    assert [r["name"] for r in first["releases"]] == ["3.50", "3.49"] and again is first and len(begun) == 2
    assert max(begun.values()) - min(begun.values()) < 0.2


def test_a_slow_official_page_is_not_given_up_for_a_copy(monkeypatch):
    """The maker's own page answers late, a copy on a code host at once. The copy is only an answer if the page never comes."""
    monkeypatch.setattr(release_notes, "NOTES_BY", 0.2)
    monkeypatch.setattr(release_notes, "A_LITTLE", 0.6)
    copy = "https://github.com/sqlite/sqlite/blob/main/changes/3.49.md"
    release = {"name": "3.49", "releaseDate": "2025-02-06", "latest": {"name": "3.49.2", "link": "https://sqlite.example.org/log/3_49_2.html"}}

    def told(wait):
        async def load(url):
            if url == copy:
                return _page(url, "SQLite 3.49 release notes", "SQLite 3.49 was released on 2025-02-06.")
            await asyncio.sleep(wait if "www.sqlite.org" in url else 9)
            return _page(url, "SQLite 3.49.0", "SQLite 3.49.0 was released on 2025-02-06.")

        async def search(_):
            return [Hit(copy, "SQLite 3.49 release notes")]
        return asyncio.run(Releases(None, load, search)._told("sqlite", "SQLite", release, "", {"sqlite.org", "github.com/sqlite"}))
    assert "www.sqlite.org" in told(0.5)[0][0]
    assert told(9)[0][0] == copy
