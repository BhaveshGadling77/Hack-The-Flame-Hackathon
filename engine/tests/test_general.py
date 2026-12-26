"""Rules that hold for any page, product or person. Every name and number here is made up."""
from flame import jobs, laureates, versions
from flame.find import Finder, Hit, _manuals, _names, _role
from flame.text import words
from flame.page import FITS, Page, Slice, _memo, _signpost, answering_table, as_tables, best_passages, get_slice


def test_rows_go_out_as_a_table_with_a_header_rule():
    out = as_tables("Sizes\nType | Bytes | Digits\ntiny | 1 | 2\nbig | 8 | 18\nThat is all.").split("\n")
    assert out == ["Sizes", "| Type | Bytes | Digits |", "|---|---|---|", "| tiny | 1 | 2 |", "| big | 8 | 18 |", "That is all."]


def test_code_and_single_lines_are_left_alone():
    code = "```\ncat a | sort\nls | wc\n```"
    assert as_tables(code) == code
    assert as_tables("Use a | b to join.") == "Use a | b to join."
    assert as_tables("| a | b |\n|---|---|\n| 1 | 2 |") == "| a | b |\n|---|---|\n| 1 | 2 |"


def test_a_fact_box_gets_an_empty_header():
    assert as_tables("Born | 4 May 1901\nDied | 1980").startswith("|  |  |\n|---|---|\n| Born | 4 May 1901 |")
    wide = as_tables("Chip | Time | Trips\nOld kind\nfirst 6 | $2 | $20\nNew kind\nfirst 6 | $1 | $10\n[...]\nCrates\nSize | Price | Days\nbig | $3 | 4").split("\n")
    assert wide[:4] == ["| Chip | Time | Trips |", "|---|---|---|", "| Old kind |  |  |", "| first 6 | $2 | $20 |"] and wide[-4:-2] == ["Crates", "| Size | Price | Days |"], wide


PRINTED = """
Working Group                                                   A. Writer
Request for Comments: 99999                                      Foo Ltd.

                         The Paper Boat Protocol

3.  Launching

3.1.  When to Launch

   A boat MUST NOT be launched before the receiver has said that it is
   ready, because an early boat is lost and nobody will ever learn that




Writer                      Standards Track                    [Page 1]

RFC 99999                The Paper Boat Protocol              March 2020


   it was sent.

   The longest a boat may float is 45 minutes.

Writer                      Standards Track                    [Page 2]

RFC 99999                The Paper Boat Protocol              March 2020

3.2.  Codes

   7      Sunk.

Writer                      Standards Track                    [Page 3]
"""


def test_printed_pages_become_sections_and_whole_paragraphs():
    blocks = _memo(PRINTED)
    heads = [b.text for b in blocks if b.kind == "heading"]
    assert "3.1.  When to Launch" in heads and "3.2.  Codes" in heads
    text = "\n".join(b.text for b in blocks)
    assert "nobody will ever learn that it was sent." in text
    assert "[Page" not in text and "March 2020" not in text


def test_a_list_of_the_pages_own_headings_is_no_answer():
    headings = {"abstract", "rationale", "how to fold", "rejected ideas"}
    assert _signpost("Contents\n- Abstract\n- Rationale\n- How to fold\n- Rejected ideas", headings)
    assert _signpost("Boats\n- Harbour »\n- Boats »\n- Paper boats", headings)
    assert not _signpost("- Fold the sheet in half.\n- Turn it round.\n- Pull the corners apart.", headings)


def test_the_version_named_decides_which_manual_is_opened():
    assert versions.asked("Quackbase 18 numeric types table") == "18"
    assert versions.asked("RFC 7000 section 4") == "" and versions.asked("Group 7 results") == "" and versions.asked("Treaty of 1898") == ""
    assert versions.same_page_for("https://www.quackbase.org/docs/8.1/types.html", "18") == "https://www.quackbase.org/docs/18/types.html"
    assert versions.same_page_for("https://www.quackbase.org/docs/current/types.html", "17.2") == "https://www.quackbase.org/docs/17.2/types.html"
    assert versions.same_page_for("https://www.quackbase.org/about/", "18") == ""
    assert versions.of_another("Quackbase 18 numeric types", "https://www.quackbase.org/docs/8.1/types.html", "Types") == "8.1"
    assert versions.of_another("Quackbase 18 numeric types", "https://www.quackbase.org/docs/18/types.html", "Types") == ""
    assert versions.of_another("Quackbase 3.12 types", "https://www.quackbase.org/types.html", "Quackbase 3.9 documentation: version 3.9") == "3.9"


