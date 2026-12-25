"""save-page: a PDF, an answer it cannot keep, and anything not ok (PLAN.md, "save-page")."""

import pytest

from tests.site import Answer, page
from webtools import fetch_page


def everything(sources):
    return sorted(str(p.relative_to(sources)) for p in sources.rglob("*"))


def run_one(save, site, folders, path, name="src"):
    sources, text = folders
    return save(site.url(path), "--name", name, "--into", sources, "--text-into", text)


def test_a_pdf_is_saved_as_name_pdf_with_its_text_left_to_sources_to_text(save, site, folders):
    sources, _ = folders
    site.routes["/r"] = Answer(200, b"%PDF-1.7\nfake", {"Content-Type": "application/octet-stream"})
    code, out, err = run_one(save, site, folders, "/r", "report")
    assert (code, err) == (0, "")
    assert (sources / "report.pdf").read_bytes() == b"%PDF-1.7\nfake"
    assert everything(sources) == ["report.pdf", "text"]
    assert (
        out
        == f"saved {sources / 'report.pdf'} (a PDF: no text file is written for it; make its text with a PDF tool)\n"
    )


def test_an_ok_answer_that_is_neither_html_nor_pdf_is_not_saved(save, site, folders):
    sources, _ = folders
    site.routes["/i"] = Answer(200, b"\x89PNG....", {"Content-Type": "image/png"})
    code, out, err = run_one(save, site, folders, "/i")
    assert (code, out) == (6, "")
    assert everything(sources) == ["text"]
    assert err == (
        "save-page: not saved src: the answer is neither a web page nor a PDF "
        "(content type image/png).\n"
    )


@pytest.mark.parametrize(
    "answer, code, words",
    [
        (page(status=403), 3, "refused (status)"),
        (page(title="Just a moment..."), 3, "refused (title)"),
        (page(status=404), 4, "broken (HTTP 404)"),
        (page(status=429), 7, "later (HTTP 429)"),
        (page(status=500), 6, "could not tell (HTTP 500)"),
    ],
)
def test_anything_but_ok_saves_nothing_and_says_what_came_back(
    save, site, folders, answer, code, words
):
    sources, _ = folders
    site.routes["/p"] = answer
    got, out, err = run_one(save, site, folders, "/p")
    assert (got, out) == (code, "")
    assert everything(sources) == ["text"]
    assert err.startswith(f"save-page: not saved src: {words}")
    assert "browser" in err


def test_an_unreachable_site_saves_nothing(save, folders):
    from tests.site import closed_address

    sources, text = folders
    code, out, err = save(closed_address(), "--name", "x", "--into", sources, "--text-into", text)
    assert (code, out) == (5, "")
    assert "not saved x: unreachable (the connection to 127.0.0.1 was refused)" in err
    assert everything(sources) == ["text"]


def test_a_page_over_the_cap_saves_nothing(save, site, folders, monkeypatch):
    sources, _ = folders
    monkeypatch.setattr(fetch_page, "PAGE_CAP", 100)
    site.routes["/big"] = Answer(200, b"<p>" + b"x" * 200)
    code, _out, err = run_one(save, site, folders, "/big")
    assert code == 8
    assert "over the cap of 100 bytes" in err
    assert everything(sources) == ["text"]


def test_the_friendly_captcha_page_beyond_ai_met_saves_nothing(save, site, folders):
    from tests.tier1.test_fetch_classify import FRIENDLY

    sources, _ = folders
    site.routes["/v"] = Answer(200, FRIENDLY)
    code, out, err = run_one(save, site, folders, "/v")
    assert (code, out) == (3, "")
    assert err.startswith("save-page: not saved src: refused (title)")
    assert everything(sources) == ["text"]


def test_a_page_with_only_cloudflares_passive_script_is_saved(save, site, folders):
    from tests.tier1.test_fetch_classify import PASSIVE, page_with

    sources, _ = folders
    site.routes["/v"] = Answer(200, page_with(PASSIVE, b"<p>" + b"word " * 150 + b"</p>"))
    code, _, err = run_one(save, site, folders, "/v")
    assert (code, err) == (0, "")
    assert sorted(everything(sources)) == ["src.html", "text", "text/src.html.txt"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_page_called_a_pdf_is_saved_as_a_page(save, site, folders):
    sources, _ = folders
    body = b"<html><body><p>" + b"word " * 150 + b"</p></body></html>"
    site.routes["/r"] = Answer(200, body, {"Content-Type": "application/pdf"})
    code, _, err = run_one(save, site, folders, "/r")
    assert (code, err) == (0, "")
    assert everything(sources) == ["src.html", "text", "text/src.html.txt"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_bot_check_called_a_pdf_is_refused(save, site, folders):
    answer = page(title="Just a moment...", headers={"Content-Type": "application/pdf"})
    site.routes["/r"] = answer
    assert run_one(save, site, folders, "/r")[0] == 3
