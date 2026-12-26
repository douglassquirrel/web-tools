"""page-text: raised figures, notes, fractions, links and forms that a second reading found misread."""

import pytest

from webtools.htmlpage import choose, read_page


def read(html):
    return read_page(html.encode())


def text(html):
    return "\n".join(block.text for block in read(f"<body><p>{html}</p>").blocks)


def links(html):
    return [link["text"] for block in read(f"<body>{html}").blocks for link in block.links]


def taken(html):
    scope, blocks = choose(read(html))
    return scope, [block.text for block in blocks]


STORY = "<h1>Story</h1><p>Real story words here.</p>"


# A form's own words do not decide what the page is about, unless the page is all in one.


def test_a_heading_in_a_form_decides_neither_the_article_nor_the_title():
    html = f"<main><form><h1>Search our site</h1></form></main><article>{STORY}</article>"
    assert taken(html) == ("article", ["Story", "Real story words here."])
    assert read(html).title == "Story"


def test_a_form_in_a_part_of_its_own_is_not_the_article():
    html = "<main><form>Search here</form></main><div role=main><p>one two three four</p></div>"
    assert taken(html) == ("main", ["one two three four"])
    html = "<main><form>Search here</form></main><div><p>one two three four</p></div>"
    assert taken(html)[0] == "whole page"


def test_a_page_all_in_one_form_is_chosen_from_like_any_other():
    html = f"<form><div><p>Home page</p></div><article>{STORY}</article></form><p>By us</p>"
    assert taken(html) == ("article", ["Story", "Real story words here."])
    assert read(html).title == "Story"


def test_two_small_forms_do_not_decide_the_article_or_title():
    html = (
        "<main><form><h1>Search this site</h1></form><form><p>Sign up now</p></form></main>"
        "<article><h1>Harbour opens</h1><p>Ferries resume.</p></article>"
    )
    assert taken(html) == ("article", ["Harbour opens", "Ferries resume."])
    assert read(html).title == "Harbour opens"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_where_nothing_stands_outside_the_forms_all_the_blocks_decide():
    html = "<main><form><h1>First</h1></form></main><form><p>Second</p></form>"
    assert taken(html) == ("main", ["First"])
    assert read(html).title == "First"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_headline_in_one_of_several_forms_still_gives_the_title_and_the_article():
    html = (
        "<main><form><article><h1>One</h1><p>a b c d</p></article></form>"
        "<form><p>q r s t v w</p></form></main>"
    )
    assert taken(html) == ("article", ["One", "a b c d"])
    assert read(html).title == "One"


def test_words_outside_the_forms_keep_the_forms_from_deciding_when_none_has_most():
    html = (
        "<form><h1>First</h1><p>a b c d</p></form><form><p>q r s t v w</p></form>"
        "<article><h1>Harbour opens</h1><p>Ferries resume.</p></article>"
    )
    assert taken(html) == ("article", ["Harbour opens", "Ferries resume."])
    assert read(html).title == "Harbour opens"


def test_only_the_form_with_most_of_the_words_can_decide():
    html = (
        "<main><form><h1>Search</h1></form></main>"
        f"<form><article>{STORY}</article></form><p>By us</p>"
    )
    assert taken(html) == ("article", ["Story", "Real story words here."])
    assert read(html).title == "Story"


def test_the_title_taken_from_the_heading_reads_as_the_heading_does():
    page = read("<h1>Area 10<sup>6</sup> km</h1><p>words</p>")
    assert (page.title, page.blocks[0].text) == ("Area 10^6 km", "Area 10^6 km")
    assert read("<h1><div>One</div><div>two</div></h1><h1>Three</h1>").title == "One two"


# Endings in words, brackets there already, fractions.


@pytest.mark.parametrize(
    "html, expected",
    [
        ("XIX<sup>e</sup> siècle", "XIXe siècle"),
        ("n<sup>o</sup> 5", "no 5"),
        ("N<sup>o</sup> 5", "No 5"),
        ("1.<sup>a</sup> vez", "1.a vez"),
        ("the 1<sup>st,</sup> then", "the 1st, then"),
        ("M<sup>e</sup> Durand", "Me Durand"),
        ("10<sup>(n + 1)</sup>", "10^(n + 1)"),
        ("add <sup>1</sup>/<sub>2</sub> cup", "add 1/2 cup"),
        ("2<sup>1</sup>/<sub>2</sub> cups", "2 1/2 cups"),
        ("2<sup>1</sup>\u2044<sub>2</sub> cups", "2 1\u20442 cups"),
    ],
)
def test_words_and_fractions_read_as_they_are_meant(html, expected):
    assert text(html) == expected


