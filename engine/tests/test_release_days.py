"""The day a release came out: whose word counts, and which address is given for it."""
import asyncio

import pytest

from flame.contents import in_english
from flame.page import Page, Slice, _signpost, best_passages
from flame.releases import NOTES, Releases, addresses, series_in
from flame.web import Hit, plain


@pytest.mark.parametrize("given, short", [
    ("https://duck.dev/blog/duck%2D19", "https://duck.dev/blog/duck-19"),
    ("https://www.duck.org//77.html", "https://www.duck.org/77.html"),
    ("https://duck.dev/blog/duck-4?ref=www.news.site", "https://duck.dev/blog/duck-4"),
    ("https://duck.dev/list?id=3&utm_source=x&page=2", "https://duck.dev/list?id=3&page=2"),
    ("https://duck.wiki/Duck_6?action=edit", "https://duck.wiki/Duck_6"),
    ("https://developer.duck.com/notes/137?hl=zh-tw", "https://developer.duck.com/notes/137?hl=zh-tw"),  # that depends on who asks
    ("https://api.duck.com/x?ref=main", "https://api.duck.com/x?ref=main"),  # a branch, not a visitor
    ("https://duck.org/list?pg=2", "https://duck.org/list?pg=2"),
    ("https://web.archive.org/web/2020/https://duck.org/a", "https://web.archive.org/web/2020/https://duck.org/a"),
    ("https://duck.org/caf%C3%A9%20a", "https://duck.org/caf%C3%A9%20a"),
])
def test_one_address_for_the_same_page(given, short):
    assert plain(given) == short


def test_the_english_page_of_a_manual_or_a_newsroom():
    assert in_english("https://duck.palletsprojects.com/zh-cn/stable/changes/", "") == "https://duck.palletsprojects.com/en/stable/changes/"
    assert in_english("https://www.apple.com/jo/newsroom/2023/09/duck/", "") == "https://www.apple.com/newsroom/2023/09/duck/"
    assert in_english("https://example.org/de/news/", "") == "https://example.org/de/news/"
    assert in_english("https://developer.duck.com/notes/137?hl=zh-tw", "Duck 137") == "https://developer.duck.com/notes/137"
    assert in_english("https://developer.duck.com/notes/137?hl=ja", "ダックの新機能").endswith("?hl=ja")


def _page(url, title, text, day=None):
    return Page(url, title=title, date=day, slices=[Slice("s1", "section", title, f"{title}\n{text}")])


def _announced(pages, release):
    async def load(url):
        return next((p for p in pages if p.url == url), Page(url, status=404))

    async def search(q):
        return [Hit(p.url, p.title) for p in pages]
    return asyncio.run(Releases(None, load, search)._announced("Duck", release, {"duck.org"}))


DUCK = {"name": "5.0", "releaseDate": "2024-09-05"}
POST = _page("https://duck.org/blog/duck-5.0", "Duck 5.0 announcement", "September 5, 2024. The project is happy to say that 5.0 is available.")


def test_a_press_release_weeks_later_does_not_move_the_day():
    press = _page("https://press.duck.org/duck-5-0-the-most-advanced-duck-yet", "The Duck Foundation announces Duck 5.0", "The foundation announced Duck 5.0, now available.", "2024-10-07")
    assert (found := _announced([press, POST], DUCK)).url == POST.url and found.date == "2024-09-05"


def test_a_plan_a_delay_and_somebodys_question_are_no_announcement():
    plan = _page("https://wiki.duck.org/5.0-release", "5.0 release", "Duck 5.0 will be released soon.", "2024-07-20")
    late = _page("https://duck.org/news/5.0-delayed", "Duck 5.0 delayed", "Duck 5.0 is released later than we hoped.", "2024-08-28")
    asks = _page("https://help.duck.org/t/upgrade-to-duck-5-0-search-not-working/218379", "Upgrade to Duck 5.0, search not working", "Since September 5, 2024 my search fails.")
    assert _announced([plan], DUCK) is None
    assert _announced([late, asks, plan, POST], DUCK).url == POST.url


NG = [{"name": n, "releaseDate": d} for n, d in (("1.28", "2025-04-23"), ("1.27", "2024-05-28"), ("1.26", "2024-04-23"), ("1.25", "2023-05-23"))]


@pytest.mark.parametrize("query, names", [
    ("newest nginx stable branch as of June 1 2025", ["1.28", "1.26"]),
    ("previous to newest nginx stable branch as of June 1 2025", ["1.26", "1.28"]),
    ("newest nginx mainline branch as of June 1 2025", ["1.27", "1.25"]),
    ("newest nginx release as of June 1 2025", ["1.28", "1.27"]),
])
def test_even_numbers_are_the_stable_branches_of_nginx(query, names):
    assert [r["name"] for r in Releases(None, None).choose(query, NG)] == names


def test_a_long_term_release_with_a_number_and_a_day_of_its_own():
    weekly = [{"name": "2.504", "releaseDate": "2025-04-01", "isLts": True, "ltsFrom": "2025-04-30"}, {"name": "2.492", "releaseDate": "2025-01-07", "isLts": True, "ltsFrom": "2025-02-05"}]
    found = Releases(None, None).choose("newest Jenkins LTS release as of June 1 2025", weekly)
    assert [(r["name"], r["releaseDate"]) for r in found] == [("2.504.1", "2025-04-30"), ("2.492.1", "2025-02-05")]
    assert addresses("jenkins", found[0])[0] == "https://www.jenkins.io/changelog/2.504.1/"


