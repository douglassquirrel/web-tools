"""fetch-page --user-agent: the caller's own name, sent exactly (Settled 15)."""

import json

import pytest

from tests.site import page, redirect
from webtools import fetch_page

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

OWN = "feed-reader/2 (a 'quoted' \"name\"; $HOME)"


def agents_received(site):
    return [
        {name.lower(): value for name, value in request["headers"].items()}["user-agent"]
        for request in site.requests
    ]


@waiting
def test_the_text_is_sent_exactly_through_a_redirect(fetch, site):
    site.routes["/old"] = redirect("/feed")
    site.routes["/feed"] = page()
    code, _out, err = fetch(site.url("/old"), "--user-agent", OWN)
    assert (code, err) == (0, "")
    assert agents_received(site) == [OWN, OWN]


@waiting
def test_it_takes_the_place_of_the_name_sent_to_wikimedia(fetch, site, monkeypatch):
    monkeypatch.setattr(fetch_page, "WIKIMEDIA", ("127.0.0.1",))
    site.routes["/wiki"] = page()
    fetch(site.url("/wiki"), "--user-agent", OWN)
    assert agents_received(site) == [OWN]


@waiting
def test_dry_run_shows_it(fetch):
    code, out, _ = fetch("https://feeds.example.test/", "--user-agent", OWN, "--dry-run")
    assert code == 0
    assert f"would send User-Agent: {OWN}" in out.splitlines()
    _, out, _ = fetch("https://feeds.example.test/", "--user-agent", OWN, "--dry-run", "--json")
    assert json.loads(out)["would_send_user_agent"] == OWN


@waiting
@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("", "is empty"),
        ("   ", "is empty"),
        ("reader\r\nX-Other: 1", "control character"),
        ("reader\n", "control character"),
        ("reader\t1", "control character"),
        ("reader\x7f", "control character"),
        ("lecteur-français", "cannot be sent"),
    ],
)
def test_text_that_cannot_be_a_name_is_refused_before_any_request(fetch, site, text, why):
    code, out, err = fetch(site.url("/"), "--user-agent", text)
    assert (code, out) == (2, "")
    assert err.startswith("fetch-page: ")
    assert "--user-agent" in err and why in err
    assert site.requests == []


@waiting
def test_it_cannot_be_given_with_named(fetch, site):
    code, out, err = fetch(site.url("/"), "--named", "--user-agent", OWN)
    assert (code, out) == (2, "")
    assert "not allowed with" in err
    assert site.requests == []
