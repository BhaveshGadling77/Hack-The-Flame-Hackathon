"""Several keys for one search service: when one is used up, the next takes over within the same search."""
import asyncio
import json
import os

import httpx
import pytest

from flame.web import WebSearch, keys

NAMES = ("YDC_API_KEY", "BRAVE_API_KEY", "TAVILY_API_KEY", "EXA_API_KEY", "SERPER_API_KEY")


@pytest.fixture
def services(monkeypatch):
    """Made-up search services. `says[key]` is the status and text a key gets, everything else gets one result."""
    for name in NAMES:
        for n in ("", *(f"_{i}" for i in range(2, 10))):
            monkeypatch.delenv(name + n, raising=False)
    says, asked = {}, []

    def answer(request):
        key = request.headers.get("authorization", "").removeprefix("Bearer ") or request.headers.get("x-api-key", "")
        asked.append((request.url.host, key))
        status, text = says.get(key, (200, ""))
        if status != 200 or text:
            return httpx.Response(status, text=text)
        rows = [{"url": f"https://example.org/{key or 'free'}", "link": f"https://example.org/{key}", "title": "A page", "content": "Words"}]
        if "mcp/free" in str(request.url):
            return httpx.Response(200, json={"result": {"structuredContent": {"results": {"web": rows}}}})
        return httpx.Response(200, json={"results": rows, "organic": rows})

    class Fetcher:
        http = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    return monkeypatch.setenv, says, asked, WebSearch(Fetcher)


def found(web, query="blue herons"):
    return [h.url.rsplit("/", 1)[1] for h in asyncio.run(web.search(query))]


def test_keys_are_read_from_numbered_lines_and_lists(services):
    setenv, *_ = services
    setenv("TAVILY_API_KEY", "a, b")
    setenv("TAVILY_API_KEY_2", "c")
    setenv("TAVILY_API_KEY_4", "a")
    assert keys("TAVILY_API_KEY") == ["a", "b", "c"] and keys("EXA_API_KEY") == []


@pytest.mark.parametrize("status,text", [(432, "over the limit"), (401, "bad key"), (400, '{"message":"Not enough credits"}'), (429, "slow down")])
def test_the_next_key_takes_over_at_once(services, status, text):
    setenv, says, asked, web = services
    setenv("TAVILY_API_KEY", "old")
    setenv("TAVILY_API_KEY_2", "new")
    says["old"] = (status, text)
    assert found(web) == ["new"]
    assert found(web, "grey herons") == ["new"]
    assert [k for _, k in asked] == ["old", "new", "new"]  # the used up key is not tried again


def test_a_later_key_is_kept_in_reserve(services):
    setenv, says, asked, web = services
    setenv("TAVILY_API_KEY", "first,second")
    assert found(web) == ["first"] and [k for _, k in asked] == ["first"]


def test_a_fault_of_the_service_does_not_use_up_the_keys(services):
    setenv, says, asked, web = services
    setenv("TAVILY_API_KEY", "first,second")
    says["first"] = (500, "out of order")
    assert found(web) == ["free"]  # the keyless service stands in
    assert not web.resting and "first" not in web.last_error
    assert [k for _, k in asked].count("first") == 1  # it did answer, so asking again would not help


def test_a_connection_that_drops_for_a_moment_is_tried_again(services):
    setenv, says, asked, web = services
    setenv("TAVILY_API_KEY", "spent,good")
    says["spent"] = (432, "limit")
    working, down = web._json, [httpx.ConnectTimeout("no signal")]

    async def shaky(*what, **more):
        if "good" in str(more) and down:
            raise down.pop()
        return await working(*what, **more)
    web._json = shaky
    assert sorted(found(web)) == ["free", "good"]
    assert [k for _, k in asked].count("spent") == 1  # only the keys that work are asked again
    asked.clear()
    assert found(web, "grey herons") == ["good"] and len(asked) == 1  # nothing is asked twice when the connection is fine


def test_a_connection_that_stays_away_is_tried_twice_and_reported(services):
    setenv, _, asked, web = services
    setenv("TAVILY_API_KEY", "good")
    tries = []

    async def gone(*what, **more):
        tries.append(what)
        raise httpx.ConnectError("no network")
    web._json = web.http.post = gone
    try:
        assert found(web) == [] and web.last_error  # an outage, not "nothing exists"
        assert len([t for t in tries if "tavily" in str(t)]) == 2
    finally:
        del web.http.post


def test_the_keyless_service_rests_when_its_limit_is_reached(services):
    _, says, asked, web = services
    says[""] = (200, json.dumps({"result": {"isError": True, "content": [{"text": "Error: Free tier limit exceeded."}]}}))
    assert found(web) == [] and found(web, "grey herons") == []
    assert len(asked) == 1 and web.last_error  # an outage, not "nothing exists"


def test_a_search_of_one_site_goes_on_with_the_next_key(services):
    setenv, says, asked, web = services
    setenv("SERPER_API_KEY", "empty")
    setenv("TAVILY_API_KEY", "old,new")
    says["empty"], says["old"] = (400, "Not enough credits"), (432, "limit")
    assert [h.url for h in asyncio.run(web.within("example.org", "herons"))] == ["https://example.org/new"]


def test_a_key_added_under_a_name_that_is_taken_still_counts(tmp_path, monkeypatch):
    import server
    for name in ("QUACK_API_KEY", "QUACK_API_KEY_2", "QUACK_API_KEY_3", "QUACK_PORT"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    (tmp_path / ".env").write_text("# keys\nQUACK_API_KEY=first\nQUACK_API_KEY_2='old'\nexport QUACK_PORT=1\nQUACK_API_KEY_2=\nQUACK_API_KEY_2=new\nQUACK_API_KEY_2=old\nQUACK_API_KEY_3=\nQUACK_PORT=2\n")
    monkeypatch.setattr(server, "HERE", tmp_path)
    server.load_env()
    assert keys("QUACK_API_KEY") == ["first", "old", "new"]
    assert os.environ["QUACK_PORT"] == "1"
    monkeypatch.setenv("QUACK_API_KEY", "")  # switched off from outside
    server.load_env()
    assert keys("QUACK_API_KEY") == ["old", "new"]
