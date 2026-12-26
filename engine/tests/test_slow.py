"""Slow pages are waited for, and every call still answers inside the 20 seconds it is given."""
import time
from concurrent.futures import ThreadPoolExecutor

from test_blockers import find, read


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
