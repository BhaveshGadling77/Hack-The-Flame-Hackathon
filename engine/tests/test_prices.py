"""Pages whose prices are put in by a script."""
from flame.fetch import Reply
from flame.page import UNPRICED, Page, Slice, fill_in, parse


def whole(call, url):
    seen = call("inspect", url=url, query="")
    return seen, "\n".join(call("open", url=url, slice_id=s["slice_id"])["content"] for s in seen["outline"])


def test_prices_a_script_puts_in_are_there_with_their_region(call, site):
    seen, text = whole(call, site + "/boat-prices")
    assert "Two seats | $7.25 per hour" in text and "Four seats | $11.5 per hour" in text, text
    assert "prices for North Lake" in text and "priceOf" not in text and not seen["warnings"], (text, seen["warnings"])


def test_the_text_a_browser_would_lose_is_kept(call, site):
    text = whole(call, site + "/boat-prices")[1]
    assert "returned at the pier" in text and "first 20 minutes of each day are free" in text, text


def test_prices_that_never_come_are_said_to_be_missing(call, site):
    seen, _ = whole(call, site + "/boat-prices-broken")
    assert [w["code"] for w in seen["warnings"]] == ["partial"], seen["warnings"]


def test_a_place_for_a_price_is_told_from_a_price():
    for x in ("<td>{priceOf!lambda/lambda!Duration} for every GB-second</td>", "<span>$-</span>/GB-s", "{{ plan.price }}", "$-- per seat"):
        assert UNPRICED.search(x), x
    for x in ('{"price":12}', "<div data-item='{&quot;price&quot;:12}'>", "a loss of $-5 million", r"{\\frac {\\text{price}}{q}}", "P_{price}", "$5 - $10", "priced at $0.20", "from $20-$30 per month"):
        assert not UNPRICED.search(x), x
    page = parse(Reply("https://a.example/", 200, {"content-type": "text/html"}, b"<title>T</title><p>A boat costs $5 per hour.</p><script>const t='{priceOf!two!Hour}'</script>"))
    assert not page.unpriced


def test_only_tables_with_new_prices_are_taken_over():
    def table(i, title, text):
        return Slice(i, "table", title, text)
    page = Page("https://a.example/", slices=[Slice("s1", "section", "Hire", "Hire a boat."), table("t1", "Rows", "Boat | Price\nTwo | {priceOf!two}\nFour | {priceOf!four}"), table("t2", "Sizes", "Boat | Seats\nTwo | 2")])
    drawn = Page("https://a.example/", slices=[table("t1", "Rows", "Boat | Price\nTwo | $7\nFour | $9"), table("t2", "Sizes", "Boat | Seats\nTwo | 2"), table("t3", "Extras", "Item | Price\nVest | $1")])
    assert fill_in(page, drawn) == 2
    assert [s.id.split("-")[0] for s in page.slices] == ["s1", "t1", "t2", "t3"] and "$9" in page.slices[1].content and "$1" in page.slices[3].content
