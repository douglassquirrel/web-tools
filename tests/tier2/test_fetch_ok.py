"""fetch-page: a page that comes back, reported in plain lines and in JSON."""

import json

import pytest

from tests.site import page


def plain(out):
    """The plain output as a dict of its lines."""
    return dict(
        line.split(": ", 1) if ": " in line else (line.rstrip(":"), "") for line in out.splitlines()
    )


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_page_that_answers_200_is_ok_and_reported_in_plain_lines(fetch, site):
    site.routes["/story"] = page(title="The story", text="Once upon a time.")
    code, out, err = fetch(site.url("/story"))
    size = len(site.routes["/story"].body)
    assert code == 0
    assert err == ""
    assert out.splitlines() == [
        "verdict: ok",
        "refused_by: ",
        f"url: {site.url('/story')}",
        f"final_url: {site.url('/story')}",
        "status: 200",
        "content_type: text/html; charset=utf-8",
        "kind: html",
        "title: The story",
        f"size: {size}",
        "truncated: no",
        "fetched_at: 2026-01-02T03:04:05Z",
        "last_modified: ",
        "etag: ",
        "saved: ",
        "detail: ",
    ]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_json_gives_the_same_facts_as_one_object(fetch, site):
    site.routes["/story"] = page(title="The story")
    code, out, _ = fetch(site.url("/story"), "--json")
    _, plain_out, _ = fetch(site.url("/story"))
    facts = json.loads(out)
    assert code == 0
    assert facts == {
        "verdict": "ok",
        "refused_by": None,
        "url": site.url("/story"),
        "final_url": site.url("/story"),
        "status": 200,
        "content_type": "text/html; charset=utf-8",
        "kind": "html",
        "title": "The story",
        "size": len(site.routes["/story"].body),
        "truncated": False,
        "fetched_at": "2026-01-02T03:04:05Z",
        "last_modified": None,
        "etag": None,
        "saved": None,
        "detail": None,
    }
    lines = plain(plain_out)
    assert set(lines) == set(facts)
    for key, value in facts.items():
        assert lines[key] == shown(value), key


def shown(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def test_the_request_is_plain_with_no_cookies_and_a_browser_like_agent(fetch, site):
    site.routes["/"] = page()
    fetch(site.url("/"))
    assert len(site.requests) == 1
    headers = {k.lower(): v for k, v in site.requests[0]["headers"].items()}
    assert "Mozilla/5.0" in headers["user-agent"]
    assert "cookie" not in headers
    assert "authorization" not in headers
    assert headers["accept-encoding"] == "identity"


def test_a_title_with_non_ascii_and_markup_characters_comes_through_as_data(fetch, site):
    title = 'Café &lt;/script&gt; "quotes" $HOME \\ back'
    site.routes["/"] = page(title=title)
    _code, out, _ = fetch(site.url("/"), "--json")
    assert json.loads(out)["title"] == 'Café </script> "quotes" $HOME \\ back'


def test_an_html_page_with_no_title_has_a_null_title_as_page_text_does(fetch, site):
    from tests.site import Answer

    site.routes["/"] = Answer(200, b"<html><body><p>No title here.</p></body></html>")
    code, out, _ = fetch(site.url("/"), "--json")
    assert (code, json.loads(out)["title"]) == (0, None)
