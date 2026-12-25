"""fetch-page and save-page: headers a server writes badly, and a page cut short by --max-bytes."""

import json

import pytest

from tests.site import Answer, page
from webtools import fetch_page

DOTTED = {"Last-Modified": "Fri, 25 Dec 2026 1.2.3.4 GMT"}


def test_a_malformed_last_modified_is_empty_and_the_page_is_still_ok(fetch, site):
    site.routes["/p"] = page(headers=DOTTED)
    code, out, err = fetch(site.url("/p"), "--json")
    facts = json.loads(out)
    assert (code, err) == (0, "")
    assert (facts["verdict"], facts["last_modified"]) == ("ok", None)


def test_save_page_keeps_a_page_with_a_malformed_last_modified(save, site, folders):
    sources, text = folders
    site.routes["/p"] = page(text="words " * 150, headers=DOTTED)
    code, _out, _err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert code == 0
    assert (sources / "p.html").read_bytes() == site.routes["/p"].body


@pytest.mark.parametrize(("header", "field"), [("ETag", "etag"), ("Content-Type", "content_type")])
def test_a_header_folded_over_two_lines_is_one_line_of_the_report(fetch, site, header, field):
    site.routes["/p"] = Answer(200, b"<p>words</p>", {header: '"a"\r\n verdict: refused'})
    _, out, _ = fetch(site.url("/p"))
    assert f'{field}: "a" verdict: refused' in out.splitlines()
    assert len(out.splitlines()) == len(fetch_page.FIELDS)


@pytest.mark.parametrize(
    "head", [b'<div class="g-recaptcha">', b'<input type="password">', b"<p>captcha</p>"]
)
def test_a_large_page_cut_short_is_not_judged_as_a_small_one(fetch, site, tmp_path, head):
    body = b"<html><body>" + head + b"x" * 200_000 + b"<article>words</article></body></html>"
    site.routes["/p"] = Answer(200, body)
    assert fetch(site.url("/p"))[0] == 0
    target = tmp_path / "p.html"
    code, out, _ = fetch(site.url("/p"), "--max-bytes", "20000", "--save", str(target), "--json")
    facts = json.loads(out)
    assert (code, facts["verdict"], facts["truncated"]) == (8, "ok", True)
    assert not target.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_small_bot_check_cut_short_is_still_refused(fetch, site):
    body = b'<html><body><div class="g-recaptcha"></div>' + b"x" * 3000 + b"</body></html>"
    site.routes["/p"] = Answer(200, body)
    code, out, _ = fetch(site.url("/p"), "--max-bytes", "2000", "--json")
    facts = json.loads(out)
    assert (code, facts["refused_by"], facts["truncated"]) == (3, "challenge markup", True)


@pytest.mark.parametrize("head", [b'<input type="password">', b"<p>captcha</p>"])
def test_a_small_page_cut_short_before_its_article_is_not_refused(fetch, site, head):
    body = b"<html><body>" + head + b"x" * 3000 + b"<article>words</article></body></html>"
    site.routes["/p"] = Answer(200, body)
    code, out, _ = fetch(site.url("/p"), "--max-bytes", "2000", "--json")
    assert (code, json.loads(out)["truncated"]) == (0, True)
