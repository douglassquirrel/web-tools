"""save-page: an answer called a web page that is none is not kept, and a doubt is said."""

import pytest

from tests.site import Answer, page, raw_server

WORDS = b"word " * 150


def run_one(save, address, folders):
    sources, text = folders
    return save(address, "--name", "src", "--into", sources, "--text-into", text)


def kept(folders):
    return sorted(p.name for p in folders[0].rglob("*") if p.is_file())


@pytest.mark.parametrize(
    "body, seems",
    [
        (b"\x89PNG\r\n\x1a\n" + WORDS, "an image"),
        (b"PK\x03\x04" + WORDS, "a zip file (an epub, or a Word file, perhaps)"),
        (b"\x1f\x8b\x08" + WORDS, "packed (gzip)"),
        (b"RIFF\x00\x01" + WORDS, "binary data"),
        (WORDS, "plain text"),
        (b" \r\n ", "empty"),
    ],
)
def test_an_answer_called_html_that_is_none_is_not_saved(save, site, folders, body, seems):
    site.routes["/p"] = Answer(200, body)
    code, out, err = run_one(save, site.url("/p"), folders)
    assert (code, out) == (6, "")
    assert err == (
        "save-page: not saved src: the site calls it a web page (content type text/html; "
        f"charset=utf-8), but it seems to be {seems}.\n"
    )
    assert kept(folders) == []


def test_a_page_that_ended_early_is_not_saved(save, site, folders):
    site.routes["/p"] = Answer(200, b"<article><p>" + WORDS, promised=80_000)
    code, out, err = run_one(save, site.url("/p"), folders)
    assert (code, out) == (6, "")
    assert "could not tell (the connection ended after 762 of 80000 bytes)" in err
    assert kept(folders) == []


@pytest.mark.parametrize("charset", ["utf-16-le", "utf-16-be"])
def test_a_page_in_utf_16_told_only_by_the_site_is_saved(save, site, folders, charset):
    body = ("<html><body><p>" + "words " * 150 + "</p></body></html>").encode(charset)
    site.routes["/p"] = Answer(200, body, {"Content-Type": f"text/html; charset={charset}"})
    code, _, err = run_one(save, site.url("/p"), folders)
    assert (code, err) == (0, "")
    assert kept(folders) == ["src.html", "src.html.txt"]


def test_a_page_that_begins_with_many_empty_lines_is_saved(save, site, folders):
    site.routes["/p"] = Answer(200, b"\r\n" * 5000 + b"<html><body><p>" + WORDS + b"</p>")
    code, _, err = run_one(save, site.url("/p"), folders)
    assert (code, err) == (0, "")


def test_a_page_whose_end_is_not_known_is_saved_and_its_line_says_so(save, folders):
    stop, address = raw_server(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n<article><p>"
        + WORDS
        + b"</p></article>"
    )
    try:
        code, out, err = run_one(save, address, folders)
    finally:
        stop()
    assert (code, err) == (0, "")
    assert out.endswith(
        "(article, 150 words); the site did not say how long the page is, "
        "so whether all of it came is not known\n"
    )


def test_a_pdf_whose_end_is_not_known_is_saved_and_its_line_says_so(save, folders):
    stop, address = raw_server(b"HTTP/1.1 200 OK\r\nContent-Type: application/pdf\r\n\r\n%PDF-1.4")
    try:
        code, out, _ = run_one(save, address, folders)
    finally:
        stop()
    assert code == 0
    assert "whether all of it came is not known" in out


def test_an_ordinary_page_is_saved_with_nothing_more_said(save, site, folders):
    site.routes["/p"] = page(text="words " * 150)
    code, out, _ = run_one(save, site.url("/p"), folders)
    assert (code, out.endswith("(article, 150 words)\n")) == (0, True)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_page_with_a_stray_null_character_is_saved(save, site, folders):
    site.routes["/p"] = Answer(200, b"<html><body><p>one\0two " + WORDS + b"</p></body></html>")
    code, _, err = run_one(save, site.url("/p"), folders)
    assert (code, err) == (0, "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_page_that_wrongly_says_it_is_in_utf_16_is_saved(save, site, folders):
    body = b'<html><head><meta charset="utf-16"></head><body><p>' + WORDS + b"</p></body></html>"
    site.routes["/p"] = Answer(200, body, {"Content-Type": "text/html"})
    code, _, err = run_one(save, site.url("/p"), folders)
    assert (code, err) == (0, "")
