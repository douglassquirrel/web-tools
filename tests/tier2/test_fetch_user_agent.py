"""fetch-page: the User-Agent sent, Retry-After, and --dry-run (Settled 12)."""

import json
from typing import ClassVar

import pytest

from tests.site import Answer, page
from webtools import fetch_page


def agent_received(site, n=0):
    return {k.lower(): v for k, v in site.requests[n]["headers"].items()}["user-agent"]


@pytest.fixture
def local_is_wikimedia(monkeypatch):
    """Treat 127.0.0.1 as one of Wikimedia's hosts, so the test server sees what they would."""
    monkeypatch.setattr(fetch_page, "WIKIMEDIA", ("127.0.0.1",))


def test_a_wikimedia_host_receives_the_named_agent(fetch, site, local_is_wikimedia):
    site.routes["/wiki/Harbour"] = page()
    fetch(site.url("/wiki/Harbour"))
    assert agent_received(site) == fetch_page.NAMED_AGENT


def test_any_other_host_receives_the_browser_like_agent(fetch, site):
    site.routes["/p"] = page()
    fetch(site.url("/p"))
    assert agent_received(site) == fetch_page.USER_AGENT


class Recorded:
    """A fake connection: a redirect from the first host to news.example.test, then a page."""

    public = True
    sent: ClassVar[list] = []

    def __init__(self, host, port=None, timeout=None, context=None):
        self.host = host

    def request(self, method, target, headers):
        Recorded.sent.append((self.host, headers["User-Agent"]))

    def getresponse(self):
        return FakeResponse(self.host)

    def close(self):
        pass


class FakeResponse:
    length, chunked = 0, False

    def __init__(self, host):
        self.redirecting = host == "en.wikipedia.org"
        self.status = 302 if self.redirecting else 200
        self.body = b"" if self.redirecting else b"<p>page</p>"

    def getheaders(self):
        if self.redirecting:
            return [("Location", "https://news.example.test/b")]
        return [("Content-Type", "text/html")]

    def read(self, n):
        data, self.body = self.body[:n], self.body[n:]
        return data


def test_the_agent_is_chosen_again_for_each_redirect(fetch, monkeypatch):
    Recorded.sent = []
    monkeypatch.setattr(fetch_page, "SecureConnection", Recorded)
    code, _out, _err = fetch("https://en.wikipedia.org/wiki/Harbour")
    assert code == 0
    assert Recorded.sent == [
        ("en.wikipedia.org", fetch_page.NAMED_AGENT),
        ("news.example.test", fetch_page.USER_AGENT),
    ]


@pytest.mark.parametrize("status", [429, 503])
def test_retry_after_in_seconds_is_reported_in_detail(fetch, site, status):
    site.routes["/p"] = Answer(status, b"<title>Wikimedia Error</title>", {"Retry-After": "120"})
    code, out, err = fetch(site.url("/p"), "--json")
    result = json.loads(out)
    assert (code, result["verdict"]) == (7, "later")
    assert result["detail"] == "the site asks to wait 120 seconds"
    assert "the site asks to wait 120 seconds" in err


def test_retry_after_as_a_date_is_reported_as_given(fetch, site):
    when = "Wed, 21 Oct 2026 07:28:00 GMT"
    site.routes["/p"] = Answer(429, b"", {"Retry-After": when})
    _, out, _ = fetch(site.url("/p"), "--json")
    assert json.loads(out)["detail"] == f"the site asks to wait until {when}"


def test_a_429_without_retry_after_has_no_detail(fetch, site):
    site.routes["/p"] = Answer(429, b"")
    _, out, _ = fetch(site.url("/p"), "--json")
    assert json.loads(out)["detail"] is None


def test_dry_run_says_which_agent_it_would_send(fetch):
    _, out, _ = fetch("https://en.wikipedia.org/wiki/Harbour", "--dry-run")
    assert f"would send User-Agent: {fetch_page.NAMED_AGENT}" in out.splitlines()
    _, out, _ = fetch("https://news.example.test/", "--dry-run", "--json")
    assert json.loads(out)["would_send_user_agent"] == fetch_page.USER_AGENT


def test_help_says_which_agent_goes_where(fetch):
    _, out, _ = fetch("--help")
    assert "Wikimedia" in out and fetch_page.NAMED_AGENT in out