def test_the_makers_page_on_the_job_beats_pages_that_mention_it():
    names, need = ["quack", "cloud"], jobs.job(_role("security")[0])
    own = jobs.its_page(need, "https://docs.quack.com/cloud/securing", "Security design overview | Quack Cloud", names)
    blueprint = jobs.its_page(need, "https://docs.quack.com/blueprints/secured", "Deploy a secured serverless architecture using Quack Cloud", names)
    assert own > blueprint > 0
    assert jobs.its_page(need, "https://quack.com/blog/security-of-quack-cloud", "Security of Quack Cloud", names) == 0
    assert jobs.its_page(jobs.job(_role("finance")[0]), "https://quack.com/cloud/pricing", "Quack Cloud pricing", names) == 1


def test_a_job_gets_one_statement_of_each_kind_it_needs():
    filler = " ".join(["Quack Cloud runs your boats without you having to think about water."] * 25)
    texts = [("What it is", filler), ("Free tier", "The first 3 million launches are free each month."), ("Rates", "After that you pay $0.20 per million launches."),
             ("Regions", filler), ("Rounding", "Time is rounded up to the nearest second."), ("Support", filler), ("Stories", filler)]
    page = Page("https://quack.com/cloud/pricing", title="Quack Cloud pricing", slices=[Slice(f"s{i}", "section", t, f"{t}\n{x}") for i, (t, x) in enumerate(texts, 1)])
    best = best_passages(page, "Quack Cloud launch review", _role("finance")[0])
    for fact in ("3 million launches are free", "$0.20 per million", "rounded up"):
        assert fact in best.content
    assert get_slice(page, best.id).content == best.content


def _person(first, last, city, land, year, reason, field="peace", gender="male"):
    return {"id": last, "firstname": first, "surname": last, "bornCity": city, "bornCountry": land, "gender": gender, "prizes": [{"year": year, "category": field, "motivation": reason}]}


EVERYONE = [
    _person("Ada", "Drake", "Duckburg", "Norway", "1931", "for the discovery of the floating of paper", "physics", "female"),
    _person("Bo", "Swan", "Lakeville", "Norway", "1931", "for the discovery of the floating of paper", "physics"),
    _person("Cy", "Heron", "Pondton", "France", "1905", "for bringing peace to the harbour"),
    _person("Harbour Society", "", "", "", "1920", "for bringing peace to the harbour and its founder", gender="org"),
]


def test_a_described_laureate_is_told_apart_by_birthplace_and_gender():
    who = lambda q: [x["firstname"] for x, _ in laureates.named(q, EVERYONE)]
    assert who("Nobel physics floating paper woman laureate") == ["Ada"]
    assert who("Nobel physics floating paper Lakeville born laureate birth year") == ["Bo"]
    assert who("Nobel Peace Prize harbour society founder born Pondton birth year") == ["Cy"]  # a society is not born


def test_a_question_for_a_version_gets_the_version_number():
    filler = "The change was discussed at length by many people on the list and in person. "
    texts = [("Abstract", f"This adds paper boats to the language. {filler}"), ("Motivation", filler * 25), ("Rollout", "Paper boats need Quack 3.9 or later."), ("Discussion", filler * 25), ("Rejected ideas", filler * 25)]
    page = Page("https://quack.org/paper-boats", title="Paper boats", slices=[Slice(f"s{i}", "section", t, f"{t}\n{x}") for i, (t, x) in enumerate(texts, 1)])
    best = best_passages(page, "paper boats language proposal version required")
    assert "Quack 3.9" in best.content


def test_only_the_page_of_that_year_settles_a_question_about_a_year(monkeypatch):
    from flame import find
    monkeypatch.setattr(find, "answering_table", lambda page, query: (9.0, "t1.rows.1"))
    settles = lambda title: find.Finder._settles(None, "https://en.wikipedia.org/wiki/X", Page("https://en.wikipedia.org/wiki/X", title=title), "2014 Paper Boat World Cup final standings")
    assert settles("2014 Paper Boat World Cup - Wikipedia")
    assert not settles("Paper Boat World Cup - Wikipedia")