def test_a_release_known_by_its_name():
    assert addresses("debian", {"name": "12", "codename": "Bookworm", "releaseDate": "2023-06-10"})[0] == "https://www.debian.org/releases/bookworm/"
    assert all("{" not in u and "//" not in u[8:] for u in addresses("debian", {"name": "12", "releaseDate": "2023-06-10"})) and len(NOTES["debian"]) == 2


def test_days_in_a_list_of_news():
    text = "Duck 4.0.1 released\n   June 20, 2025\nWe are happy\nDuck 4.0.0 released\n   May 23, 2025\nWe are happy\n"
    assert series_in(text) == [{"name": "4.0", "releaseDate": "2025-05-23", "latest": {}}]
    assert series_in("2025-05-29 3.50.0\n2025-01-14 (3.48.0)")[0]["name"] == "3.50"


def test_a_sentence_that_ends_in_a_list_of_links_still_counts():
    said = "Release Date: November 3, 2025 With the release of Duck v25.4 we have added much, in these areas:\n- Water\n- Bread\n- Feathers\n- Ponds"
    assert not _signpost(said, {"water", "bread", "feathers", "ponds"}) and _signpost("- Water\n- Bread\n- Feathers\n- Ponds", {"water", "bread", "feathers", "ponds"})
    page = Page("https://duck.org/v25.4", title="What's new in v25.4", slices=[
        *(Slice(f"s{n}", "section", f"v25.4.{9 - n}", f"v25.4.{9 - n}\nRelease Date: December {30 - n}, 2025. This version fixes the pond and the bread of the version before it.") for n in range(1, 9)),
        Slice("s9", "section", "v25.4.0", f"v25.4.0\n{said}"), *(Slice(f"a{n}", "section", t, f"{t}\nMore on {t} for ducks of every kind, big and small.") for n, t in enumerate(("Water", "Bread", "Feathers", "Ponds")))])
    assert "November 3, 2025" in best_passages(page, "newest Duck major release official release date", dated=(("25.4", "2025-11-03"),)).content


def test_the_index_can_have_the_day_of_the_first_candidate():
    candidate = _page("https://qa.duck.org/2024/09/05/duck-5-0-rc1-is-available-for-testing", "Duck 5.0 RC1 is available for testing", "Duck 5.0 RC1 is available.", "2024-09-05")
    itself = _page("https://duck.org/blog/2024/10/16/duck-5-0", "Duck 5.0: calmer, warmer and rounder", "Berlin, 16 October 2024. The project announces the release of Duck 5.0, a major version.", "2024-10-16")
    assert (found := _announced([candidate, itself], DUCK)).url == itself.url and found.date == "2024-10-16"


def test_what_is_told_in_a_forum():
    from flame.releases import TALK, TOLD_THERE
    for title in ("Duck 19.1.0 Released!", "Release announcement: Duck community package 11.0.0", "Final release of Duck Hub 25 Autumn (v32)", "Duck v1.11.0 has been released (and v1.10 is now LTS)"):
        assert TOLD_THERE.search(title), title
    for title in ("Expected Duck 8 GA date", "Update Duck to 31.0.0, now search not working", "When will Duck 8 be released?", "Duck 8 is available but shows an error"):
        assert not TOLD_THERE.search(title), title
    assert TALK.search("https://discuss.duck.org/t/8/1") and TALK.search("https://github.com/duck/duck/discussions/3") and not TALK.search("https://github.com/duck/duck/releases/tag/v3")


def test_the_last_day_of_a_month_only_means_that_month():
    press = _page("https://www.duck.org/press/duck-announces-general-availability-of-duck-8-0", "Duck Announces General Availability of Duck 8.0", "New York, October 2, 2024. The fastest Duck yet. The company announced the general availability of Duck 8.0.")
    table = _page("https://www.duck.org/lifecycles", "Duck lifecycles", "Duck 8.0 | October 2024 | October 31, 2029\nDuck 5.0 | July 2021 | October 31, 2024")
    assert (found := _announced([table, press], {"name": "8.0", "releaseDate": "2024-10-31"})).url == press.url and found.date == "2024-10-02"


def test_a_late_release_of_an_old_series_is_not_simply_the_newest():
    late = [{"name": n, "releaseDate": d} for n, d in (("4.3", "2024-08-15"), ("3.6", "2024-09-09"), ("4.2", "2023-11-30"))]
    both = Releases(None, None).choose("newest Duck feature release as of December 31 2024", late)
    assert [(r["name"], r.get("aside", False)) for r in both] == [("4.3", False), ("3.6", False)]


def test_the_release_before_the_one_asked_about_is_only_there_to_check():
    line = [{"name": n, "releaseDate": d} for n, d in (("4.3", "2024-08-15"), ("4.2", "2023-11-30"), ("4.1", "2023-07-06"))]
    pick = lambda q: [(r["name"], r.get("aside", False)) for r in Releases(None, None).choose(q, line)]
    assert pick("newest Duck release as of December 31 2024") == [("4.3", False), ("4.2", True)]
    assert pick("previous to newest Duck release as of December 31 2024") == [("4.2", False), ("4.3", True)]
    assert pick("newest Duck release and the one before it as of December 31 2024") == [("4.3", False), ("4.2", False)]
