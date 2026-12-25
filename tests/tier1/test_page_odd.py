"""htmlpage: pages written so oddly that Python's own reader, or a codec, gives up on them."""

import pytest

from webtools.htmlpage import decode, read_page


def words(page):
    return " ".join(block.text for block in page.blocks)


@pytest.mark.parametrize("section", ["<![ if IE]>", "<![foo[x]]>", "<![ CDATA[x]]>", "<![1]>"])
def test_a_malformed_section_is_passed_over_and_the_page_read(section):
    body = f"<html><head><title>T</title></head><p>one{section}</p><p>two</p></html>".encode()
    page = read_page(body)
    assert page.title == "T"
    assert words(page) == "one two"


def test_a_malformed_section_never_closed_ends_quietly():
    assert read_page(b"<html><title>T</title><p>one</p><![ if IE").title == "T"


def test_a_well_formed_section_is_read_as_before():
    body = b"<html><p>one</p><![if !IE]><p>two</p><![endif]></html>"
    assert words(read_page(body)) == "one two"


@pytest.mark.parametrize(
    "label", ["hex", "base64", "rot13", "zlib", "idna", "undefined", "punycode", "unicode_escape"]
)
def test_a_character_set_that_is_not_one_for_pages_is_as_if_unknown(label):
    body = "<p>café \\ud800</p>".encode()
    assert decode(body, f"text/html; charset={label}") == "<p>café \\ud800</p>"
    meta = f'<meta charset="{label}">'.encode() + body
    assert decode(meta).endswith("<p>café \\ud800</p>")


@pytest.mark.parametrize("label", ["utf-16", "utf-16-le", "shift_jis", "euc-kr", "koi8-r", "big5"])
def test_a_character_set_for_pages_is_still_used(label):
    text = "<p>plain words</p>"
    assert decode(text.encode(label), f"text/html; charset={label}") == text


def test_half_of_a_character_pair_becomes_the_mark_for_an_unreadable_one():
    text = decode(b"<p>x +2AA- y</p>", "text/html; charset=utf-7")
    assert text == "<p>x \ufffd y</p>"


def test_a_character_number_of_thousands_of_digits_is_the_mark_for_an_unreadable_one():
    body = b"<p>a&#" + b"9" * 5000 + b";b</p>"
    assert words(read_page(body)) == "a\ufffdb"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_endif_outside_a_comment_loses_none_of_the_text_after_it():
    body = (
        b"<html><head><title>T</title></head><body><!--[if !IE]><!--><p>one</p><![endif]-->"
        b"<p>two</p><p>three</p><!--[if IE]><p>ie</p><![endif]--><p>four</p></body></html>"
    )
    assert words(read_page(body)) == "one two three four"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_endif_in_the_head_loses_neither_the_title_nor_the_text():
    body = (
        b'<html><head><!--[if !IE]><!--><link rel="stylesheet" href="a.css"><![endif]-->'
        b"<title>Real title</title></head><body><h1>Head</h1><p>story</p>"
        b"<!--[if IE]>x<![endif]--><p>end</p></body></html>"
    )
    page = read_page(body)
    assert (page.title, words(page)) == ("Real title", "Head story end")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_last_endif_is_not_given_as_text():
    assert words(read_page(b"<html><p>one</p><![endif]--><p>two</p></html>")) == "one two"


def test_a_cdata_section_is_read_as_before():
    assert words(read_page(b"<html><p>one<![CDATA[ a > b ]]></p><p>two</p></html>")) == "one two"
