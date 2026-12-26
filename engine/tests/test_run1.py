"""What the first practice run got wrong, rebuilt on local pages with invented names and numbers."""
from test_blockers import codes, everything, find, read


def test_real_test_beats_lists_and_its_table_comes_along(call, site):
    q = "which print spooler for 7,000 pages a day on one small server, based on a real test"
    top = find(call, site, q)
    assert top[0]["url"].endswith("/trial"), top
    _, got = read(call, top[0]["url"], q)
    assert "Plover | 0" in got["content"] and "I would pick Plover" in got["content"]
    assert not any("/spool" in r["url"] for r in top), "paid lists do not meet a request for a real test"


def test_guidance_that_says_it_is_stale_loses_to_the_register(call, site):
    urls = [r["url"].rsplit("/", 1)[1] for r in find(call, site, "Quarry noise limit decibels")]
    assert urls.index("rules") < urls.index("guidance")
    seen = call("inspect", url=site + "/guidance", query="noise limit")
    assert "outdated" in codes(seen) and "/rules" in next(w["detail"] for w in seen["warnings"] if w["code"] == "outdated")


def test_register_says_which_rows_do_not_apply(call, site):
    _, got = read(call, site + "/rules", "noise limit")
    note = next(w["detail"] for w in got["warnings"] if w["code"] == "other")
    assert "12/Q changes 9/Q: \"Suspends rule 9/Q" in note and "15/Q only takes effect on 2099-01-01" in note
    assert not any(w["code"] == "other" for w in call("inspect", url=site + "/plans", query="seats")["warnings"])


def test_numbered_pages_without_a_next_link(call, site):
    assert "Replacing the washer fixed it" in everything(call, site + "/numbered")[1]
    assert "Tighten the valve" not in everything(call, site + "/numbered?page=2")[1]


def test_sign_in_screen_cannot_pass_as_an_answer(call, site):
    seen = call("inspect", url=site + "/forum", query="replies")
    note = next(w["detail"] for w in seen["warnings"] if w["code"] == "login_required")
    assert seen["outline"] == [] and "does not mean the page is empty" in note


def test_deciding_sentence_is_in_the_first_slice(call, site):
    _, got = read(call, site + "/ruling", "Alder v. Finch right to a paid interpreter at a hearing")
    assert "We hold that there is no right to a paid interpreter at a hearing." in got["content"]
    assert len(got["content"]) < 3200


def test_first_slice_fits_the_role_that_found_the_page(call, site):
    q = "Harborcloud plan"
    for role, need in (("finance", "$7 per month"), ("security", "within 9 hours")):
        assert find(call, site, q, role=role)[0]["url"].endswith("/service")
        assert need in read(call, site + "/service", q)[1]["content"], role


def test_role_reaches_pages_the_plain_question_misses(call, site):
    q = "what is a library van"
    assert not any("/van-" in r["url"] for r in find(call, site, q)[:3])
    assert find(call, site, q, role="primary school teacher")[0]["url"].endswith("/van-school")
    assert find(call, site, q, role="disaster relief coordinator")[0]["url"].endswith("/van-crisis")


def test_site_name_bar_is_not_a_slice(call, site):
    seen = call("inspect", url=site + "/trial", query="spooler")
    assert not any("Sign in" in call("open", url=site + "/trial", slice_id=s["slice_id"])["content"] for s in seen["outline"])


def test_courts_own_site_is_the_source_for_a_judgment():
    from flame.cases import COURT
    from flame.find import about_case
    assert all(COURT.search(h) for h in ("ecf.ca8.uscourts.gov", "www.supremecourt.gov", "www.supremecourt.uk", "courts.state.example"))
    assert not any(COURT.search(h) for h in ("www.courtlistener.com", "law.justia.com", "tenniscourts-direct.com"))
    q = "Alder v. Finch, 12 F.3d 34 right to an interpreter"
    assert about_case(q, "ALDER, Petitioner, v. FINCH, Respondent.")
    assert not about_case(q, "Birch v. Rowan. " + "Other text. " * 200 + "See Alder v. Finch.")


