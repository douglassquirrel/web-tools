"""htmlpage: pages written so oddly that Python's own reader, or a codec, gives up on them."""

import sys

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


@pytest.mark.parametrize(
    ("body", "title", "text"),
    [
        (b"<title>The title</title><p>one</p>", "The title", "one"),
        (b"<html><title>The title</title><p>one</p></html>", "The title", "one"),
        (b"<title>Never closed<p>one</p><p>two</p>", "Never closed", "one two"),
        (b"<title>Never closed</head><body>one</body>", "Never closed", "one"),
    ],
)
def test_a_title_outside_a_head_is_the_title_and_not_text(body, title, text):
    page = read_page(body)
    assert (page.title, words(page)) == (title, text)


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


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    ("body", "title", "text"),
    [
        (b"<title>How the <p> tag works</title><p>one</p>", "How the tag works", "one"),
        (
            b"<head><title>The <form> element</title></head><body><p>one</p></body>",
            "The element",
            "one",
        ),
        (b"<title>Never closed <a href=x>link</a> and <br> more", "", "Never closed link and more"),
        (b"<title>a <title>b <i>c</i>", "", "a b c"),
    ],
)
def test_a_title_ends_at_its_end_tag_or_loses_no_text(body, title, text):
    page = read_page(body)
    if sys.version_info >= (3, 13):  # later Pythons keep a tag's name in a title, as browsers do
        title = {"How the tag works": "How the <p> tag works"}.get(title, title)
        title = {"The element": "The <form> element"}.get(title, title)
    assert (page.title, words(page)) == (title, text)


def test_a_title_never_closed_in_an_svg_does_not_take_the_page():
    body = b"<body><p>one</p><svg><title>icon</svg><p>two</p></body>"
    assert words(read_page(body)) == "one two"


def test_a_title_tag_in_a_script_or_a_comment_changes_nothing():
    body = (
        b"<head><title>Real</title></head><body><p>one</p><script>var t = '<title><p>';</script>"
        b"<p>two</p><!-- <title> --><p>three</p></body>"
    )
    page = read_page(body)
    assert (page.title, words(page)) == ("Real", "one two three")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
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
    "later", [b"<svg><title>icon</title></svg>", b"<svg><title>icon</svg>", b"<title>again</title>"]
)
def test_a_title_never_closed_is_not_closed_by_a_later_ones_end(later):
    page = read_page(b"<html><title>Never closed<p>one</p><p>two</p>" + later + b"</html>")
    assert page.title == "Never closed"
    assert words(page).startswith("one two")
