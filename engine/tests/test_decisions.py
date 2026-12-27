"""The newest decision of a committee, the one before, and the one that held on a given day."""
import asyncio

from flame.decisions import look_up, pick
from flame.fetch import Reply
from flame.page import parse, rank_slices
from flame.text import find_date, says

DAYS = ["2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30", "2025-09-17"]


def test_which_decision_is_meant():
    assert pick("most recent FOMC statement federal funds target range", DAYS)[0] == "2025-09-17"
    assert pick("FOMC statement before the most recent federal funds target range", DAYS)[0] == "2025-07-30"
    assert pick("federal funds target range as of June 30, 2025", DAYS)[0] == "2025-06-18"
    assert pick("federal funds target range as of May 2025 FOMC", DAYS)[0] == "2025-05-07"
    assert pick("previous to latest FOMC statement as of June 30, 2025", DAYS)[0] == "2025-05-07"
    assert pick("FOMC statement March 2025 target range", DAYS) == ["2025-03-19"]
    assert pick("FOMC statement March 19, 2025 target range", DAYS) == ["2025-03-19"]
    assert pick("what does the FOMC do", DAYS) == []


def test_each_bank_writes_its_days_in_its_own_way():
    lists = {"federalreserve.gov": '<a href="/newsevents/pressreleases/monetary20250618a.htm">HTML</a> <a href="/monetarypolicy/fomcminutes20250618.htm">Minutes</a> <a href="/newsevents/pressreleases/monetary20250507a.htm">HTML</a>',
             "ecb.europa.eu/press/govcdec/mopo/2025": '<a href="/press/pr/date/2025/html/ecb.mp250605~3b5f67d007.en.html">x</a> <a href="/press/pr/date/2025/html/ecb.mp250605~3b5f67d007.de.html">x</a> <a href="/press/pr/date/2025/html/ecb.mp250417~42727d0735.en.html">x</a>',
             "bankofengland.co.uk": '<a href="/monetary-policy-summary-and-minutes/2025/june-2025">x</a> <a href="/monetary-policy-summary-and-minutes/2025/may-2025">x</a>'}

    class Fetcher:
        async def get(self, url, **_):
            body = next((v for k, v in lists.items() if k in url), None)
            if body is None:
                raise OSError(url)
            return Reply(url, 200, {}, body.encode())
    ask = lambda q: [h.url for h in asyncio.run(look_up(Fetcher(), q))]
    assert ask("FOMC statement as of June 30, 2025") == [f"https://www.federalreserve.gov/newsevents/pressreleases/monetary2025{d}a.htm" for d in ("0618", "0507")]
    assert ask("FOMC minutes June 2025") == ["https://www.federalreserve.gov/monetarypolicy/fomcminutes20250618.htm"]
    assert ask("ECB deposit facility rate as of June 30, 2025")[0].endswith("mp250605~3b5f67d007.en.html")
    assert ask("previous ECB monetary policy decision as of June 30, 2025")[0].endswith("mp250417~42727d0735.en.html")
    assert ask("Bank of England Bank Rate decision June 2025")[0].endswith("/june-2025")
    assert ask("how many ducks are on the pond") == []


def test_a_question_about_a_rate_gets_the_sentence_with_the_rate():
    html = """<html><head><title>Monetary policy decisions</title></head><body><h1>Monetary policy decisions</h1><h2>5 June 2025</h2>
      <p>The pond council today decided to lower the three key pond rates by 25 basis points. The decision to lower the duck facility rate, through which the council steers its monetary policy, is based on its outlook.</p>
      <p>Inflation is currently at around 2% on the pond. The projections see inflation at 1.6% in 2026. The next monetary policy decision of the council will rest on such figures, with prices of bread as the main risk.</p>
      <h2>Key pond rates</h2><p>The council decided to lower the rates. Accordingly, the rates on the duck facility and the drake facility will be decreased to 2.00% and 2.15% respectively, with effect from 11 June 2025.</p>
      <h2>Bread purchases</h2><p>The bread portfolio is declining at a measured and predictable pace, as the pond no longer reinvests the crumbs from maturing loaves, and has not done so for a year.</p></body></html>"""
    page = parse(Reply("https://pond.eu/mp", 200, {"content-type": "text/html"}, html.encode()))
    assert "2.00%" in rank_slices(page, "pond duck facility rate as of June 30, 2025 monetary policy decision")[0][1].content


