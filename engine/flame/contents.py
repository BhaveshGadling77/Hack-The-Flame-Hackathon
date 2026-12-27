"""A maker's manual lists its own pages: in an index for agents (llms.txt), or in the table of contents beside every page.
The page that someone's job needs has its name there ("Quotas", "Encryption at rest"), also when no search returns it."""
import asyncio
import json
import re
from urllib.parse import urljoin, urlsplit

from .jobs import Job, its_page
from .text import bm25, coverage, words

TREES = {"docs.aws.amazon.com": "toc-contents.json", "learn.microsoft.com": "toc.json"}
LINE = re.compile(r"^\s*(?:[-*+]|#{1,4})\s+\[([^\]\n]+)\]\((https?://[^)\s]+)\)(?::[ \t]*(.*))?", re.M)


def folders(url: str) -> list[str]:
    """/a/b/page.html is in /a/b/, /a/ and /."""
    parts = urlsplit(url)
    path = parts.path.split("/")[1:-1]
    return [f"{parts.scheme}://{parts.netloc}/{'/'.join(path[:n])}{'/' if n else ''}" for n in range(len(path), -1, -1)]


def tree(text: str, folder: str) -> list[tuple[str, str, str]]:
    """The pages in a table of contents, each with the chapters it is under."""
    out = []

    def visit(nodes, above):
        for x in nodes if isinstance(nodes, list) else []:
            title = str(x.get("title") or x.get("toc_title") or "")
            if x.get("href"):
                out.append((urljoin(folder, x["href"]), title, " > ".join(above)))
            visit(x.get("contents") or x.get("children"), [*above, title])
    data = json.loads(text)
    visit(data.get("contents") or data.get("items"), [])
    return out


async def pages_of(fetcher, url: str) -> tuple[str, list[tuple[str, str, str]]]:
    """(the folder it is about, its pages as (address, title, more words)) for the manual that this page is part of."""
    async def read(address, folder):
        try:
            reply = await fetcher.get(address, timeout=3.5)
            if reply.status != 200:
                return []
            if address.endswith(".json"):
                return tree(reply.text(), folder)
            return [(re.sub(r"(?:index)?\.md$", "" if m[1].endswith("index.md") or urlsplit(m[1]).netloc not in TREES else ".html", m[1]), m[0], m[2] or "") for m in LINE.findall(reply.text()[:1_500_000]) if not m[1].endswith(".txt")]
        except Exception:
            return []
    asks = [(f"{f}llms.txt", f) for f in folders(url)[:5]]
    if name := TREES.get(urlsplit(url).netloc):
        asks[1:1] = [(f"{f}{name}", f) for f in folders(url)[:2]]
    found = await asyncio.gather(*(read(*a) for a in asks))
    return next(((f, pages) for (_, f), pages in zip(asks, found) if len(pages) > 4), ("", []))


def for_job(pages, need: Job | None, own: set[str], hint: set[str], names: list[str]) -> list[tuple[str, str, str]]:
    """The few pages that are just about what this job needs, best first."""
    fit = bm25([*own] * 3 + [*(own | hint)], [words(f"{t} {t} {t} {more}") for _, t, more in pages])
    top, scored = max(fit, default=0) or 1, []
    for (url, title, more), f in zip(pages, fit):
        about = its_page(need, url, title, names)
        chapters = more.count(" > ") + bool(more) if " > " in more or need and need.page.search(more) else 0
        score = (1.3 * about + f / top + 0.3 * bool(need and need.page.search(more.split(" > ")[0]))) / (1 + 0.08 * (chapters + urlsplit(url).path.count("/")))
        if f > 0 or about > 0.5:
            scored.append((score, url, title, more))
    return [x[1:] for x in sorted(scored, key=lambda x: -x[0])[:4]]


ENGLISH = (
    (re.compile(r"^(https?://)[\w-]+\.preview\.(?=(?:[\w-]+\.){2,}[a-z]+/)", re.I), r"\1"),  # a trial copy of the site, gone within days
    (re.compile(r"^(https?://learn\.microsoft\.com/)(?!en-us/)[a-z]{2,3}-[a-z]{2,4}(?:-[a-z]{2})?(?=/)", re.I), r"\1en-us"),
    (re.compile(r"^(https?://docs\.aws\.amazon\.com/)[a-z]{2}_[a-z]{2}/", re.I), r"\1"),
    (re.compile(r"^(https?://aws\.amazon\.com/)(?:ar|cn|de|es|fr|id|it|jp|ko|pt|ru|th|tr|tw|vi)/", re.I), r"\1"),
    (re.compile(r"^(https?://developer\.mozilla\.org/)(?!en-US/)[a-z]{2}(?:-[a-z]{2})?(?=/docs/)", re.I), r"\1en-US"),
    (re.compile(r"([?&])hl=(?!en)[\w-]+(?:&|(?=#|$))", re.I), r"\1"),
    (re.compile(r"^(https?://[^/]+/)(?:ar|cs|de|es|fa|fr|id|it|ja|ko|nl|pl|pt|pt-br|ru|tr|uk|vi|zh|zh-cn|zh-tw)(?=/(?:stable|latest|dev|main|v?\d+(?:\.(?:\d+|x))*)/)", re.I), r"\1en"),  # as Read the Docs has it: language, version, page
    (re.compile(r"^(https?://www\.apple\.com)/[a-z]{2}(?:-[a-z]{2})?(?=/newsroom/)", re.I), r"\1"),
    (re.compile(r"^(https?://support\.apple\.com/|https?://(?:www|azure|support)\.microsoft\.com/)(?!en-us/)[a-z]{2}-[a-z]{2}(?=/)", re.I), r"\1en-us"),
    (re.compile(r"^(https?://(?:[\w-]+\.)*(?:postgresql|python|djangoproject|php|kubernetes|cloudflare|stripe|github|mongodb|redis|docker)\.(?:org|com|net|io)/)(?:de|es|fr|it|ja|ko|pl|pt|pt-br|ru|tr|uk|zh|zh-cn|zh-tw|zh-hans|id)(?=/)", re.I), r"\1"),
)


def in_english(url: str, query: str) -> str:
    """The original of a translated or trial copy of a manual's page, for a question in English."""
    if not query.isascii():
        return url
    for copy, original in ENGLISH:
        if copy.search(url):
            url = re.sub(r"(?<=[^:/])//", "/", copy.sub(original, url)).rstrip("?&")
    return url
