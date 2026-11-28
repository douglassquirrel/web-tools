"""page-text: links, the author, and the page's own address (PLAN.md, "page-text")."""

from webtools.htmlpage import read_page


def page_of(html):
    return read_page(html.encode("utf-8"))


def test_a_link_in_a_paragraph_keeps_its_text_and_address():
    page = page_of(
        "<p>See <a href='https://a.example.test/r'>the report</a> and <a href=/b>this</a>.</p>"
    )
    [block] = page.blocks
    assert block.text == "See the report and this."
    assert block.links == [
        {"text": "the report", "href": "https://a.example.test/r"},
        {"text": "this", "href": "/b"},
    ]


def test_a_link_with_no_text_is_not_listed():
    [block] = page_of("<p>Icon <a href='/x'><img src=x.png></a> here</p>").blocks
    assert block.links == []


def test_a_link_without_an_address_keeps_an_empty_one():
    [block] = page_of("<p><a name=top>Top</a></p>").blocks
    assert block.links == [{"text": "Top", "href": ""}]


def test_a_link_that_wraps_two_blocks_is_listed_in_each():
    blocks = page_of("<a href='/s'><h2>Head</h2><p>Teaser</p></a>").blocks
    assert [(b.text, b.links) for b in blocks] == [
        ("Head", [{"text": "Head", "href": "/s"}]),
        ("Teaser", [{"text": "Teaser", "href": "/s"}]),
    ]


def test_a_link_in_a_menu_is_left_out_with_the_menu():
    page = page_of("<nav><a href='/home'>Home</a></nav><p>Body</p>")
    assert [(b.text, b.links) for b in page.blocks] == [("Body", [])]


def test_the_author_meta_tag_is_read():
    assert page_of("<head><meta name='Author' content=' A. Writer '></head>").author == "A. Writer"


def test_no_author_meta_tag_gives_no_author():
    assert page_of("<head><meta name='description' content='x'></head>").author == ""


def test_the_canonical_link_and_og_url_are_read():
    page = page_of(
        "<head><link rel='alternate canonical' href=' https://site.example.test/a '>"
        "<meta property='og:url' content='https://site.example.test/og'></head>"
    )
    assert (page.canonical, page.og_url) == (
        "https://site.example.test/a",
        "https://site.example.test/og",
    )