def test_versions_in_a_publishers_own_list():
    rows = "".join(f"<tr><td>{v}</td>\n<td>{y}</td>\n<td>{day}</td></tr>" for v, y, day in (("17.0.0", 2025, "September 9"), ("16.0.0", 2024, "September 10"), ("15.1.0", 2023, "September 12"), ("4.0.1", 2004, "March 31")))

    class Fetcher:
        async def get(self, url, **_):
            return Reply(url, 200, {}, rows.encode())
    ask = lambda q: [(h.url.split("/")[-2], h.date) for h in asyncio.run(look_up(Fetcher(), q))]
    assert ask("previous to newest Unicode Standard version as of January 31 2025 release date")[0] == ("Unicode15.1.0", "2023-09-12")
    assert ask("newest Unicode Standard version as of January 31 2025 release date")[0] == ("Unicode16.0.0", "2024-09-10")
    assert ask("Unicode 15.1 release date") == [("Unicode15.1.0", "2023-09-12")]
    assert ask("Unicode character for a duck") == []


def test_dates_with_the_year_first():
    assert find_date("Unicode 15.1.0 | 2023 September 12 (Announcement)") == "2023-09-12" and says("5.40.0   2024-Jun-09", "2024-06-09")
    assert find_date("Copyright 2023 May 12, 2024") == "2024-05-12" and find_date("June 2023 May 3 people") is None


def test_the_current_revision_of_a_nist_publication():
    from flame.standards import look_up as standards
    row = '<tr id="result-{i}"><td><span id="pub-full-display-sm-{i}">{name}</span><a href="{link}">T</a></td><td>{day}</td></tr>'
    rows = [("SP 800-53 Rev. 4 (Final) (Withdrawn)", "/pubs/sp/800/53/r4/upd3/final", "1/22/2015"), ("SP 800-53 Rev. 4 (Final) (Withdrawn)", "/pubs/sp/800/53/r4/final", "4/30/2013"), ("SP 800-53B (Final)", "/pubs/sp/800/53/b/final", "12/10/2020"),
            ("SP 800-53 Rev. 5 (Final)", "/pubs/sp/800/53/r5/upd1/final", "12/10/2020"), ("SP 800-53 Rev. 6 (Initial Public Draft)", "/pubs/sp/800/53/r6/ipd", "1/10/2024")]

    class Fetcher:
        async def get(self, url, **_):
            return Reply(url, 200, {}, "".join(row.format(i=i, name=n, link=u, day=d) for i, (n, u, d) in enumerate(rows)).encode())
    ask = lambda q: [h.url.removeprefix("https://csrc.nist.gov/pubs/sp/800/53/") for h in asyncio.run(standards(Fetcher(), None, q))]
    assert ask("NIST SP 800-53 latest revision as of December 31 2024") == ["r5/upd1/final", "r4/upd3/final"]
    assert ask("NIST SP 800-53 revision before the newest one") == ["r4/upd3/final", "r5/upd1/final"]
    assert ask("newest revision of NIST SP 800-53 as of June 2014") == ["r4/final"]
    assert ask("NIST Special Publication 800-53 Rev. 4 publication date") == ["r4/upd3/final"]
    assert ask("NIST SP 800-53 access control baseline for moderate systems") == []


def test_a_publishers_own_list_goes_before_what_a_page_says_about_it():
    from flame.decisions import has_list
    from flame.releases import makers_own
    assert has_list("previous to newest R 4.x minor series initial release as of June 1 2025") and has_list("newest Unicode Standard version") and not has_list("newest Ruby 3.x release")
    assert not makers_own("https://somebody.github.io/notes/languages/data-science/r.html", "R", {"r-project.org"})
    assert not makers_own("https://somebody.github.io/notes/ruby.html", "Ruby", {"ruby-lang.org"})
    assert makers_own("https://gleam.github.io/news", "Gleam", set()) and makers_own("https://someone.github.io/gleam/news", "Gleam", set())
