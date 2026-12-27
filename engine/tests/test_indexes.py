"""Going by a publisher's own index: IANA's list of registries, and the contents of a maker's manual. All names but IANA's are made up."""
import asyncio
import json

from flame import contents, registries
from flame.fetch import Reply
from flame.find import _role
from flame.jobs import job
from flame.text import words

LIST = '''<tr class="dtable__group"><th>Duck Transport Protocol (DTP)</th></tr>
<td class="reg-title"><a href="/assignments/dtp-parameters/dtp-parameters.xhtml#dtp-parameters-1">DTP Options</a></td>
<td class="reg-title"><a href="/assignments/dtp-parameters/dtp-parameters.xhtml#dtp-parameters-2">DTP Alerts Registry</a></td>
<tr class="dtable__group"><th>Quack Transfer Protocol (QTP) Status Codes</th></tr>
<td class="reg-title"><a href="/assignments/qtp-status-codes/qtp-status-codes.xhtml">QTP Status Codes</a></td>
<tr class="dtable__group"><th>Flock System (FS) Numbers</th></tr>
<td class="reg-title"><a href="/assignments/fs-numbers/fs-numbers.xhtml">Flock System (FS) Numbers</a></td>
<tr class="dtable__group"><th>Pond Numbers</th></tr>
<td class="reg-title"><a href="/assignments/pond-numbers">Assigned Pond Numbers</a></td>'''


class Web:
    """A web of made-up pages that remembers what was asked for."""
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    async def get(self, url, session=None, timeout=None):
        self.asked.append(url)
        text = self.pages.get(url)
        return Reply(url, 200 if text else 404, {"content-type": "text/plain"}, (text or "").encode())


def _registry(query, monkeypatch):
    monkeypatch.setattr(registries, "index", [])
    web = Web({registries.INDEX: LIST})
    return [h.url for h in asyncio.run(registries.look_up(web, query))], web.asked


def test_the_registry_itself_is_found_by_its_name(monkeypatch):
    at = "https://www.iana.org/assignments/"
    for query, page in (("IANA QTP status code registry 299 Half-Baked", "qtp-status-codes/qtp-status-codes.xhtml"), ("IANA DTP alert registry unexpected_quack", "dtp-parameters/dtp-parameters.xhtml"),
                        ("IANA FS numbers registry 23456", "fs-numbers/fs-numbers.xhtml"), ("IANA pond numbers registry DTP QTP", "pond-numbers/pond-numbers.xhtml")):
        found, _ = _registry(query, monkeypatch)
        assert found and found[0] == at + page, query


def test_only_questions_about_iana_ask_its_list(monkeypatch):
    assert _registry("QTP status code 299 meaning", monkeypatch) == ([], [])


TOC = json.dumps({"contents": [{"title": "What is Nest?", "href": "welcome.html"}, {"title": "Quotas", "href": "nest-quotas.html"},
                               {"title": "Security", "href": "security.html", "contents": [{"title": "Encryption at rest", "href": "encryption-at-rest.html"}, {"title": "Best practices", "href": "security-best-practices.html"}]},
                               {"title": "Code samples", "contents": [{"title": "List nests", "href": "sample-list.html"}, {"title": "Delete a nest", "href": "sample-delete.html"}]}]})


def test_a_manuals_own_contents_lead_to_the_page_a_job_needs():
    base = "https://docs.aws.amazon.com/nest/latest/guide/"
    folder, pages = asyncio.run(contents.pages_of(Web({base + "toc-contents.json": TOC}), base + "sample-list.html"))
    assert folder == base and len(pages) == 7

    def best(role):
        role_words, hint = _role(role)
        return contents.for_job(pages, job(role_words), set(words(role)), set(words(hint)), [])
    limits, safe = best("engineering"), best("security")
    assert limits[0][0] == base + "nest-quotas.html"
    assert {u.rsplit("/", 1)[1] for u, *_ in safe[:3]} & {"security.html", "encryption-at-rest.html"}


def test_an_index_for_agents_is_read_in_the_nearest_folder():
    lines = "# Pond\n" + "\n".join(f"- [{t}](https://docs.pond.example/store/{p}/index.md): {m}" for t, p, m in (("Pricing", "pricing", "What it costs"), ("Limits", "limits", "Sizes and rates"), ("Get started", "start", ""), ("Buckets", "buckets", ""), ("Data security", "security", "Encryption")))
    web = Web({"https://docs.pond.example/store/llms.txt": lines, "https://docs.pond.example/llms.txt": "\n".join(f"- [Other {n}](https://docs.pond.example/other{n}/)" for n in range(9))})
    folder, pages = asyncio.run(contents.pages_of(web, "https://docs.pond.example/store/api/tokens/"))
    assert folder == "https://docs.pond.example/store/"
    assert ("https://docs.pond.example/store/pricing/", "Pricing", "What it costs") in pages


