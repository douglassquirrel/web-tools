"""fetch-page: last_modified in the report, from the server's Last-Modified (Settled 14)."""

import json

import pytest

from tests.site import Answer, closed_address, page, redirect

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

PICTURE = b"\xff\xd8\xff\xe0 an invented picture \x00\r\n\xff\xd9"
CHANGED = "Fri, 25 Dec 2026 14:05:09 GMT"


def picture(headers=None):
    return Answer(200, PICTURE, dict({"Content-Type": "image/jpeg"}, **(headers or {})))


@waiting
def test_a_pictures_time_is_reported_in_utc_after_fetched_at(fetch, site):
    site.routes["/camera.jpg"] = picture({"Last-Modified": CHANGED})
    code, out, err = fetch(site.url("/camera.jpg"))
    lines = out.splitlines()
    assert (code, err) == (0, "")
    where = lines.index("last_modified: 2026-12-25T14:05:09Z")
    assert lines[where - 1] == "fetched_at: 2026-01-02T03:04:05Z"


@waiting
def test_json_gives_the_same_time(fetch, site):
    site.routes["/camera.jpg"] = picture({"Last-Modified": CHANGED})
    _, out, _ = fetch(site.url("/camera.jpg"), "--json")
    assert json.loads(out)["last_modified"] == "2026-12-25T14:05:09Z"


@waiting
@pytest.mark.parametrize("headers", [{}, {"Last-Modified": "a while ago"}])
def test_none_or_nonsense_is_empty_and_the_verdict_is_unchanged(fetch, site, headers):
    site.routes["/camera.jpg"] = picture(headers)
    code, out, err = fetch(site.url("/camera.jpg"))
    assert (code, err) == (0, "")
    assert "verdict: ok" in out.splitlines()
    assert "last_modified: " in out.splitlines()
    _, out, _ = fetch(site.url("/camera.jpg"), "--json")
    assert json.loads(out)["last_modified"] is None


@waiting
def test_the_time_is_the_last_answers_not_a_redirects(fetch, site):
    moved = redirect("/camera.jpg")
    moved.headers["Last-Modified"] = "Thu, 01 Jan 2026 00:00:00 GMT"
    site.routes["/old.jpg"] = moved
    site.routes["/camera.jpg"] = picture({"Last-Modified": CHANGED})
    _, out, _ = fetch(site.url("/old.jpg"), "--json")
    assert json.loads(out)["last_modified"] == "2026-12-25T14:05:09Z"


@waiting
def test_no_answer_gives_no_time(fetch):
    code, out, _ = fetch(closed_address(), "--json")
    assert code == 5
    assert json.loads(out)["last_modified"] is None


@waiting
def test_the_saved_bytes_are_the_pictures_own(fetch, site, tmp_path):
    site.routes["/camera.jpg"] = picture({"Last-Modified": CHANGED})
    target = tmp_path / "camera.jpg"
    code, out, _ = fetch(site.url("/camera.jpg"), "--save", str(target))
    assert code == 0
    assert "last_modified: 2026-12-25T14:05:09Z" in out.splitlines()
    assert target.read_bytes() == PICTURE


@waiting
def test_a_refusal_with_a_time_is_still_a_refusal(fetch, site):
    site.routes["/p"] = page(title="Just a moment...", headers={"Last-Modified": CHANGED})
    code, out, _ = fetch(site.url("/p"), "--json")
    facts = json.loads(out)
    assert (code, facts["verdict"], facts["refused_by"]) == (3, "refused", "title")
    assert facts["last_modified"] == "2026-12-25T14:05:09Z"
