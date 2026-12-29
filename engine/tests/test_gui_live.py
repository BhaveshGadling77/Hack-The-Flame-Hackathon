"""Exercise public live search without a provider account, Chrome, or internet access."""
import asyncio
import json
import os
import secrets

import httpx
import pytest
from starlette.testclient import TestClient

import gui
import server
from flame.engine import Engine
from flame.fetch import Blocked, Fetcher, SMALL_HOST_MAX_BYTES
from flame.names import Names
from flame.releases import Releases


@pytest.mark.parametrize("small", ["0", "1"])
def test_public_live_question_streams_the_opened_source(monkeypatch, small):
    monkeypatch.setattr(os, "environ", {
        "GUI_OPEN": "1", "GUI_PASSWORD": secrets.token_urlsafe(),
        "FLAME_TRACE": "0", "FLAME_KEEP": "0", "FLAME_STRICT": "1", "FLAME_LOW_MEMORY": small,
    })
    monkeypatch.setattr(server, "load_env", lambda: None)

    async def skip_startup(self):
        pass

    if small == "0":
        monkeypatch.setenv("YDC_API_KEY", "fixture")
        for cls, method in ((Engine, "warm"), (Releases, "warm"), (Fetcher, "browser")):
            monkeypatch.setattr(cls, method, skip_startup)

    question = "How many ducks live on Hazel Pond?"
    source = "https://birds.example/hazel-pond"
    queries = []

    async def resolve(self, name):
        return ["93.184.216.34"]

    async def respond(self, request):
        results = {"results": {"web": [{"title": "Hazel Pond duck census", "url": source}]}}
        if request.url == "https://api.you.com/mcp/free":
            queries.append(json.loads(request.content)["params"]["arguments"]["query"])
            return httpx.Response(200, json={"result": {"structuredContent": results}})
        if request.url == "https://ydc-index.io/v1/search":
            queries.append(json.loads(request.content)["query"])
            return httpx.Response(200, json=results)
        if request.url == source:
            return httpx.Response(200, html="<h1>Hazel Pond duck census</h1>"
                                  "<p>Exactly 73 ducks live on Hazel Pond according to the spring census.</p>")
        return httpx.Response(404)

    # Keep the in-process ASGI transport intact so the actual three engine routes run.
    monkeypatch.setattr(Names, "find", resolve)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    with TestClient(gui.Gate(gui.make_app())) as client:
        assert client.post("/find", json={}).status_code == 401
        with client.stream("POST", "/demo/ask", json={"query": question}) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("application/x-ndjson")
            events = [json.loads(line) for line in response.iter_lines()]

    assert question in queries
    assert events[-1]["type"] == "done" and not any(e["type"] == "failed" for e in events)
    calls = [e for e in events if e["type"] == "call"]
    assert [e["path"] for e in calls] == ["/find", "/inspect", "/open"]
    find, inspect, opened = calls
    assert find["reply"]["results"][0]["url"] == inspect["request"]["url"] == source
    assert opened["request"]["slice_id"] == inspect["reply"]["outline"][0]["slice_id"]
    assert "73 ducks" in opened["reply"]["content"]
    assert any(e["type"] == "page" and e["part"] == "source" and e["url"] == source for e in events)


def test_public_limits_and_missing_password(monkeypatch):
    monkeypatch.setattr(os, "environ", {
        "GUI_OPEN": "1", "GUI_HOURLY_LIMIT": "1", "GUI_DAILY_LIMIT": "2",
        "FLAME_LOW_MEMORY": "1", "FLAME_KEEP": "0",
    })
    monkeypatch.setattr(server, "load_env", lambda: None)
    app = gui.make_app()
    with TestClient(gui.Gate(app)) as client:
        assert client.get("/health").status_code == client.get("/").status_code == 200
        for path in ("/find", "/inspect", "/open"):
            assert client.post(path, json={}).status_code == 403

        def check(visitor):
            return client.post("/demo/locked", json={"url": "file:///invalid"},
                               headers={"X-Forwarded-For": visitor}).status_code

        assert [check(who) for who in ("a", "a", "b", "c")] == [200, 429, 200, 429]
        assert client.get("/demo/recorded/ibm").status_code == 200
        assert app.state.engine.fetcher._pw is None


def test_small_host_bounds_downloads_and_disables_chrome(monkeypatch):
    monkeypatch.setenv("FLAME_LOW_MEMORY", "1")

    async def check():
        fetcher = Fetcher()
        try:
            with pytest.raises(RuntimeError, match="disabled"):
                await fetcher.browser()
            oversized = httpx.Response(200, content=b"x" * (SMALL_HOST_MAX_BYTES + 1))
            with pytest.raises(Blocked, match="too large"):
                await fetcher._body(oversized, "GET")
        finally:
            await fetcher.close()
    asyncio.run(check())
