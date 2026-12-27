"""Search replies are kept for a day, so that asking again costs nothing."""
import asyncio
import json
import time

import httpx
import pytest

from flame import kept
from flame.kept import DAY, Kept
from flame.web import WebSearch

ROWS = [("https://duck.test/a", "Ducks", "All about ducks", "2031-05-01")]


def test_a_reply_is_there_again_after_a_restart(tmp_path):
    path = tmp_path / "logs" / "searches.jsonl"
    Kept(path).put("tavily|ducks||", ROWS)
    assert Kept(path).get("tavily|ducks||") == ROWS and Kept(path).get("tavily|geese||") is None


def test_an_old_reply_does_not_count(tmp_path, monkeypatch):
    store = Kept(tmp_path / "searches.jsonl")
    store.put("a", ROWS)
    now = time.time()
    monkeypatch.setattr(kept.time, "time", lambda: now + 3 * 3600)
    assert store.get("a") == ROWS == store.get("a", 30) and store.get("a", 1) is None  # who wants pages of the last day gets a new search
    monkeypatch.setattr(kept.time, "time", lambda: now + DAY + 1)
    assert store.get("a") is None and Kept(store.path).rows == {}


def test_an_empty_reply_and_a_broken_line_are_not_kept(tmp_path):
    path = tmp_path / "searches.jsonl"
    store = Kept(path)
    store.put("a", [])
    store.put("b", ROWS)
    with open(path, "a") as f:
        f.write('{"at": 1, "asked": "c", "re')
    assert set(Kept(path).rows) == {"b"}


def test_the_file_does_not_grow_for_ever(tmp_path):
    path = tmp_path / "searches.jsonl"
    path.write_text("".join(json.dumps({"at": 5, "asked": str(i), "reply": ROWS}) + "\n" for i in range(300)))
    Kept(path)
    assert path.read_text() == ""


def test_the_second_search_asks_no_service_and_no_key_is_written(tmp_path, monkeypatch):
    for name in ("YDC", "BRAVE", "EXA", "SERPER"):
        monkeypatch.delenv(f"{name}_API_KEY", raising=False)
    monkeypatch.setenv("TAVILY_API_KEY", "quack-secret")
    asked = []

    def reply(request):
        asked.append(request.url.host)
        return httpx.Response(200, json={"results": [{"url": u, "title": t, "content": c, "published_date": d} for u, t, c, d in ROWS]})

    async def search():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as http:
            web = WebSearch(type("F", (), {"http": http}))
            web.kept = Kept(tmp_path / "searches.jsonl")
            return [h.url for h in await web.search("ducks")] + [h.url for h in await web.within("duck.test", "ducks")]
    assert asyncio.run(search()) == asyncio.run(search()) == [ROWS[0][0]] * 2
    assert asked == ["api.tavily.com"] * 2 and "quack-secret" not in (tmp_path / "searches.jsonl").read_text()
