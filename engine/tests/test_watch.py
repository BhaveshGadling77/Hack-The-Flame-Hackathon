"""Plain pages are quick, and a page that is checked again is read again."""
import asyncio
import struct
import time

import pytest

from flame import names


def first_piece(call, url, query):
    page = call("inspect", url=url, query=query)
    return page, call("open", url=url, slice_id=page["outline"][0]["slice_id"])


def test_a_page_checked_again_shows_what_changed(call, site):
    url = site + "/changing"
    page, piece = first_piece(call, url, "latest version")
    before = piece["content"].split("version is ")[1].split(".")[0]
    assert not page["warnings"], "nothing to compare with yet"
    time.sleep(1.8)
    page, piece = first_piece(call, url, "latest version")
    after = piece["content"].split("version is ")[1].split(".")[0]
    assert int(after) > int(before)
    note = next(w["detail"] for w in page["warnings"] if w["code"] == "other")
    assert f"version is {before}.0" in note and f"version is {after}.0" in note


def test_opening_the_same_piece_later_gives_the_current_text(call, site):
    url = site + "/changing"
    _, piece = first_piece(call, url, "which version")
    time.sleep(1.8)
    again = call("open", url=url, slice_id=piece["slice_id"])
    assert again["content"] != piece["content"]


def test_questions_that_arrive_together_share_one_copy(call, site):
    url = site + "/changing"
    time.sleep(1.8)
    a = first_piece(call, url, "newest version")[1]["content"]
    b = first_piece(call, url, "package version number")[1]["content"]
    assert a == b


def test_a_plain_page_is_far_quicker_than_one_that_needs_a_browser(call, site):
    def took(path):
        start = time.monotonic()
        call("inspect", url=site + path, query="opening hours")
        return time.monotonic() - start
    plain = max(took(p) for p in ("/quay/1", "/quay/2", "/quay/3"))
    drawn = took("/js")
    assert plain < 0.4 and plain * 3 < drawn, (plain, drawn)


class Dns(asyncio.DatagramProtocol):
    """A name server that loses the first packets it is sent."""
    def __init__(self, lose):
        self.lose, self.asked = lose, 0

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.asked += 1
        if self.asked > self.lose:
            head = data[:2] + struct.pack(">HHHHH", 0x8180, 1, 1, 0, 0)
            self.transport.sendto(head + data[12:] + b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + bytes([93, 184, 216, 34]), addr)


def test_a_lost_lookup_is_repeated_at_once(monkeypatch):
    async def go():
        loop = asyncio.get_running_loop()
        line, server = await loop.create_datagram_endpoint(lambda: Dns(lose=2), local_addr=("127.0.0.1", 0))
        monkeypatch.setattr(names, "PORT", line.get_extra_info("sockname")[1])
        monkeypatch.setattr(names, "_servers", lambda: ["127.0.0.1"])

        async def stuck(*a, **k):  # the system is still waiting to ask again
            await asyncio.sleep(5)
        monkeypatch.setattr(loop, "getaddrinfo", stuck)
        start = time.monotonic()
        found = await names.Names().find("ferry.example.org")
        line.close()
        return found, time.monotonic() - start
    found, took = asyncio.run(go())
    assert found == ["93.184.216.34"] and took < 0.6, took


@pytest.mark.parametrize("reply", [b"", b"\x00\x01\x81\x80", b"\x00\x02" + b"\x81\x80" + b"\0" * 40])
def test_a_reply_that_does_not_fit_the_question_is_ignored(reply):
    assert names._answer(reply, names._question("ferry.example.org", 1)) is None
