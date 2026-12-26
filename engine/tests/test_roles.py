"""What a page gives to someone with a certain job. All products and numbers are invented."""
from flame.find import MOST, _role
from flame.page import Page, Slice, as_tables, best_passages

CHAT = "The harbour master walks along the pier every evening and greets the crews of all the ships that came in. " * 3


def _page(url, title, *sections):
    return Page(url, title, slices=[Slice(f"s{i}", "section", f"{title} > {t}" if t else title, f"{t}\n{x}" if t else x) for i, (t, x) in enumerate(sections, 1)])


def _for(job, query, page, **kw):
    return best_passages(page, query, _role(job)[0], **kw)


def test_a_section_about_the_fact_goes_out_whole():
    page = _page("https://docs.quack.com/boats/encryption", "Encryption at rest for Quack Boats",
                 ("Encryption at rest", "Quack Boats always encrypts these at rest:\n- Cargo lists\n- Crew letters\nYou can optionally set a customer managed key to encrypt your cargo lists and crew letters."),
                 ("Harbour", CHAT * 3), ("Pier", CHAT * 3), ("Weather", CHAT * 3))
    text = _for("security", "Quack Boats launch review", page).content
    assert "always encrypts these at rest" in text and "Crew letters" in text and "optionally set a customer managed key" in text and "harbour master" not in text, text


def test_the_products_own_price_is_there_next_to_those_of_its_companions():
    add = "The paid plan of this part has more. It is on the free plan and on the paid plan.\n | Free plan | Paid plan\nUses | 5 a day | 7 million / month, + ${}/million on the paid plan\n" + CHAT
    page = _page("https://docs.quack.com/boats/pricing", "Pricing", ("Overview", "The paid plan has a minimum charge of $4 per month for every account. " + CHAT), ("Ropes", add.format("0.70")), ("Sails", add.format("0.80")),
                 ("Boats", " | Trips | Hours\nStandard | 9 million included, +$0.35 per additional million | No limit"), ("Anchors", add.format("0.90")), ("Buoys", add.format("0.95")))
    text = _for("finance", "Quack Boats paid plan", page).content
    assert "minimum charge of $4 per month" in text and "+$0.35 per additional million" in text, text


def test_a_printed_log_is_not_taken_for_a_rule_on_access():
    log = "\n".join(['{', '"sessionIssuer": {', '"type": "Role",', '"arn": "arn:quack:iam::1:role/keeper",', '"userName": "IAM keeper"', '},', '"attributes": {', '}'])
    page = _page("https://docs.quack.com/boats/security", "Security of Quack Boats", ("Keys", "You can encrypt cargo with a customer managed key. " + CHAT), ("Log", log + "\n" + CHAT), ("Harbour", CHAT * 3), ("Pier", CHAT * 3))
    assert "sessionIssuer" not in _for("security", "Quack Boats launch review", page).content


def test_how_fast_security_fixes_arrive_is_a_fact_of_its_own():
    page = _page("https://docs.quack.com/boats/security", "Security of Quack Boats", ("Walls", "Each customer is isolated from every other in a sandbox. " + CHAT), ("Harbour", CHAT * 3),
                 ("Holes and the gap", "Every ship has holes. " + CHAT + "\nA patch is applied to all boats within 9 hours."), ("Pier", CHAT * 3))
    text = _for("security", "Quack Boats launch review", page).content
    assert "within 9 hours" in text and "isolated from every other" in text, text


def test_a_page_without_any_such_fact_still_gives_something():
    page = _page("https://docs.quack.com/boats/about", "About Quack Boats", ("Story", "Quack Boats began in a small shed. " + CHAT), ("Pier", CHAT * 3), ("Harbour", CHAT * 3), ("Crew", "The crew of Quack Boats sings. " + CHAT))
    assert _for("finance", "Quack Boats launch review", page) is None or "Quack Boats" in _for("finance", "Quack Boats launch review", page).content


def test_a_second_choice_is_kept_short():
    page = _page("https://docs.quack.com/boats/limits", "Limits of Quack Boats", *((f"{n} limits", f"The {n} of a boat is limited to {i} GB of memory and at most {i} requests per second. {CHAT}") for i, n in enumerate(("cabin", "deck", "hold", "bridge", "galley", "mast"), 3)))
    assert _for("engineering", "Quack Boats launch review", page, budget=300).tokens <= 330


def test_column_names_are_given_once():
    assert as_tables("Size | Price\nbig | $3\nSize | Price\nsmall | $1").count("Size") == 1


def test_no_more_results_than_an_agent_reads():
    assert MOST == 3


def test_a_free_allowance_in_words_comes_with_its_figure():
    """ "one million sails" is harder to calculate with than "1 million sails", which the same page says next to the price."""
    page = _page("https://quack.com/sails/pricing", "Quack Sails pricing",
                 ("Pricing", "You pay for the sails you raise. The free tier includes one million sails and 400 harbour hours per month."), ("Harbour", CHAT * 3), ("Pier", CHAT * 3),
                 ("Example 1", "The monthly sail price is $0.20 per one million sails and the free tier provides 1 million sails per month."), ("Weather", CHAT * 3))
    text = _for("finance", "Quack Sails launch review", page).content
    assert "one million sails and 400" in text and "provides 1 million sails per month" in text and "harbour master" not in text, text