def test_a_translated_or_trial_copy_leads_to_the_original():
    for copy, original in (("https://learn.microsoft.com/uk-ua/azure/nest/quotas", "https://learn.microsoft.com/en-us/azure/nest/quotas"),
                           ("https://learn.microsoft.com/en-us/azure/nest/quotas", "https://learn.microsoft.com/en-us/azure/nest/quotas"),
                           ("https://docs.aws.amazon.com/fr_fr/nest/latest/guide/quotas.html", "https://docs.aws.amazon.com/nest/latest/guide/quotas.html"),
                           ("https://aws.amazon.com/it/nest/pricing/", "https://aws.amazon.com/nest/pricing/"), ("https://aws.amazon.com/s3/pricing/", "https://aws.amazon.com/s3/pricing/"),
                           ("https://1a2b3c.preview.developers.pond.com/store/", "https://developers.pond.com/store/"),
                           ("https://docs.cloud.google.com/nest/quotas?hl=ja", "https://docs.cloud.google.com/nest/quotas"), ("https://fr.wikipedia.org/wiki/Canard", "https://fr.wikipedia.org/wiki/Canard")):
        assert contents.in_english(copy, "Nest quotas") == original
    assert contents.in_english("https://learn.microsoft.com/uk-ua/azure/nest/quotas", "квоти Nest").count("uk-ua") == 1, "asked in that language"


def test_the_makers_page_is_no_copy_of_a_forum_that_quotes_it():
    from flame.find import _copies
    text = " ".join(f"tier {n} costs {n * 3} coins for each nest and month" for n in range(60))
    cards = [{"hit": registries.Hit(u, "", "", d, 1), "title": t, "body": text, "date": d} for u, t, d in (("https://forum.example/t/1", "Nest prices?", "2024-01-01"), ("https://pond.example/nest/pricing", "Nest Pricing", "2026-02-02"))]
    assert list(_copies(cards)) == [1] and list(_copies(cards, None, {1})) == [0]


def _record(version, day, kind="Q2804309", link=""):
    row = {"item": "Q1", "v": version, "day": f"{day}T00:00:00Z", "kind": f"http://www.wikidata.org/entity/{kind}", "link": link}
    return {k: {"value": v} for k, v in row.items() if v}


def test_software_that_the_index_leaves_out_is_found_in_the_records():
    from flame.page import Page, Slice
    from flame.releases import Releases, called
    for query, name in (("newest DuckScript 5.x release announcement as of June 1 2025 official blog", "DuckScript"), ("latest stable quack release as of June 30 2025", "quack"),
                        ("What is the newest release of Pond Studio as of January 2025?", "Pond Studio"), ("when was the release", "")):
        assert called(query) == name
    rows = [_record("5.6.2", "2024-09-09"), _record("5.7.0", "2024-11-08", kind="Q3295609"), _record("5.7.2", "2024-11-22", link="https://code.example/duckscript/tag/v5.7.2"), _record("5.7.3", "2025-01-08"), _record("5.8.2", "2025-07-28")]

    class Index:
        async def get(self, url, session=None, timeout=None):
            reply = {"result": []} if "endoflife" in url else {"results": {"bindings": rows}}
            return Reply(url, 200, {"content-type": "application/json"}, json.dumps(reply).encode())

    async def load(url):
        if "blog" in url:
            return Page(url, title="Announcing DuckScript 5.7", slices=[Slice("s1", "section", "Announcing DuckScript 5.7", "Announcing DuckScript 5.7\nNovember 22nd, 2024. Today we announce DuckScript 5.7!")])
        page = Page(url, title="Release DuckScript 5.7", slices=[Slice("s1", "section", "Release DuckScript 5.7", "Release DuckScript 5.7\nv5.7.2 was released on 22 Nov 2024. See the announcement.")])
        page.links = [("https://blog.example/duckscript/announcing-duckscript-5-7/", "release announcement"), ("https://blog.example/duckscript/announcing-duckscript-5-6/", "the one before")]
        return page
    hits = asyncio.run(Releases(Index(), load).look_up("newest DuckScript 5.x release announcement as of December 1 2024 official blog"))
    assert [h.url for h in hits[:2]] == ["https://blog.example/duckscript/announcing-duckscript-5-7/", "https://code.example/duckscript/tag/v5.7.2"]
    assert all(h.date == "2024-11-22" and h.sure for h in hits[:2]), "a trial version is not the release, and a later one is too new"
    assert hits[2].then == "DuckScript 5.6 release announcement"


def test_a_month_without_a_day_is_looked_back_from_its_end():
    from flame.releases import Releases
    line = [{"name": n, "releaseDate": d} for n, d in (("1.1", "2025-03-05"), ("1.2", "2025-04-28"), ("1.3", "2025-08-29"))]
    assert [r["name"] for r in Releases(None, None).choose("newest Duck release as of April 2025", line)] == ["1.2", "1.1"]


def test_the_publisher_of_a_rule_owns_questions_about_it():
    from flame.find import _owns
    from flame.publishers import kept_by
    for query, site in (("WCAG 2.2 target size minimum", "w3.org"), ("GDPR Article 83 fines", "europa.eu"), ("text of the Twenty-second Amendment", "constitution.congress.gov"), ("the amendment to the zoning plan", ""), ("domestic ducks", "")):
        assert (kept_by(query) or [""])[0] == site, query
    assert _owns("www.w3.org", "WCAG 2.2 target size minimum") and not _owns("wcag-help.example.com", "WCAG 2.2 target size minimum")
