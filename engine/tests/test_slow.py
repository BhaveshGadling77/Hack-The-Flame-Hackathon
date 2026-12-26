"""Slow pages are waited for, and every call still answers inside the 20 seconds it is given."""
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_blockers import find, read

from flame import engine
from flame.engine import read_in_time
from flame.fetch import Reply


def test_a_slow_long_shot_is_read_to_the_end(call, site):
    start = time.monotonic()
    results = find(call, site, "heron wharf toll")
    took = time.monotonic() - start
    slow = next(r for r in results if r["url"].endswith("/heron/notice"))
    assert "Not opened" not in slow["why"], slow
    assert 10 < took < 19, took


def test_many_searches_at_once_all_answer_in_time(call, site):
    def one(n):
        start = time.monotonic()
        results = find(call, site, f"gull island ferry times archive {n}")
        return time.monotonic() - start, len(results)
    with ThreadPoolExecutor(12) as pool:
        out = list(pool.map(one, range(12)))
    assert all(15 < took < 19 and n >= 5 for took, n in out), out  # one page never answers, so each waits until the last moment
    print(sorted(round(took, 1) for took, _ in out))


def test_a_crawling_download_is_finished_in_parts(call, site):
    start = time.monotonic()
    page = call("inspect", url=f"{site}/lamp-log.txt", query="lantern fuel reserve litres")
    took = time.monotonic() - start
    text = call("open", url=f"{site}/lamp-log.txt", slice_id=page["outline"][0]["slice_id"])["content"]
    assert "730 litres" in text and took < 12, (took, text[:200])


def _odd(html):
    return Reply("https://pond.example/odd", 200, {"content-type": "text/html"}, f"<html><title>Pond</title><body>{html}<p>Ducks swim here.</p></body></html>".encode())


def test_no_stylesheet_keeps_a_helper_busy():
    """A font packed into one long line, comments that never end and blocks that never close: each once took minutes."""
    for css in ("x" * 1_500_000, "/* a " * 200_000, "a{b:c;" * 200_000):
        started = time.monotonic()
        assert "Ducks swim" in read_in_time(_odd(f"<style>.gone{{display:none}} {css}</style><p class='gone'>Secret.</p>")).text
        assert time.monotonic() - started < 3


def test_styles_still_hide_what_they_hid():
    css = "/* a { */ .gone, p.off { display: none } /* } */ @media print { .ink { display: none } } .x{color:red}.late{visibility:hidden}"
    text = read_in_time(_odd(f"<style>{css}</style><p class='gone'>One.</p><p class='off'>Two.</p><p class='ink'>Three.</p><p class='late'>Four.</p>")).text
    assert "Three." in text and not any(x in text for x in ("One.", "Two.", "Four."))


def test_a_page_nested_very_deeply_is_still_read():
    assert "Ducks swim" in read_in_time(_odd("<div>" * 3000 + "x" + "</div>" * 3000)).text


def test_reading_one_page_ends_after_its_time(monkeypatch):
    monkeypatch.setattr(engine, "parse", lambda *_: re.findall(r"(?:a+)+$", "a" * 60 + "b"))
    with pytest.raises(TimeoutError):
        read_in_time(_odd(""), limit=0.3)
