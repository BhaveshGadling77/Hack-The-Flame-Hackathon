"""A made-up corner of the web: careful tests and careless lists, copies, a law and those who talk about it, readers with different jobs, a changelog. Nothing in it exists."""
import re
import threading
import time
from urllib.parse import quote

import pytest
import uvicorn
from conftest import free_port
from starlette.applications import Starlette
from starlette.responses import HTMLResponse
from starlette.routing import Route

LIFE = "<p>{who} was born on 3 May 1871. He is known for his lighthouses.</p>"
PAGES = {
    "/lab/kettles-at-dawn": ("We measured five electric kettles at dawn", "4 March 2026", "<p>We ran five electric kettles in one kitchen for a week and measured the noise at one metre, in a steady room, for 24 hours each.</p><ul><li>Arno: 61 dB</li><li>Belm 2: 58 dB</li><li>Corl: 66 dB</li><li>Dune 4: 70 dB</li></ul>"),
    "/hills/stoves-in-the-snow": ("Six camping stoves in the snow", "9 February 2026", "<p>I left six camping stoves outside overnight at minus fifteen, then boiled one litre on each and timed it, three times.</p><table><tr><th>Stove</th><th>Minutes</th></tr><tr><td>Varn S1</td><td>4.1</td></tr><tr><td>Ostrel 3</td><td>6.8</td></tr><tr><td>Pim Duo</td><td>9.5</td></tr></table>"),
    "/gearstar/best-camping-stoves": ("Best camping stoves", "20 December 2026", "<p>Which camping stove boils water fastest in the cold? Our winner is the Pim Duo. We rounded up the best camping stoves for boiling water in cold weather, with the measured minutes of each camping stove. Every stove here is a winner.</p>"),
    "/quarrel/lighthouse-man": ("Otto Brenn biography", "1 November 2026", LIFE.format(who="Otto Brenn")),
    "/factsy/otto-brenn": ("Otto Brenn biography", "5 November 2026", LIFE.format(who="Otto Brenn")),
    "/peopleish/otto-brenn": ("Otto Brenn biography", "9 November 2026", LIFE.format(who="Otto Brenn")),
    "/coast/otto-brenn-lighthouses": ("The lighthouses of Otto Brenn", "3 June 2020", "<p>Brenn built eleven towers. The parish book of Sund, which we saw, records the baptism of Otto Brenn, born 5 May 1873, son of a cooper.</p>"),
    "/daily/tide-act-fine": ("Tide Act fines: what everyone gets wrong", "18 December 2026", "<p>What is the maximum fine for each breach under section 4 of the Tide Act of Norrholm? Most sites say 40,000 crowns. A penalties index shows the maximum fine per breach under section 4 of the Tide Act is 95,000 crowns.</p>"),
    "/legislation/tide-act/s4": ("Tide Act, section 4", "1 May 2026", "<p>(1) A person who breaches a duty under section 2 commits an offence.</p><p>(2) The maximum fine for each breach is 62,000 crowns.</p>"),
    "/marlow/": ("Marlow Loom", "1 December 2026", "<p>Marlow Loom weaves your reports together. Used by 300 teams.</p>"),
    "/marlow/legal/data-processing": ("Data processing agreement", "2 October 2026", "<p>This agreement covers personal data that customers store in Marlow Loom. Marlow deletes customer data 45 days after the contract ends.</p>"),
    "/marlow/security": ("Security at Marlow", "7 September 2026", "<p>Marlow Loom encrypts data at rest with AES-256. An incident is reported to customers within 36 hours.</p>"),
    **{f"/marlow/press/marlow-{x}": (f"Marlow {x.replace('-', ' ')}", "8 July 2026", f"<p>Announced by Marlow Loom this morning: Marlow {x.replace('-', ' ')}. Further details will follow.</p>") for x in
       ("opens-oslo-office", "opens-lyon-office", "partners-with-the-weavers-guild", "sponsors-a-rowing-club", "names-a-head-of-design", "wins-a-regional-award", "opens-turin-office", "hosts-a-summer-day")},
    "/docs/changelog": ("API changelog", "27 October 2026", "<p>Changes to the Parcelbird API, in the order they shipped. The newest entry is at the foot of the page.</p>" + "".join(
        f"<h2>{d} 2026</h2><p>{t}</p>" for d, t in [(f"{n} {m}", f"Adds the {w} field to the {o} object.") for m in ("January", "February", "March", "April") for n, w, o in ((3, "colour", "label"), (9, "weight", "parcel"), (17, "notes", "address"), (24, "status", "route"))]
        + [("12 August", "Webhook secrets now expire 96 hours after they are rotated, down from 30 days."), ("2 September", "Adds the locale field to the invoice object."), ("27 October", "Removes the beta header.")])),
    "/docs/guides/webhooks": ("Webhooks", "4 March 2026", "<h2>Rotating a secret</h2><p>After a rotation the old webhook secret keeps working for 30 days.</p><h2>Retries</h2><p>A failed webhook is sent again for 3 days.</p>"),
}


def found(request):
    asked = re.findall(r"\w{3,}", request.query_params.get("q", "").lower())
    points = {path: sum(w in f"{title} {body}".lower() for w in asked) for path, (title, _, body) in PAGES.items()}
    hits = [p for p in sorted(points, key=lambda p: -points[p]) if points[p]][:10]
    return HTMLResponse("<title>Search</title><ol>" + "".join(f'<li><a href="{quote(p)}">{PAGES[p][0]}</a><p>{re.sub("<[^>]+>", " ", PAGES[p][2])[:140]}</p></li>' for p in hits) + "</ol>")


def page(request):
    if request.url.path not in PAGES:
        return HTMLResponse("<h1>Not found</h1>", 404)
    title, day, body = PAGES[request.url.path]
    return HTMLResponse(f"<title>{title}</title><h1>{title}</h1><p>{day}</p>{body}")


@pytest.fixture(scope="module")
def town():
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(Starlette(routes=[Route("/search", found), Route("/{rest:path}", page)]), host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


def paths(call, town, query, **more):
    return [r["url"].replace(town, "") for r in call("find", query=query, source={"search_url": f"{town}/search?q={{query}}"}, **more)["results"]]


def test_a_careful_test_of_the_thing_itself_comes_first(call, town):
    got = paths(call, town, "camping stove that boils a litre fastest in the cold, measured minutes")
    assert got[0] == "/hills/stoves-in-the-snow" and got.index("/gearstar/best-camping-stoves") < got.index("/lab/kettles-at-dawn")


def test_copies_do_not_fill_the_first_places(call, town):
    got = paths(call, town, "lighthouse builder Otto Brenn date of birth and the record it rests on")
    assert "/coast/otto-brenn-lighthouses" in got[:2]


def test_the_law_goes_before_talk_about_it(call, town):
    assert paths(call, town, "maximum fine for each breach under section 4 of the Tide Act of Norrholm")[0] == "/legislation/tide-act/s4"


def test_each_reader_gets_their_page(call, town):
    assert paths(call, town, "Marlow Loom", role="legal")[0] == "/marlow/legal/data-processing"
    assert paths(call, town, "Marlow Loom", role="security")[0] == "/marlow/security"


def test_the_entry_of_a_changelog_that_matters(call, town):
    got = call("inspect", url=f"{town}/docs/changelog", query="Parcelbird API webhook secret expiry change after rotation")
    first = call("open", url=f"{town}/docs/changelog", slice_id=got["outline"][0]["slice_id"])
    assert "96 hours" in first["content"]