def test_a_page_with_more_of_the_facts_a_job_needs_counts_for_more():
    need = jobs.job(_role("engineering")[0])
    instance = "Memory can be set up to 32 GiB. That needs 8 vCPU. A request may run for up to 60 minutes; the maximum time is 60 minutes."
    project = "You can create 1,000 services per region, with 30 requests per second to the admin API."
    assert jobs.has_facts(need, instance) > jobs.has_facts(need, project) > 0
    assert jobs.has_facts(None, instance) == 0


EMPTY = b"""<html><head><title>Boat limits - Quack Cloud</title><link rel="alternate" type="text/markdown" href="/docs/limits.md"><script src="app.js"></script></head><body><div id="root"></div></body></html>"""
COPY = """# Boat limits

**Topics**
+ [Size](#size)

## Size
<a name="size"></a>

A boat can use up to **10 GB** of [paper](paper.md). See `max_paper`.

| Resource | Limit |
| --- | --- |
| Crew | 12 |
| Paper<br />per boat | 10 GB |

```
cat a | sort  # **stays**
```
"""


def test_an_empty_page_is_read_from_the_plain_copy_it_announces(monkeypatch):
    import asyncio
    from flame.engine import Engine
    from flame.fetch import Reply
    pages = {"https://docs.quack.com/docs/limits": Reply("https://docs.quack.com/docs/limits", 200, {"content-type": "text/html"}, EMPTY),
             "https://docs.quack.com/docs/limits.md": Reply("https://docs.quack.com/docs/limits.md", 200, {"content-type": "text/markdown"}, COPY.encode() + b"\nMore about boats and how they are folded. " * 12)}

    async def read():
        engine = Engine()

        async def get(url, session=None):
            return pages[url]
        engine._get = get
        try:
            return await engine.load("https://docs.quack.com/docs/limits", render=False)
        finally:
            await engine.close()
    page = asyncio.run(read())
    assert page.url == "https://docs.quack.com/docs/limits" and page.title == "Boat limits - Quack Cloud"
    assert "up to 10 GB of paper. See max_paper." in page.text
    assert "Paper; per boat | 10 GB" in page.text
    assert "cat a | sort  # **stays**" in page.text
    assert "Topics\n- Size" not in page.text and "](" not in page.text
    assert any(s.kind == "table" for s in page.slices) and not page.needs_js


def test_a_copy_on_another_site_is_not_taken_for_the_page():
    from flame.fetch import Reply
    from flame.page import parse_html
    page = parse_html(Reply("https://docs.quack.com/docs/limits", 200, {"content-type": "text/html"}, EMPTY.replace(b'href="/docs/limits.md"', b'href="https://elsewhere.com/limits.md"')))
    assert page.plain == ""


def test_why_someone_looks_is_not_what_it_is_about():
    officer = _role("security")[0]
    for asked in ("Quack Boats launch review", "Quack Boats production readiness assessment", "Quack Boats vendor due diligence checklist", "Quack Boats pre-launch check"):
        assert jobs.subject(asked, officer) == "Quack Boats"
    for asked in ("production readiness software", "vendor assessment template", "Quack Boats launch pads", "Quack Boats code review", "Quack Boats"):
        assert jobs.subject(asked, officer) == asked
    assert jobs.subject("Quack Boats launch review", []) == "Quack Boats launch review"  # without a job it may be the very thing asked about


def _sea(url, title, *parts):
    slices = [Slice(id=f"s{i}", kind="section", title=title, content=c) for i, c in enumerate(parts, 1)]
    return Page(url=url, status=200, title=title, slices=slices)


