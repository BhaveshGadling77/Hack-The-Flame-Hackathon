"""A mistake in one step must neither cost a whole answer nor go unnoticed."""
import ast
import asyncio
from collections import Counter
from pathlib import Path

import pytest

from flame.fetch import Reply
from flame.find import Finder
from flame.page import parse
from flame.text import steady
from flame.web import Hit

ENGINE = Path(__file__).parent.parent


@pytest.mark.parametrize("file", sorted([*(ENGINE / "flame").glob("*.py"), ENGINE / "server.py"]), ids=lambda f: f.name)
def test_no_name_is_given_twice(file):
    """The second one silently takes the place of the first, wherever the first is used."""
    names = Counter()
    for x in ast.parse(file.read_text()).body:
        if isinstance(x, ast.Assign):
            names.update(n.id for t in x.targets for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
        elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[x.name] += 1
    assert not [n for n, times in names.items() if times > 1]


def test_a_faulty_step_is_left_out(monkeypatch, capsys):
    monkeypatch.setenv("FLAME_STRICT", "0")
    assert steady(lambda x: [][x], 3, otherwise="as before") == "as before"
    assert "IndexError" in capsys.readouterr().err
    monkeypatch.setenv("FLAME_STRICT", "1")
    with pytest.raises(IndexError):
        steady(lambda x: [][x], 3)


def test_one_odd_page_does_not_cost_the_others(monkeypatch):
    monkeypatch.setenv("FLAME_STRICT", "0")

    class Net:
        http = None

        def session(self, *_):
            return None

    class Engine:
        fetcher, asked, leading, beside = Net(), {}, set(), set()

        async def load(self, url, *_, **__):
            return parse(Reply(url, 200, {"content-type": "text/html"}, b"<title>Paper boats</title><p>Paper boats float for an hour.</p>"))
    finder, real = Finder(Engine()), Finder._rank
    hits = [Hit("https://odd.example/boats", "Paper boats"), Hit("https://quack.example/boats", "Paper boats"), Hit("https://pond.example/boats", "Paper boats")]

    async def web(*_, **__):
        return list(hits)

    def rank(self, found, *rest):
        if any("odd.example" in h.url for h in found):
            raise IndexError("no such group")
        return real(self, found, *rest)
    monkeypatch.setattr(Finder, "_web", web)
    monkeypatch.setattr(Finder, "_rank", rank)
    urls = [r["url"] for r in asyncio.run(finder.find("how long do paper boats float"))["results"]]
    assert urls and "https://odd.example/boats" not in urls
