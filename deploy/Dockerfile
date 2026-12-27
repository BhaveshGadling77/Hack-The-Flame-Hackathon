# The engine with its demo page, and the Chrome it reads some pages with. Build from the top folder:
#   docker build -f deploy/Dockerfile -t horsepower .
FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates fonts-liberation \
 && curl -fsSLo /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb \
 && apt-get install -y --no-install-recommends /tmp/chrome.deb \
 && rm -rf /tmp/chrome.deb /var/lib/apt/lists/*
# Playwright's own helper needs this one
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home engine
WORKDIR /app
COPY engine/pyproject.toml engine/uv.lock engine/.python-version ./
RUN uv sync --frozen --no-dev --no-cache
COPY engine/ ./
RUN mkdir logs && chown engine logs
USER engine
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 FLAME_TRACE=0
# Without Chrome the engine still answers, only worse. So the build stops here if Chrome doesn't start.
RUN python -c "from playwright.sync_api import sync_playwright as p; b = p().start().chromium.launch(channel='chrome'); g = b.new_page(); g.set_content('<b>ok</b>'); assert g.inner_text('b') == 'ok'; b.close()"
EXPOSE 8080
CMD ["python", "gui.py", "--host", "0.0.0.0", "--port", "8080"]