def test_a_page_on_one_kind_of_a_product_does_not_win_by_repeating_the_occasion():
    general = _sea("https://docs.quack.com/boats/latest/security-encryption-at-rest.html", "Data encryption at rest for Quack Boats - Quack Boats",
                   "Quack Boats always encrypts data at rest. You can optionally use a customer managed key.", "Keys are kept in the harbour. " * 20)
    kind = _sea("https://docs.quack.com/boats/latest/ferry-boats-encryption.html", "Encryption at rest for Ferry Boats - Quack Boats",
                "Quack Boats encrypts Ferry Boats at rest. You can use a customer managed key.", "The key policy is read when a boat launches. A launch without a key fails, and every launch is encrypted. " * 30)
    pages = {p.url: p for p in (kind, general)}
    hits = [Hit(p.url, title=p.title, snippet=p.slices[0].content, rank=n) for n, p in enumerate(pages.values())]
    officer = _role("security")[0]
    finder = Finder.__new__(Finder)
    finder.shut = set()
    asked = jobs.subject("Quack Boats launch review", officer)
    assert [r["url"] for r in finder._rank(hits, pages, asked, "security", officer, None, 5)][0] == general.url


def _first(asked, role, *pages):
    role_words = _role(role)[0]
    finder = Finder.__new__(Finder)
    finder.shut = set()
    hits = [Hit(p.url, title=p.title, snippet=p.slices[0].content, rank=n) for n, p in enumerate(pages)]
    return [r["url"] for r in finder._rank(hits, {p.url: p for p in pages}, asked, role, role_words, None, 5)]


def test_a_name_at_the_start_is_a_name():
    assert _names("QuackCloud pricing") == ["QuackCloud"]
    assert _names("Quackle") == ["Quackle"]
    assert _names("Pricing of boats") == []


def test_the_page_on_what_a_job_asks_first_comes_first_whatever_the_search_listed_first():
    engineer, officer = jobs.job(_role("engineering")[0]), jobs.job(_role("security")[0])
    assert jobs.later_need(engineer, "Configure memory limits for boats | Quack Boats") == 0
    assert jobs.later_need(engineer, "Quack Boats Quotas and Limits") == 0  # all of it at once
    assert 0 < jobs.later_need(engineer, "Configure timeout limits | Quack Boats") < jobs.later_need(engineer, "Configure CPU limits | Quack Boats")
    assert jobs.later_need(officer, "Data encryption at rest - Quack Boats") == jobs.later_need(officer, "Security design overview | Quack Boats") == 0
    assert jobs.later_need(officer, "Access control with IAM | Quack Boats") > 0
    assert jobs.later_need(None, "Configure CPU limits") == 0
    sizes = "CPUs | Memory required\n1 vCPU | Up to 4 GiB\n2 vCPU | Up to 8 GiB\n4 vCPU | Up to 16 GiB\n8 vCPU | Up to 32 GiB"
    said = "Each boat is limited to 1 vCPU and 512 MiB of memory. You can change this limit."
    cpu = _sea("https://docs.quack.com/boats/configuring/cpu-limits", "Configure CPU limits for boats | Quack Boats", said, sizes)
    memory = _sea("https://docs.quack.com/boats/configuring/memory-limits", "Configure memory limits for boats | Quack Boats", said, sizes)
    assert _first("Quack Boats", "engineering", cpu, memory)[0] == _first("Quack Boats", "engineering", memory, cpu)[0] == memory.url


def test_the_main_site_comes_before_its_regional_twin():
    prices = "Quack Boats has 1 million free trips a month. After that a trip costs $0.20 per million. You pay only for what you use. " * 3
    twin = _sea("https://www.quack.eu/boats/pricing/", "Quack Boats Pricing", prices.replace("$", "€"))
    twin.date = "2024-01-01"
    main = _sea("https://quack.com/boats/pricing", "Quack Boats Pricing", prices)
    more = _sea("https://docs.quack.com/boats/start", "Start with Quack Boats", "Quack Boats float. " * 30)
    assert _first("Quack Boats", "finance", twin, main, more)[0] == main.url


def test_a_page_on_the_parent_product_is_not_the_page_on_the_product_named():
    need, names = jobs.job(_role("engineering")[0]), words("Quack Boats Locker")
    own = jobs.its_page(need, "https://docs.quack.com/locker/limits", "Limits - Quack Boats Locker", names)
    parent = jobs.its_page(need, "https://docs.quack.com/boats/limits", "Limits - Quack Boats", names)
    assert own == 1 and parent < 0.5


