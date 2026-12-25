"""htmlpage: pages written so oddly that Python's own reader, or a codec, gives up on them."""

import pytest

from webtools import htmlpage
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


def test_an_endif_outside_a_comment_loses_none_of_the_text_after_it():
    body = (
        b"<html><head><title>T</title></head><body><!--[if !IE]><!--><p>one</p><![endif]-->"
        b"<p>two</p><p>three</p><!--[if IE]><p>ie</p><![endif]--><p>four</p></body></html>"
    )
    assert words(read_page(body)) == "one two three four"


def test_an_endif_in_the_head_loses_neither_the_title_nor_the_text():
    body = (
        b'<html><head><!--[if !IE]><!--><link rel="stylesheet" href="a.css"><![endif]-->'
        b"<title>Real title</title></head><body><h1>Head</h1><p>story</p>"
        b"<!--[if IE]>x<![endif]--><p>end</p></body></html>"
    )
    page = read_page(body)
    assert (page.title, words(page)) == ("Real title", "Head story end")


def test_a_last_endif_is_not_given_as_text():
    assert words(read_page(b"<html><p>one</p><![endif]--><p>two</p></html>")) == "one two"


def test_a_cdata_section_is_read_as_before():
    assert words(read_page(b"<html><p>one<![CDATA[ a > b ]]></p><p>two</p></html>")) == "one two"


@pytest.mark.parametrize("piece", ["<![", "<!", "<a ", "</", "<?", "<![CDATA[>"])
def test_markup_never_closed_is_not_looked_at_piece_by_piece(monkeypatch, piece):
    looked = []
    for name in (
        "parse_bogus_comment",
        "parse_marked_section",
        "parse_starttag",
        "parse_endtag",
        "parse_pi",
    ):
        real = getattr(htmlpage._Reader, name)

        def counted(self, i, *rest, real=real):
            looked.append(i)
            return real(self, i, *rest)

        monkeypatch.setattr(htmlpage._Reader, name, counted)
    page = read_page(b"<html><p>words</p>" + piece.encode() * 2000)
    assert words(page) == ("words " + piece * 2000).strip()  # kept as text, as it was
    assert len(looked) < 20


@pytest.mark.parametrize("tail", ["a < b", "1 < 2 < 3"])
def test_a_less_than_sign_at_the_end_is_text(tail):
    assert words(read_page(b"<html><p>words</p>" + tail.encode())) == f"words {tail}"


def test_comments_never_closed_are_not_looked_at_piece_by_piece(monkeypatch):
    looked = []
    real = htmlpage._Reader.parse_comment

    def parse_comment(self, i, *rest):
        looked.append(i)
        return real(self, i, *rest)

    monkeypatch.setattr(htmlpage._Reader, "parse_comment", parse_comment)
    page = read_page(b"<html><p>words</p>" + b"<!-- x > " * 2000)
    assert words(page).startswith("words")
    assert len(looked) < 20


@pytest.mark.parametrize(
    "body",
    [
        b"<title>The &amp; title</title><p>one</p><p>two</p>",
        b"<!DOCTYPE html><html><TITLE lang=en>The &amp;\n title</TITLE>\n<p>one</p><p>two</p></html>",
        b"<html><body><title>The & title</title>one<p>two</p></body></html>",
    ],
)
def test_a_title_outside_a_head_is_not_given_as_text_too(body):
    page = read_page(body)
    assert (page.title, words(page)) == ("The & title", "one two")


@pytest.mark.parametrize(
    "start",
    [
        "<title>Never closed",
        "<title>Never closed <a href=x>link</a><br>",
        "<title>How the <p> tag works</title>",
        "<title>Never closed<p>before</p><svg><title>icon</title></svg>",
        "<title>Never closed<i>x</i> before <svg><title>icon</title></svg>",
        "<title>a<b</title>",
        "<title>News <Example</title>",
        "<title>What is <?php</title>",
        "<title>Foo <!DOCTYPE</title>",
        "<title>Using <!-- in HTML</title>",
        "<title>Using the <title> tag</title>",
        "<head><title>Proof that a<b</title></head>",
        "<head><title>The <title> tag</title></head>",
        "<head><title>The <form> element</title></head>",
        "<p>before<title>A title</title>",
    ],
)
def test_no_title_however_odd_takes_the_text_after_it(start):
    page = read_page(f"<html>{start}<p>one</p><p>two</p></html>".encode())
    assert "one" in words(page) and "two" in words(page)


@pytest.mark.parametrize("tag", ["book", "h1", "p", "a"])
def test_a_title_inside_something_else_is_still_text(tag):
    body = f"<html><p>See</p><{tag}><title>War and Peace</title></{tag}><p>one</p></html>".encode()
    assert words(read_page(body)) == "See War and Peace one"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("label", ["utf-16", "UTF-16LE", "utf-32"])
def test_a_meta_tag_that_can_be_read_is_not_in_the_wide_set_it_names(label):
    body = f'<meta charset="{label}"><p>café</p>'.encode()
    assert decode(body).endswith("<p>café</p>")
