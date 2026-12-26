"""Which release is meant by "major", which page announces it, and that one silent site costs neither the answer nor the time."""
import asyncio
import re
import time

import httpcore
import httpx
import pytest

from flame import find as finding
from flame import releases
from flame.engine import Engine
from flame.fetch import Fetcher, Reply
from flame.names import Backend
from flame.page import Page, Slice
from flame.releases import Releases, firsts
from flame.text import version_form
from flame.web import Hit


def _line(*rows):
    return [{"name": n, "releaseDate": d} for n, d in rows]


GRAPH = _line(("12.1", "2025-07-22"), ("12.0", "2025-05-05"), ("11.6", "2025-03-25"), ("11.0", "2024-05-14"), ("10.4", "2024-03-06"), ("10.0", "2023-06-12"))
OFFICE = _line(("24.8", "2024-08-22"), ("24.2", "2024-01-31"), ("7.6", "2023-08-21"), ("7.5", "2023-02-02"), ("7.0", "2020-08-05"))
SEARCHER = _line(("8.17", "2024-12-12"), ("8.16", "2024-11-12"), ("7", "2019-04-10"), ("6", "2017-11-14"))
KUBE = _line(("1.33", "2025-04-23"), ("1.32", "2024-12-11"), ("1.31", "2024-08-13"))


@pytest.mark.parametrize("line, day, names", [
    (GRAPH, "2025-08-01", ["12.0", "11.0", "10.0"]),  # the first of every line, not the newest patch or feature release
    (OFFICE, "2025-01-31", []),  # called after the year: 24.8 is a major release itself
    (SEARCHER, "2025-01-31", []),  # the list does not go back to 8.0, so nobody knows its day
    (KUBE, "2025-05-01", []),  # 1.x for ten years
])
def test_the_first_release_of_every_major_version(line, day, names):
    assert [r["name"] for r in firsts(line, day)] == names


@pytest.mark.parametrize("query, line, names", [
    ("newest Graph major release as of August 1 2025", GRAPH, ["12.0", "12.1"]),
    ("previous to newest Graph major release as of August 1 2025", GRAPH, ["11.0", "12.0"]),
    ("newest Graph feature release as of August 1 2025", GRAPH, ["12.1", "12.0"]),
    ("newest Graph 11.x release as of August 1 2025", GRAPH, ["11.6", "11.0"]),
    ("newest Office major release as of January 31 2025", OFFICE, ["24.8", "24.2"]),
    ("newest WordPress major release as of August 1 2025", GRAPH, ["12.1", "12.0"]),  # its makers call each of them a major release
])
def test_what_a_major_release_is(query, line, names):
    assert [r["name"] for r in Releases(None, None).choose(query, line)] == names


def test_a_version_as_people_write_it():
    said = lambda v, text: bool(re.search(version_form(v), text))
    assert said("12.0", "Graph 12 is here") and said("12.0", "Graph 12.0.0") and not said("12.0", "Graph 12.1") and not said("12.0", "Graph 112")
    assert said("24.8", "Office 24.8.1") and not said("24.8", "Office 24.80")


def _page(url, title, text, day=None):
    return Page(url, title=title, date=day, slices=[Slice("s1", "section", title, f"{title}\n{text}")])


ITSELF = _page("https://pond.org/blog/pond-248/", "Pond 24.8, for ducks who like quiet", "August 22, 2024\nPond 24.8 is available for all ducks.", "2024-08-22")
FOLLOW_UP = _page("https://pond.org/blog/pond-24-8-1/", "Pond 24.8.1, the first fix for the recently announced Pond 24.8 family, is available", "September 12, 2024\nPond 24.8.1 is available.", "2024-09-12")


def _announced(monkeypatch, pages, found, slow=(), day="2024-07-09"):
    """The announcement that is picked for Pond 24.8, when the index has another day for it."""
    monkeypatch.setattr(releases, "ANNOUNCED_BY", 0.6)
    by_url = {p.url: p for p in pages}

    async def load(url):
        if url in slow:
            await asyncio.sleep(30)
        return by_url.get(url) or Page(url, status=404)

    async def search(q):
        return [Hit(u, by_url[u].title if u in by_url else "Pond 24.8", "", None, i) for i, u in enumerate(found)]

    return asyncio.run(Releases(None, load, search)._announced("Pond", {"name": "24.8", "releaseDate": day}, {"pond.org"}))


def test_a_release_is_announced_by_its_own_page_not_by_that_of_its_first_fix(monkeypatch):
    hit = _announced(monkeypatch, [FOLLOW_UP, ITSELF], [FOLLOW_UP.url, ITSELF.url])
    assert (hit.url, hit.date) == (ITSELF.url, "2024-08-22")
    assert _announced(monkeypatch, [FOLLOW_UP], [FOLLOW_UP.url]) is None  # it does not say when 24.8 came out
    assert _announced(monkeypatch, [FOLLOW_UP], [FOLLOW_UP.url], day="2024-09-12").url == FOLLOW_UP.url  # but the first one fit for use can have such a number


