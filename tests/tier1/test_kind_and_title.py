"""The kind of a body, its character set and its title (shared by fetch-page and page-text)."""

import pytest

from webtools.htmlpage import decode, kind_of, read_page


@pytest.mark.parametrize(
    "content_type, first_bytes, expected",
    [
        ("application/pdf", b"anything", "pdf"),
        ("application/octet-stream", b"%PDF-1.7\n", "pdf"),
        ("", b"%PDF-1.4", "pdf"),
        ("text/html", b"%PDF-1.4", "pdf"),
        ("text/html; charset=utf-8", b"<p>hi", "html"),
        ("application/xhtml+xml", b"<?xml", "html"),
        ("", b"  \n<!DOCTYPE html><html>", "html"),
        ("", b"\xef\xbb\xbf<html lang=en>", "html"),
        ("text/plain", b"just words", "other"),
        ("image/png", b"\x89PNG", "other"),
        ("", b"", "other"),
    ],
)
def test_the_kind_is_told_by_the_type_or_the_first_bytes(content_type, first_bytes, expected):
    assert kind_of(content_type, first_bytes) == expected


def test_the_character_set_in_the_content_type_wins():
    assert decode(b"Caf\xe9", "text/html; charset=ISO-8859-1") == "Café"


def test_the_character_set_in_a_meta_tag_is_read():
    body = b'<html><head><meta charset="iso-8859-1"></head><body>Caf\xe9</body></html>'
    assert "Café" in decode(body)


def test_a_meta_http_equiv_character_set_is_read():
    body = b'<meta http-equiv="Content-Type" content="text/html; charset=windows-1252">\x93hi\x94'
    assert "“hi”" in decode(body)


def test_bytes_that_are_not_utf8_become_replacement_characters():
    assert decode(b"bad \xff byte") == "bad � byte"


def test_an_unknown_character_set_falls_back_to_utf8():
    assert decode("é".encode(), "text/html; charset=no-such-set") == "é"


def test_a_utf8_byte_order_mark_is_dropped():
    assert decode(b"\xef\xbb\xbfhi") == "hi"


def test_a_utf16_page_with_its_byte_order_mark_is_read():
    assert decode("﻿<p>hi</p>".encode("utf-16-le")) == "<p>hi</p>"


def test_the_title_comes_from_the_title_tag_with_entities_and_spaces_tidied():
    page = read_page(b"<html><head><title>\n  Tea &amp;\n biscuits </title></head></html>")
    assert page.title == "Tea & biscuits"


def test_the_title_falls_back_to_og_title_when_the_title_tag_is_empty():
    body = b'<head><title> </title><meta property="og:title" content="The Open Graph one"></head>'
    assert read_page(body).title == "The Open Graph one"


def test_the_title_falls_back_to_the_first_h1_when_both_are_missing():
    body = b"<body><h1>First <em>heading</em></h1><h1>Second</h1></body>"
    assert read_page(body).title == "First heading"


def test_a_page_with_no_title_anywhere_has_an_empty_title():
    assert read_page(b"<p>no title here</p>").title == ""


def test_an_svg_title_is_not_the_page_title():
    body = b"<body><svg><title>icon</title></svg><h1>Real</h1></body>"
    assert read_page(body).title == "Real"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "first_bytes",
    [b"<!DOCTYPE html><html>", b"\r\n <html>", b"<?xml version='1.0'?><html>", b"<!-- a --><p>"],
)
def test_a_page_that_the_site_calls_a_pdf_is_a_page(first_bytes):
    assert kind_of("application/pdf", first_bytes) == "html"


def test_a_pdf_with_something_before_its_mark_is_still_a_pdf():
    assert kind_of("application/pdf", b"<junk>\n%PDF-1.4") == "pdf"