def test_locked_thread_is_blocked_then_read_in_full_with_the_wrong_answer_flagged(call, site):
    out = call("inspect", url=site + "/club", query="the fix that works")
    assert out["outline"] == [] and codes(out) == ["login_required"]
    assert "0 replies" not in str(out)
    account = {"username": "", "password": "", "login_url": site + "/login", "cookie": "sid=good"}
    seen, text = everything(call, site + "/club", account=account)
    assert "clear it" in text and "Clearing the vent fixed it" in text and "login_required" not in codes(seen)
    note = next(w["detail"] for w in seen["warnings"] if w["code"] == "other")
    assert "Do not lift the limit" in note and "fixed it" in note
    assert "login_required" in codes(call("inspect", url=site + "/club", query="the fix that works")), "the login must not leak into a signed-out read"


CAPTION = """United States Court of Appeals
FOR THE NORTHERN CIRCUIT
___________
No. 07-9999
___________
Ann Alder, *
*
Petitioner, *
* Petition for Review of an Order
v. * of the Board.
Ben C. Finch, Attorney General, *
*
Respondent. *
___________
Submitted: March 13, 2008
Filed: August 5, 2008
"""


def test_judgment_is_named_and_dated_from_its_first_page():
    from flame.page import Block, _case_name, _finish_pdf
    from types import SimpleNamespace
    page = _finish_pdf(SimpleNamespace(url="https://court.example/1.pdf", status=200), {"Title": "Corel Office Document", "ModDate": "D:20080801120711"},
                       [Block("Page 1", 2, "heading"), *(Block(x) for x in CAPTION.strip().split("\n"))])
    assert page.title == "Ann Alder v. Ben C. Finch | United States Court of Appeals for the Northern Circuit"
    assert page.date == "2008-08-05", "the filing date, not the day the file was made or the case was heard"
    assert _case_name("FOR PUBLICATION\nUNITED STATES COURT OF APPEALS\nFOR THE NINTH CIRCUIT\nALDER LABS, INC.,\nPlaintiff-Appellee,\nv.\nFINCH CORPORATION,\nDefendant-Appellant.").startswith("ALDER LABS v. FINCH CORPORATION |")
    assert _case_name("UNITED STATES COURT OF APPEALS\nFOR THE SIXTH CIRCUIT\nTHE STATE OF ALDER, ┐\nPlaintiff-Appellee, │\n> No. 14-1\nv. │\nBEN FINCH, │\nDefendant. │").startswith("THE STATE OF ALDER v. BEN FINCH |")
    assert _case_name("Annual report\nSales v. costs grew.\nAlder v. Finch was cited.") == ""


def test_ruling_passage_holds_the_ruling_not_other_courts(call, site):
    q = "Alder v. Finch right to a paid interpreter at a hearing"
    _, got = read(call, site + "/ruling", q)
    assert "We hold that there is no right" in got["content"] and "other courts have differed" not in got["content"]
    assert got["content"].startswith("From: Alder v. Finch")


def test_a_later_official_page_that_quotes_a_ruling_does_not_make_it_a_copy():
    from types import SimpleNamespace
    from flame.find import CASE, _copies
    text = " ".join(f"The court said point {i} about removal and counsel." for i in range(30))
    card = lambda url, day: {"hit": SimpleNamespace(url=url), "date": day, "title": "Magnus v. Orr", "body": text}
    assert list(_copies([card("https://www.justice.gov/brief", "2014-10-21"), card("https://cases.example/1", "2005-12-27")])) == [0]
    assert list(_copies([card("https://cases.example/1", "2008-08-05"), card("https://ecf.uscourts.gov/1", "2008-08-05")])) == [0]
    case = CASE.search("Magnus v. Orr, 1 F.3d 2")
    assert list(_copies([card("https://ecf.uscourts.gov/1", "2008-08-05"), card("https://cases.example/1", "2001-01-01")], case)) == [1], "a copy with a wrong early date"
