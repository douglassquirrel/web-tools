"""fetch-page: etag, and asking for a page only if it has changed (Settled 15)."""

import json

import pytest

from tests.site import Answer, page, redirect

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

ETAG = 'W/"abc-123"'
CHANGED = "Fri, 25 Dec 2026 14:05:09 GMT"


def received(site, name):
    return [
        {key.lower(): value for key, value in request["headers"].items()}.get(name)
        for request in site.requests
    ]


@waiting
def test_the_etag_is_reported_as_given_after_last_modified(fetch, site):
    site.routes["/feed"] = page(headers={"ETag": ETAG, "Last-Modified": CHANGED})
    _, out, _ = fetch(site.url("/feed"))
    lines = out.splitlines()
    where = lines.index(f"etag: {ETAG}")
    assert lines[where - 1] == "last_modified: 2026-12-25T14:05:09Z"
    _, out, _ = fetch(site.url("/feed"), "--json")
    assert json.loads(out)["etag"] == ETAG


@waiting
@pytest.mark.parametrize("headers", [{}, {"ETag": ""}])
def test_no_etag_is_null(fetch, site, headers):
    site.routes["/feed"] = page(headers=headers)
    _, out, _ = fetch(site.url("/feed"), "--json")
    assert json.loads(out)["etag"] is None


@waiting
def test_a_304_to_an_etag_is_not_changed_with_its_own_exit_code(fetch, site):
    site.routes["/feed"] = Answer(304, b"", {"ETag": ETAG})
    code, out, err = fetch(site.url("/feed"), "--if-none-match", ETAG, "--json")
    facts = json.loads(out)
    assert (code, facts["verdict"], facts["status"]) == (10, "not changed", 304)
    assert (facts["refused_by"], facts["etag"]) == (None, ETAG)
    assert received(site, "if-none-match") == [ETAG]
    assert err == "fetch-page: the site says the page has not changed (HTTP 304).\n"


@waiting
def test_a_304_to_a_time_is_not_changed_and_the_time_is_sent_as_http_writes_it(fetch, site):
    site.routes["/feed"] = Answer(304)
    code, out, _ = fetch(site.url("/feed"), "--if-modified-since", "2026-12-25T14:05:09Z")
    assert code == 10
    assert "verdict: not changed" in out.splitlines()
    assert received(site, "if-modified-since") == [CHANGED]
    assert received(site, "if-none-match") == [None]


@waiting
def test_nothing_is_saved_for_a_page_not_changed(fetch, site, tmp_path):
    site.routes["/feed"] = Answer(304)
    target = tmp_path / "feed.xml"
    code, out, err = fetch(
        site.url("/feed"), "--if-none-match", ETAG, "--save", str(target), "--json"
    )
    assert (code, json.loads(out)["saved"]) == (10, None)
    assert "Nothing was saved" in err
    assert list(tmp_path.iterdir()) == []


@waiting
def test_a_changed_page_is_ok_and_saved_as_ever(fetch, site, tmp_path):
    site.routes["/feed"] = page(headers={"ETag": '"new"'})
    target = tmp_path / "feed.html"
    code, out, err = fetch(
        site.url("/feed"), "--if-none-match", ETAG, "--save", str(target), "--json"
    )
    assert (code, err, json.loads(out)["etag"]) == (0, "", '"new"')
    assert target.read_bytes() == site.routes["/feed"].body


@waiting
def test_both_are_sent_through_a_redirect(fetch, site):
    site.routes["/old"] = redirect("/feed")
    site.routes["/feed"] = Answer(304)
    code, _out, _err = fetch(
        site.url("/old"), "--if-none-match", ETAG, "--if-modified-since", "2026-12-25T14:05:09Z"
    )
    assert code == 10
    assert received(site, "if-none-match") == [ETAG, ETAG]
    assert received(site, "if-modified-since") == [CHANGED, CHANGED]


def test_a_304_nobody_asked_for_is_still_could_not_tell(fetch, site):
    site.routes["/feed"] = Answer(304)
    code, out, _ = fetch(site.url("/feed"), "--json")
    assert (code, json.loads(out)["verdict"]) == (6, "could not tell")


def test_neither_header_is_sent_unless_asked_for(fetch, site):
    site.routes["/feed"] = page()
    fetch(site.url("/feed"))
    assert received(site, "if-none-match") == [None]
    assert received(site, "if-modified-since") == [None]


@waiting
@pytest.mark.parametrize(
    ("flag", "text", "why"),
    [
        ("--if-none-match", "", "is empty"),
        ("--if-none-match", '"a"\r\nX-Other: 1', "control character"),
        ("--if-none-match", '"\u2603"', "cannot be sent"),
        ("--if-modified-since", "", "2026-12-25T14:05:09Z"),
        ("--if-modified-since", "yesterday", "2026-12-25T14:05:09Z"),
        ("--if-modified-since", "2026-02-31T00:00:00Z", "2026-12-25T14:05:09Z"),
        ("--if-modified-since", "2026-12-25T14:05:09", "2026-12-25T14:05:09Z"),
    ],
)
def test_what_cannot_be_sent_is_refused_before_any_request(fetch, site, flag, text, why):
    code, out, err = fetch(site.url("/"), flag, text)
    assert (code, out) == (2, "")
    assert flag in err and why in err
    assert site.requests == []


@waiting
def test_dry_run_shows_what_would_be_sent(fetch):
    asked = ("--if-none-match", ETAG, "--if-modified-since", "2026-12-25T14:05:09Z", "--dry-run")
    code, out, _ = fetch("https://feeds.example.test/", *asked)
    assert code == 0
    assert f"would send If-None-Match: {ETAG}" in out.splitlines()
    assert f"would send If-Modified-Since: {CHANGED}" in out.splitlines()
    _, out, _ = fetch("https://feeds.example.test/", *asked, "--json")
    would = json.loads(out)
    assert would["would_send_if_none_match"] == ETAG
    assert would["would_send_if_modified_since"] == CHANGED


@waiting
def test_help_names_the_verdict_and_its_exit_code(fetch):
    _, out, _ = fetch("--help")
    assert "  not changed " in out
    assert "  10 " in out
