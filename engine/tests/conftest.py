import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("FLAME_STRICT", "1")  # a faulty step is an error here, and only here

import httpx
import pytest
import uvicorn

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(Path(__file__).parent))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def site():
    import site_app
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(site_app.app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


@pytest.fixture(scope="session")
def call():
    port = free_port()
    env = os.environ | {"FLAME_ALLOW_LOCAL": "1", "FLAME_TRACE": "0", "FLAME_KEEP": "0"}
    proc = subprocess.Popen([sys.executable, "server.py", "--port", str(port)], cwd=ROOT, env=env)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)

    def go(path, **fields):
        r = httpx.post(f"http://127.0.0.1:{port}/{path}", json={"contract": "agent-search/1", **fields}, timeout=25)
        return r.json()
    yield go
    proc.terminate()
    proc.wait(10)