@pytest.mark.parametrize(
    "html, expected",
    [
        ('so<sup>[<a href="#1">1</a>,<a href="#2">2</a>]</sup>', "so[1,2]"),
        ('so<sup>[<a href="#1">1</a>–<a href="#3">3</a>]</sup>', "so[1–3]"),
        ('so [<a href="#1"><sup>1</sup></a>] on', "so [1] on"),
        ('Brand<sup><a href="/t">TM</a></sup>', "BrandTM"),
        ('19<sup><a href="/t">th</a></sup>', "19th"),
        ('H<sub><a href="/2">2</a></sub>O', "H_2O"),
        ('2019<a href="#f"><sup>a</sup></a>', "2019[a]"),
        ('word<a href="#f"><sup>ii</sup></a>', "word[ii]"),
        ('word<sup><a href="#f">*</a></sup>', "word*"),
        ('<sup><a href="#r">4</a></sup> See it.', "4 See it."),
    ],
)
def test_a_note_reads_the_same_wherever_its_link_stands(html, expected):
    assert text(html) == expected


# Links whose tags are not in order.


@pytest.mark.parametrize(
    "html, expected",
    [
        ('<p>text<sup><a href="#1"></sup>1</a></p>', ["1"]),
        ('<p>so<sup><a href="#1">1</sup> and more</a></p>', ["1 and more"]),
        ("<div><a href=x></div><title>T</title>words</a>", ["words"]),
    ],
)
def test_a_link_keeps_all_its_words(html, expected):
    assert links(html) == expected


# What is hidden.


@pytest.mark.parametrize("how", ["hidden", 'aria-hidden="true"'])
def test_a_formula_that_is_itself_hidden_leaves_nothing(how):
    assert text(f"a <math {how}><mi>r</mi></math> b") == "a b"


def test_what_is_hidden_is_counted_as_hidden_whatever_it_is():
    html = "<article><header hidden>secret words here</header><p>words</p></article>"
    left_out = read(html).left_out
    assert (left_out["hidden"], left_out["header_and_footer"]) == (3, 0)


@pytest.mark.parametrize(
    "html, expected",
    [
        ('2019<sup><a href="#f">a</a></sup>', "2019[a]"),
        ('word<sup><a href="#f">ii</a></sup>', "word[ii]"),
        ("x<sup>2</sup>/y<sub>2</sub>", "x^2/y_2"),
        ('add <a href="/x"><sup>1</sup>/<sub>2</sub> cup</a>', "add 1/2 cup"),
        ("x<sup>2</sup>/<sub>n</sub>", "x^2/_n"),
        ("x<sup>2</sup> and <b>then</b> a <i>y</i><sub>2</sub>", "x^2 and then a y_2"),
        ('word<a href="#f"><sup>*</sup></a>', "word*"),
        ('<a href="#r"><sup>4</sup></a> See it.', "4 See it."),
    ],
)
def test_what_was_read_right_still_is(html, expected):
    assert text(html) == expected


def test_a_link_and_a_figure_that_end_the_wrong_way_round():
    assert links('<p>so<sup><a href="#1">1</sup></a> on</p>') == ["1"]


@pytest.mark.parametrize(
    "html, expected",
    [
        ('[In 2019<sup><a href="#4">4</a></sup> he wrote]', "[In 2019[4] he wrote]"),
        ('[In 2019<a href="#4"><sup>4</sup></a> he wrote]', "[In 2019[4] he wrote]"),
        ('[2019<sup><a href="#4">4</a></sup>]', "[2019[4]]"),
        ('on [0, 1) in 2019<sup><a href="#4">4</a></sup>', "on [0, 1) in 2019[4]"),
        ("m<sup>2</sup>/<sub>3</sub>", "m^2/_3"),
        ("10<sup>6</sup>/<sub>10</sub>", "10^6/_10"),
        ("5<sup>3</sup>/<sub>2</sub>", "5^3/_2"),
        ("(n<sup>o</sup> 5)", "(no 5)"),
        ("n.<sup>o</sup> 5", "n.o 5"),
        ('10<a href="/x"><sup>6</sup> <sup>1</sup>/<sub>2</sub></a>', "10^6 1/2"),
        ('<sup><a href="#1">1</a>,<a href="#2">2</a></sup> Smith', "1,2 Smith"),
    ],
)
def test_brackets_and_halves_are_only_what_they_are(html, expected):
    assert text(html) == expected


