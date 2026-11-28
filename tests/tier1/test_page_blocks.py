"""page-text: a page read into ordered, typed blocks (PLAN.md, "page-text")."""

import pytest

from webtools.htmlpage import read_page


def blocks(html):
    return [(b.kind, b.level, b.text) for b in read_page(html.encode("utf-8")).blocks]


def test_headings_keep_their_level_and_paragraphs_their_order():
    html = "<h1>Top</h1><p>One.</p><h2>Middle</h2><p>Two.</p><h3>Low</h3><p>Three.</p>"
    assert blocks(html) == [
        ("heading", 1, "Top"),
        ("paragraph", None, "One."),
        ("heading", 2, "Middle"),
        ("paragraph", None, "Two."),
        ("heading", 3, "Low"),
        ("paragraph", None, "Three."),
    ]


def test_a_list_keeps_its_items_in_order():
    html = "<ol><li>First</li><li>Second</li><li>Third</li></ol>"
    assert blocks(html) == [
        ("list item", None, "First"),
        ("list item", None, "Second"),
        ("list item", None, "Third"),
    ]


def test_list_items_left_unclosed_are_still_separate():
    assert blocks("<ul><li>a<li>b</ul>") == [("list item", None, "a"), ("list item", None, "b")]


def test_paragraphs_left_unclosed_are_still_separate():
    assert blocks("<p>One<p>Two") == [("paragraph", None, "One"), ("paragraph", None, "Two")]


def test_a_block_quote_is_a_quote_even_with_paragraphs_inside():
    html = "<blockquote><p>Said once.</p><p>Said twice.</p></blockquote>"
    assert blocks(html) == [("quote", None, "Said once."), ("quote", None, "Said twice.")]


def test_text_loose_in_a_div_is_a_paragraph_of_its_own():
    html = "<div>Loose words<div>Inner words</div>after</div>"
    assert blocks(html) == [
        ("paragraph", None, "Loose words"),
        ("paragraph", None, "Inner words"),
        ("paragraph", None, "after"),
    ]


def test_inline_markup_does_not_split_a_paragraph_and_spaces_are_tidied():
    html = (
        "<p>A <em>very</em>\n   <strong>bold</strong> <a href='/x'>link</a><br>here &amp; now.</p>"
    )
    assert blocks(html) == [("paragraph", None, "A very bold link here & now.")]


@pytest.mark.parametrize(
    "tag",
    [
        "script",
        "style",
        "noscript",
        "template",
        "nav",
        "aside",
        "form",
        "button",
        "iframe",
        "select",
    ],
)
def test_what_is_not_reading_matter_is_left_out(tag):
    html = f"<p>Kept.</p><{tag}><p>Dropped {tag}.</p></{tag}><p>Also kept.</p>"
    assert blocks(html) == [("paragraph", None, "Kept."), ("paragraph", None, "Also kept.")]


def test_an_svg_is_left_out():
    assert blocks("<p>Kept.</p><svg><text>Dropped</text></svg>") == [("paragraph", None, "Kept.")]


@pytest.mark.parametrize("tag", ["header", "footer"])
def test_a_page_header_or_footer_is_left_out(tag):
    html = f"<{tag}><p>Site {tag}.</p></{tag}><p>Body.</p>"
    assert blocks(html) == [("paragraph", None, "Body.")]


def test_a_header_inside_the_article_is_kept_for_its_headline():
    html = "<article><header><h1>Headline</h1></header><p>Body.</p><footer>Tags</footer></article>"
    assert blocks(html) == [
        ("heading", 1, "Headline"),
        ("paragraph", None, "Body."),
        ("paragraph", None, "Tags"),
    ]


def test_anything_hidden_is_left_out():
    html = "<p hidden>Hidden.</p><div aria-hidden='true'><p>Also hidden.</p></div><p>Seen.</p>"
    assert blocks(html) == [("paragraph", None, "Seen.")]


def test_the_head_gives_no_blocks():
    html = (
        "<html><head><title>T</title><meta name=x content=y></head><body><p>Body.</p></body></html>"
    )
    assert blocks(html) == [("paragraph", None, "Body.")]


def test_a_void_element_does_not_swallow_what_follows():
    html = "<p>Before<img src=a.png>after</p><hr><p>Next</p>"
    assert blocks(html) == [("paragraph", None, "Beforeafter"), ("paragraph", None, "Next")]


def test_an_end_tag_with_no_start_is_ignored():
    assert blocks("<p>One</span></div>Two</p>") == [("paragraph", None, "OneTwo")]


def test_non_ascii_and_markup_like_text_comes_through_as_data():
    html = '<p>Café &lt;/script&gt; "q" $HOME \\ 日本</p>'
    assert blocks(html) == [("paragraph", None, 'Café </script> "q" $HOME \\ 日本')]


def test_a_list_item_outside_any_list_is_still_a_list_item():
    assert blocks("<li>alone</li><p>after</p>") == [
        ("list item", None, "alone"),
        ("paragraph", None, "after"),
    ]


def test_an_unclosed_list_item_with_markup_still_open_is_closed_by_the_next():
    # Were the hidden item not closed, the next would be inside it, and hidden too.
    assert blocks("<ul><li hidden><b>secret<li>shown</ul>") == [("list item", None, "shown")]


def test_an_unclosed_paragraph_is_closed_by_the_next_block():
    assert blocks("<p hidden>secret<p>shown") == [("paragraph", None, "shown")]
