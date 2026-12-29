"""HTTP server for the agent-search/1 contract: POST /find, /inspect, /open."""
import argparse
import asyncio
import contextlib
import json
import os
import time
from pathlib import Path

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from flame.engine import Engine
from flame.fetch import Blocked
from flame.find import Finder
from flame.kept import Kept

HERE = Path(__file__).parent
LIMITS = {"/find": 64 * 1024, "/inspect": 64 * 1024, "/open": 256 * 1024}
BUDGET = {"/find": 19, "/inspect": 57, "/open": 57}  # large sources are allowed 60 seconds


def allow_open_files(wanted=4096):
    """A terminal often allows 256 open files, and every connection is one. Many downloads at once need more."""
    with contextlib.suppress(ImportError, ValueError, OSError):  # Windows has no such limit
        import resource
        now, most = resource.getrlimit(resource.RLIMIT_NOFILE)
        if now != resource.RLIM_INFINITY and now < wanted:
            resource.setrlimit(resource.RLIMIT_NOFILE, (wanted if most == resource.RLIM_INFINITY else min(wanted, most), most))


def load_env():
    """Settings from .env; what is set outside counts first. A search key added under a name that is already taken is kept as well."""
    path, found = HERE / ".env", {}
    for line in path.read_text().splitlines() if path.exists() else []:
        key, eq, value = line.strip().partition("=")
        if eq and not key.startswith("#") and (value := value.strip().strip("\"'")):
            found.setdefault(key.removeprefix("export ").strip(), []).append(value)
    for key, values in found.items():
        os.environ.setdefault(key, ",".join(dict.fromkeys(values)) if "_API_KEY" in key else values[0])


class BadRequest(Exception):
    pass


def text(body, name, allow_none=False):
    v = body.get(name)
    if v is None and allow_none:
        return None
    if not isinstance(v, str) or (name != "query" and not v.strip()):
        raise BadRequest(f"'{name}' must be a string.")
    return v


def account_of(body):
    a = body.get("account")
    if a is None:
        return None
    if not isinstance(a, dict):
        raise BadRequest("'account' must be an object.")
    return {k: a[k] if isinstance(a.get(k), str) else "" for k in ("username", "password", "login_url", "cookie")}


def make_app() -> Starlette:
    state = {}

    @contextlib.asynccontextmanager
    async def lifespan(app):
        load_env()
        state["engine"] = Engine()
        state["finder"] = Finder(state["engine"])
        app.state.engine, app.state.finder = state["engine"], state["finder"]  # for gui.py, which shows what they do
        if os.environ.get("FLAME_KEEP", "1") == "1":
            state["finder"].web.kept = Kept(HERE / "logs" / "searches.jsonl")
        if not state["engine"].fetcher.low_memory:
            for start in (state["engine"].fetcher.browser(), state["engine"].warm(), state["finder"].releases.warm()):  # so the first request isn't slow
                asyncio.create_task(start).add_done_callback(lambda t: t.cancelled() or t.exception())
        yield
        await state["engine"].close()

    async def run(path, body):
        account = account_of(body)
        if path == "/find":
            fresh = body.get("freshness")
            if fresh is not None and not (isinstance(fresh, dict) and isinstance(fresh.get("max_age_days"), int) and fresh["max_age_days"] > 0):
                raise BadRequest("'freshness' must be null or {max_age_days: positive integer}.")
            source = body.get("source") if isinstance(body.get("source"), dict) else None
            so_far = []
            try:
                return await asyncio.wait_for(state["finder"].find(text(body, "query"), text(body, "role", True), fresh, source, account, so_far), BUDGET[path] - 0.5)
            except asyncio.TimeoutError:
                if not so_far:
                    raise
                return {"results": so_far}
        if path == "/inspect":
            return await state["engine"].inspect(text(body, "url"), text(body, "query", True) or "", account)
        return await state["engine"].open(text(body, "url"), text(body, "slice_id"), account)

    async def handle(request: Request):
        path, started, body = request.url.path, time.monotonic(), None

        def error(code, message):
            return {"error": {"code": code, "message": message}}
        try:
            body = await request.json()
            if not isinstance(body, dict) or body.get("contract") != "agent-search/1":
                raise BadRequest("Expected a JSON object with contract 'agent-search/1'.")
            answer = await asyncio.wait_for(run(path, body), BUDGET[path])
        except (BadRequest, json.JSONDecodeError, UnicodeDecodeError) as e:
            answer = error("unsupported", str(e) or "Invalid request.")
        except Blocked as e:
            answer = error("blocked", str(e))
        except (httpx.ConnectError, httpx.UnsupportedProtocol, httpx.InvalidURL):
            answer = error("not_found", "That address could not be reached.")
        except (asyncio.TimeoutError, httpx.TimeoutException):
            answer = error("internal", "The source took too long. Trying again may work.")
        except Exception as e:
            answer = error("internal", f"{type(e).__name__} while reading the source.")
        raw = json.dumps(answer, ensure_ascii=False, separators=(",", ":"))
        if len(raw.encode()) > LIMITS[path]:
            key = {"/find": "results", "/inspect": "outline"}.get(path)
            while key and len(json.dumps(answer, ensure_ascii=False).encode()) > LIMITS[path]:
                answer[key] = answer[key][: len(answer[key]) * 2 // 3]
        trace(path, body, answer, time.monotonic() - started)
        return JSONResponse(answer)

    return Starlette(routes=[Route(p, handle, methods=["POST"]) for p in LIMITS], lifespan=lifespan)


def trace(path, body, answer, seconds):
    """A local record of each call, for debugging practice runs. Accounts are never written."""
    if os.environ.get("FLAME_TRACE", "1") != "1":
        return
    safe = {k: ("[not logged]" if k == "account" else v) for k, v in body.items()} if isinstance(body, dict) else None
    folder = HERE / "logs"
    folder.mkdir(exist_ok=True)
    with open(folder / "trace.jsonl", "a") as f:
        f.write(json.dumps({"at": time.strftime("%H:%M:%S"), "path": path, "ms": round(seconds * 1000), "request": safe, "answer": answer}, ensure_ascii=False) + "\n")


app = make_app()

if __name__ == "__main__":
    allow_open_files()
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8787)
    uvicorn.run(app, host="127.0.0.1", port=p.parse_args().port, log_level="warning")