@pytest.mark.parametrize("upper, lower", [("\u00b2", "\u00b3"), ("1" * 5000, "2" * 5000)])
def test_odd_numbers_make_no_fraction_and_no_traceback(upper, lower):
    assert upper in text(f"2<sup>{upper}</sup>/<sub>{lower}</sub>")


@pytest.mark.parametrize("whole", ["9", "10", "100", "110"])
@pytest.mark.parametrize("slash", ["/", "⁄"])
def test_mixed_numbers_with_an_ordinary_or_fraction_slash(whole, slash):
    expected = f"{whole} 1{slash}2 inches"
    if whole == "10" and slash == "/":
        expected = "10^1/_2 inches"
    assert text(f"{whole}<sup>1</sup>{slash}<sub>2</sub> inches") == expected


@pytest.mark.parametrize(
    "html, expected",
    [
        ("<sup>1</sup> <span>/</span> <sub>2</sub> cup", "1 / 2 cup"),
        ("<span><sup>1</sup></span> / <sub>2</sub> cup", "1 / 2 cup"),
        ("<sup>1</sup> / <span><sub>2</sub></span> cup", "1 / 2 cup"),
        ("<sup>1</sup> <span>over</span> <sub>2</sub> cup", "1 over _2 cup"),
        ("<sup>1</sup> / <span>about</span> <sub>2</sub> cup", "1 / about _2 cup"),
    ],
)
def test_only_a_slash_and_space_may_separate_fraction_halves(html, expected):
    assert text(html) == expected


def test_a_heading_never_closed_does_not_make_the_page_its_title():
    html = "<h1>Harbour reopens</h2><p>One long story.<p>Two more words.<p>And on."
    assert read(html).title == ""
    assert read(html + "<h1>Closed</h1>").title == "Closed"


@pytest.mark.parametrize(
    "html, title",
    [
        ("<h1>Harbour</h2><p>One story.<h1>Later</h1><p>Rest of page.<p>And more.", "Later"),
        ("<a href=x><h1>Story</a></h1><p>words</p>", "Story"),
        ("<div><h1>Harbour</div><p>words</p></h1><p>more</p>", "Harbour words"),
    ],
)
def test_the_title_is_what_stands_between_a_heading_and_the_next_end_tag_of_one(html, title):
    assert read(html).title == title


@pytest.mark.parametrize(
    "html, expected",
    [
        ("(<sup>1</sup>/<sub>2</sub> cup)", "(1/2 cup)"),
        ("£<sup>1</sup>/<sub>2</sub>", "£1/2"),
        ("1–<sup>1</sup>/<sub>2</sub>", "1–1/2"),
        ('<sup>In 2019<a href="#4">4</a> he wrote</sup>', "In 2019[4] he wrote"),
        ('so [<a href="#1">1</a> and <a href="#2"><sup>2</sup></a>]', "so [1 and 2]"),
        (
            'so [<a href="#1"><sup>1</sup></a>, note <a href="#3"><sup>3</sup></a>]',
            "so [1, note 3]",
        ),
        (
            "so ["
            + " " * 70
            + '<a href="#1"><sup>1</sup></a>,\n'
            + " " * 70
            + '<a href="#2"><sup>2</sup></a>]',
            "so [ 1, 2]",
        ),
    ],
)
def test_halves_and_notes_beside_signs_and_words(html, expected):
    assert text(html) == expected


@pytest.mark.parametrize(
    "begins, link",
    [
        ("<p>so [", '<a href="#1"> </a> '),
        ("<p><sup>", '<a href="#1">1</a>, '),
    ],
)
def test_a_block_of_many_links_is_read_in_good_time(begins, link):
    import time

    began = time.monotonic()
    read(begins + link * 16_000)
    assert time.monotonic() - began < 5


@pytest.mark.parametrize(
    "begins, link",
    [
        ("<p>so [", '<a href="#1"><sup>1</sup></a>, '),
        ("<p>so<sup>", '<a href="/x"><img></a> '),
        ("<p>", '<a href="/x"><img></a> '),
        ("<p>so", "<sup><img></sup> "),
        ("<p>", "<sup>1</sup>/<sub>2</sub> "),
    ],
)
def test_other_blocks_of_many_links_and_figures_are_too(begins, link):
    import time

    began = time.monotonic()
    read(begins + link * 16_000)
    assert time.monotonic() - began < 5
