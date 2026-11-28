"""page-text: each block's bold runs, with where they start in its text (Settled 10)."""

import pytest

from webtools.htmlpage import read_page


def styled(html):
    return [(b.text, b.styles) for b in read_page(html.encode("utf-8")).blocks]


def bold(text, start):
    return {"style": "bold", "text": text, "start": start}


@pytest.mark.parametrize(
    "html, text, styles",
    [
        (
            "<p><strong>Robin</strong>: Welcome back.</p>",
            "Robin: Welcome back.",
            [bold("Robin", 0)],
        ),
        (
            "<p> <b>Hattie Lund:</b> Thank you.</p>",
            "Hattie Lund: Thank you.",
            [bold("Hattie Lund:", 0)],
        ),
        (
            "<p><b>Robin</b> <b>and Sam</b>: Hi.</p>",
            "Robin and Sam: Hi.",
            [bold("Robin", 0), bold("and Sam", 6)],
        ),
        (
            "<p>Editor's Note: <strong>read this first</strong>.</p>",
            "Editor's Note: read this first.",
            [bold("read this first", 15)],
        ),
        ("<p><a href='/x'><strong>Robin</strong></a>: Hi.</p>", "Robin: Hi.", [bold("Robin", 0)]),
        ("<p><em><strong>Robin</strong></em>: Hi.</p>", "Robin: Hi.", [bold("Robin", 0)]),
        ("<p><b>Zoë &amp; Ann</b>: Hi.</p>", "Zoë & Ann: Hi.", [bold("Zoë & Ann", 0)]),
        ("<p>No bold here.</p>", "No bold here.", []),
    ],
)
def test_the_bold_runs_of_a_block_and_where_they_start(html, text, styles):
    assert styled(html) == [(text, styles)]


def test_space_inside_bold_is_tidied_and_trimmed_at_the_ends():
    assert styled("<p><b>  Robin \n  Sam  </b>  said   so.</p>") == [
        ("Robin Sam said so.", [bold("Robin Sam", 0)])
    ]


def test_bold_text_split_by_inline_markup_is_one_run():
    assert styled("<p><b>Rob<i>in</i></b> spoke</p>") == [("Robin spoke", [bold("Robin", 0)])]


def test_two_runs_later_in_a_block_each_have_their_start():
    assert styled("<p>Plain <b>one</b> then <strong>two</strong>.</p>") == [
        ("Plain one then two.", [bold("one", 6), bold("two", 15)])
    ]


@pytest.mark.parametrize(
    "html, kind",
    [
        ("<h2><b>Part</b> one</h2>", "heading"),
        ("<ul><li><b>Item</b> one</li></ul>", "list item"),
        ("<blockquote><b>Said</b> once</blockquote>", "quote"),
    ],
)
def test_headings_list_items_and_quotes_give_their_bold_too(html, kind):
    [block] = read_page(html.encode()).blocks
    assert block.kind == kind
    assert block.styles == [{"style": "bold", "text": block.text.split()[0], "start": 0}]


def test_each_block_has_its_own_runs():
    assert styled("<p><b>A</b> one</p><p>two <b>B</b></p>") == [
        ("A one", [bold("A", 0)]),
        ("two B", [bold("B", 4)]),
    ]


def test_a_bold_run_ends_where_the_block_does():
    assert styled("<b>Lead <p>inside</p></b>") == [
        ("Lead", [bold("Lead", 0)]),
        ("inside", [bold("inside", 0)]),
    ]