def test_a_page_that_never_answers_does_not_cost_the_others(monkeypatch):
    begun = time.monotonic()
    hit = _announced(monkeypatch, [ITSELF], ["https://pond.org/news/pond-24-8-is-out/", ITSELF.url], slow={"https://pond.org/news/pond-24-8-is-out/"})
    assert hit.url == ITSELF.url and time.monotonic() - begun < 2


def test_the_announcement_does_not_wait_for_a_silent_code_host(monkeypatch):
    row = {"name": "24.8", "releaseDate": "2024-08-22", "latest": {"name": "24.8.5", "link": "https://github.com/pond/pond/releases/tag/v24.8.5"}}

    async def load(url):
        if "github.com" in url:
            await asyncio.sleep(30)
        return ITSELF if url == ITSELF.url else Page(url, status=404)

    async def search(q):
        return [Hit(ITSELF.url, ITSELF.title)]
    begun = time.monotonic()
    told = asyncio.run(Releases(None, load, search)._told("pond", "Pond", row, "", {"pond.org"}))
    assert told[0][:2] == (ITSELF.url, "2024-08-22") and time.monotonic() - begun < 2


def test_two_official_pages_end_the_search(monkeypatch):
    """The others would never be shown, so nothing waits for them."""
    sure = [Hit(f"https://pond.org/notes/{v}", f"Pond {v} release notes", "", d, 0, sure=f"Pond's own page about {v}") for v, d in (("24.8", "2024-08-22"), ("24.2", "2024-01-31"))]

    async def go():
        engine = Engine()
        finder = finding.Finder(engine)

        async def load(url, *_, **__):
            if "proxy" in url:
                await asyncio.sleep(30)
            return _page(url, f"Pond {url.split('/')[-1]} release notes", "Pond came out.", "2024-08-22")

        async def search(query, days=None, main=True):
            return [Hit("https://proxy.example/pond", "Pond 24.8 release, copied")]

        async def look_up(query):
            return sure
        engine.load, finder.web.search, finder.releases.look_up = load, search, look_up
        begun = time.monotonic()
        try:
            return [r["url"] for r in (await finder.find("newest Pond release"))["results"]], time.monotonic() - begun
        finally:
            await engine.close()
    urls, took = asyncio.run(go())
    assert urls == [h.url for h in sure] and took < 6


class Line:
    closed = False

    async def aclose(self):
        self.closed = True


def _connect(plan, addresses=("9.9.9.9",), timeout=5):
    """Opens a connection when the attempts go as planned: seconds until it is there, or an error."""
    class Inner:
        tried = []

        async def connect_tcp(self, address, port, timeout=None, **_):
            step = plan[len(self.tried)]
            self.tried.append(address)
            if isinstance(step, Exception):
                raise step
            await asyncio.sleep(step)
            return Line()

    class Known:
        async def find(self, name):
            return list(addresses)

    async def go():
        begun, inner = time.monotonic(), Inner()
        inner.tried = []
        try:
            got = await Backend(inner, Known()).connect_tcp("pond.org", 443, timeout=timeout)
        except Exception as e:
            got = e
        return got, inner.tried, time.monotonic() - begun
    return asyncio.run(go())


def test_a_lost_packet_costs_little():
    got, tried, took = _connect([30, 0.05, 30])
    assert isinstance(got, Line) and len(tried) == 2 and took < 1.2


def test_a_refusal_is_final_for_that_address_only():
    no = httpcore.ConnectError("refused")
    got, tried, took = _connect([no, no, no])
    assert got is no and tried == ["9.9.9.9"] and took < 0.3
    got, tried, _ = _connect([no, 0.01, 0.01], ("9.9.9.9", "8.8.8.8"))
    assert isinstance(got, Line) and tried == ["9.9.9.9", "8.8.8.8"]
    got, _, took = _connect([30, 30, 30], timeout=1)
    assert isinstance(got, (httpcore.ConnectTimeout, httpcore.ConnectError)) and took < 1.6


def test_a_cut_connection_is_tried_again():
    async def go(errors):
        fetcher, asked = Fetcher(), []

        async def request(method, url, session=None, data=None, timeout=None):
            asked.append(url)
            if len(asked) <= len(errors):
                raise errors[len(asked) - 1]
            return Reply(url, 200, {}, b"here")
        fetcher.request = request
        try:
            return (await fetcher.get("https://pond.org/")).status, len(asked)
        except httpx.HTTPError as e:
            return type(e).__name__, len(asked)
        finally:
            await fetcher.close()
    cut = httpx.ReadError("cut")
    assert asyncio.run(go([cut, cut, cut])) == (200, 4) and asyncio.run(go([cut] * 9)) == ("ReadError", 4)
    assert asyncio.run(go([httpx.ConnectError("No such host: pond.org")] * 9)) == ("ConnectError", 1)
