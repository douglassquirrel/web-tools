"""fetch-page --named: say to any site that the request comes from a program (Settled 14)."""

import json

import pytest

from tests.site import page, redirect
from webtools import fetch_page

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


def agents_received(site):
    return [
        {name.lower(): value for name, value in request["headers"].items()}["user-agent"]
        for request in site.requests
    ]


@waiting
def test_named_sends_the_named_agent_to_any_site(fetch, site):
    site.routes["/data"] = page()
    code, _out, err = fetch(site.url("/data"), "--named")
    assert (code, err) == (0, "")
    assert agents_received(site) == [fetch_page.NAMED_AGENT]


@waiting
def test_named_holds_through_a_redirect(fetch, site):
    site.routes["/old"] = redirect("/data")
    site.routes["/data"] = page()
    fetch(site.url("/old"), "--named")
    assert agents_received(site) == [fetch_page.NAMED_AGENT, fetch_page.NAMED_AGENT]


@waiting
def test_dry_run_says_that_the_named_agent_would_be_sent(fetch):
    code, out, _ = fetch("https://data.example.test/", "--named", "--dry-run")
    assert code == 0
    assert f"would send User-Agent: {fetch_page.NAMED_AGENT}" in out.splitlines()
    _, out, _ = fetch("https://data.example.test/", "--named", "--dry-run", "--json")
    assert json.loads(out)["would_send_user_agent"] == fetch_page.NAMED_AGENT


@waiting
def test_help_says_what_named_does(fetch):
    _, out, _ = fetch("--help")
    assert "--named" in out
