"""Kinds of failure the benchmark lists that the practice cases do not cover."""
from test_blockers import codes, everything, find, read


def test_a_slow_official_page_is_waited_for(call, site):
    top = find(call, site, "quay berth fee register")
    assert top[0]["url"].endswith("/quay/register") and "Not opened" not in top[0]["why"], top[:3]
