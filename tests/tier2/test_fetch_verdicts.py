"""fetch-page: each verdict, its exit code and its message (PLAN.md, "fetch-page")."""

import json

import pytest

from tests.site import Answer, page


@pytest.mark.parametrize(
    "status, verdict, code, words",
    [
        (404, "broken", 4, "the page is not there (HTTP 404)"),
        (410, "broken", 4, "the page is not there (HTTP 410)"),
        (403, "refused", 3, "the site refused (HTTP 403)"),
        (401, "refused", 3, "the site refused (HTTP 401)"),
        (429, "later", 7, "tried later (HTTP 429)"),
        (503, "later", 7, "tried later (HTTP 503)"),
        (500, "could not tell", 6, "could not tell what came back: HTTP 500"),
    ],
)
def test_each_status_gives_its_verdict_exit_code_and_message(
    fetch, site, status, verdict, code, words
):
    site.routes["/p"] = page(status=status)
    got, out, err = fetch(site.url("/p"), "--json")
    assert got == code
    assert json.loads(out)["verdict"] == verdict
    assert err.startswith("fetch-page: ") and words in err


def test_a_200_whose_title_is_just_a_moment_is_refused(fetch, site):
    site.routes["/p"] = page(title="Just a moment…")
    code, out, err = fetch(site.url("/p"), "--json")
    result = json.loads(out)
    assert code == 3
    assert (result["verdict"], result["refused_by"], result["status"]) == ("refused", "title", 200)
    assert "the site refused (title)" in err


def test_a_cloudflare_challenge_header_is_refused(fetch, site):
    site.routes["/p"] = page(headers={"cf-mitigated": "challenge"})
    code, out, _ = fetch(site.url("/p"), "--json")
    assert (code, json.loads(out)["refused_by"]) == (3, "challenge header")


def test_a_pdf_served_as_application_pdf_is_ok_with_kind_pdf_and_no_title(fetch, site):
    site.routes["/r.pdf"] = Answer(200, b"%PDF-1.7\nfake pdf", {"Content-Type": "application/pdf"})
    code, out, _ = fetch(site.url("/r.pdf"), "--json")
    result = json.loads(out)
    assert code == 0
    assert (result["kind"], result["title"], result["size"]) == ("pdf", None, 17)


def test_a_pdf_served_as_octet_stream_is_told_by_its_first_bytes(fetch, site):
    site.routes["/r"] = Answer(200, b"%PDF-1.4\nfake", {"Content-Type": "application/octet-stream"})
    code, out, _ = fetch(site.url("/r"), "--json")
    assert (code, json.loads(out)["kind"]) == (0, "pdf")


def test_a_body_that_is_neither_is_other(fetch, site):
    site.routes["/t"] = Answer(200, b"just words", {"Content-Type": "text/plain"})
    code, out, _ = fetch(site.url("/t"), "--json")
    assert (code, json.loads(out)["kind"]) == (0, "other")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_words_after_a_title_never_closed_are_not_taken_for_a_bot_checks_title(fetch, site):
    body = b"<html><title>Harbour news <br>The council reported on the security check at the port.</html>"
    site.routes["/p"] = Answer(200, body)
    assert fetch(site.url("/p"))[0] == 0