def test_what_a_store_or_a_task_is_limited_to_are_facts_too():
    store = jobs.has_facts(jobs.job(_role("engineering")[0]), "Key size | 512 bytes\nValue size | 25 MiB")
    task = jobs.has_facts(jobs.job(_role("security")[0]), "Each workload runs on an isolated environment.")
    assert store > 0 and task > 0


def test_the_manual_of_the_product_named_is_opened_first():
    ferry, boats = "https://docs.quack.com/ferry/guide/", "https://docs.quack.com/boats/guide/"
    hits = [Hit(boats + "limits.html", title="Limits - Quack Boats", rank=0), Hit(ferry + "limits.html", title="Limits - Quack Ferry", rank=1),
            Hit(boats + "old.html", title="Old - Quack Boats", rank=9)]
    assert _manuals(hits, words("Quack Boats")) == [boats + "limits.html"]
    assert _manuals(hits, []) == [boats + "limits.html", ferry + "limits.html"]  # found again further down, but still the first
    assert _manuals([], ["quack"]) == []


def test_the_manual_in_the_products_own_folder_comes_first():
    """The search can put a page on Quack Nets first, whose text names Quack Boats as well."""
    site = "https://docs.quack.example/"
    hits = [Hit(site + "nets/reference/data-security.html", "Data security · Quack Boats Nets", "", None, 0), Hit(site + "boats/platform/pricing.html", "Pricing · Quack Boats", "", None, 1)]
    assert _manuals(hits, words("Quack Boats"))[0] == site + "boats/platform/pricing.html"


def test_the_part_of_a_title_that_names_the_product_says_which_product():
    need, names = jobs.job(_role("engineering")[0]), words("Quack Boats")
    page = lambda title: jobs.its_page(need, "https://docs.quack.com/a/quotas", title, names)
    assert page("Quotas | Quack Boats | Quack Docs") == page("Quack Boats Quotas") == page("Quotas - Quack Boats Developer Guide") == 1
    assert page("Quotas | Quack Boats Ferry | Quack Docs") == 0.5
    assert page("Quotas · Quack Boats Locker docs") < 0.5


def test_on_a_products_own_page_its_name_tells_no_passage_apart():
    name = "Quack Cloud runs Quack Cloud on the Quack Cloud harbour, and Quack Cloud offers Quack Cloud in two kinds. "
    wall = "Each customer is sandboxed from every other by a boundary enforced by a hypervisor."
    page = _sea("https://docs.quack.com/cloud/security", "Security | Quack Cloud", "Quack Cloud security. " + name, "Kinds. " + name * 3, wall, "Harbour. " + name * 4, "Boats. " + name * 4)
    page.slices = [Slice(id=f"s{i}", kind="section", title=t, content=s.content + (" The keeper sweeps the pier in the evening." * 12)) for i, (t, s) in enumerate(zip(("Security", "Kinds", "Walls", "Harbour", "Boats"), page.slices), 1)]
    assert "enforced by a hypervisor" in best_passages(page, "Quack Cloud", _role("security")[0]).content


def test_a_copy_of_the_page_with_the_row_is_no_reason_to_send_more():
    kinds = "Name | Storage Size | Description | Range\nsmallint | 2 bytes | small-range integer | -32768 to +32767\nnumeric | variable | exact | up to 131072 digits\nreal | 4 bytes | inexact | 6 decimal digits precision\ndouble precision | 8 bytes | inexact | 15 decimal digits precision"
    said = "Numeric types consist of two-, four- and eight-byte integers, four- and eight-byte floating-point numbers, and selectable-precision decimals. The table lists the available types and how much storage each of them needs. " * 3

    def page(url, title):
        return Page(url=url, status=200, title=title, slices=[Slice("s1", "section", "Numeric Types", said), Slice("t1-kinds", "table", "Numeric Types", kinds)])
    own = page("https://www.quackbase.org/docs/18/numeric.html", "Quackbase: Documentation: 18: 8.1. Numeric Types")
    copy = page("https://access.pondwater.com/quackbase18/numeric.html", "Quackbase 18")
    asked = "Quackbase 18 numeric types table storage size range real double precision"
    assert answering_table(copy, asked)[0] > answering_table(own, asked)[0] + 1.5 and answering_table(own, asked)[0] > FITS
    assert _first(asked, "", copy, own) == [own.url]
