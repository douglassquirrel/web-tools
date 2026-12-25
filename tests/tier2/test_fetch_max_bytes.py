"""fetch-page --max-bytes: a limit of the caller's own for one call (Settled 15)."""

import json

import pytest

from tests.site import Answer

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

LISTING = b'{"items": "' + b"x" * 3_000_000 + b'"}'
JSON_TYPE = {"Content-Type": "application/json"}


@waiting
def test_a_larger_limit_lets_a_large_answer_be_saved_whole(fetch, site, tmp_path):
    site.routes["/list"] = Answer(200, LISTING, JSON_TYPE)
    target = tmp_path / "list.json"
    code, out, err = fetch(
        site.url("/list"), "--max-bytes", "5000000", "--save", str(target), "--json"
    )
    assert (code, err, json.loads(out)["truncated"]) == (0, "", False)
    assert target.read_bytes() == LISTING


@waiting
def test_over_the_given_limit_nothing_is_saved(fetch, site, tmp_path):
    site.routes["/list"] = Answer(200, LISTING, JSON_TYPE)
    target = tmp_path / "list.json"
    code, out, err = fetch(
        site.url("/list"), "--max-bytes", "2500000", "--save", str(target), "--json"
    )
    facts = json.loads(out)
    assert (code, facts["truncated"], facts["size"]) == (8, True, 2_500_000)
    assert "over the cap of 2500000 bytes" in err
    assert not target.exists()


def test_without_it_the_same_answer_is_over_the_usual_limit(fetch, site, tmp_path):
    site.routes["/list"] = Answer(200, LISTING, JSON_TYPE)
    target = tmp_path / "list.json"
    code, _out, _err = fetch(site.url("/list"), "--save", str(target))
    assert code == 8
    assert not target.exists()


@waiting
@pytest.mark.parametrize("body", [b"%PDF-1.4" + b"0" * 1492, b"<p>" + b"x" * 1497])
def test_a_smaller_limit_holds_for_a_pdf_and_a_page_alike(fetch, site, body):
    site.routes["/r"] = Answer(200, body, {"Content-Type": "application/octet-stream"})
    _, out, _ = fetch(site.url("/r"), "--max-bytes", "10", "--json")
    facts = json.loads(out)
    assert (facts["truncated"], facts["size"]) == (True, 10)


@waiting
def test_an_enormous_limit_takes_no_more_room_than_the_page(fetch, site):
    site.routes["/r"] = Answer(200, b"<p>short</p>")
    code, out, _ = fetch(site.url("/r"), "--max-bytes", "9" * 30, "--json")
    facts = json.loads(out)
    assert (code, facts["truncated"], facts["size"]) == (0, False, 12)


@waiting
@pytest.mark.parametrize("text", ["0", "-5", "2.5", "2MB", "", "1_000", "\u0663"])
def test_a_limit_that_is_not_a_whole_number_above_0_is_refused(fetch, site, text):
    code, out, err = fetch(site.url("/"), "--max-bytes", text)
    assert (code, out) == (2, "")
    assert "--max-bytes" in err and "whole number" in err
    assert site.requests == []
