"""page-text: what stands beside a raised figure, elements never closed, and what a form holds."""

import pytest

from webtools.htmlpage import read_page


def read(html):
    return read_page(html.encode())


def text(html):
    return "\n".join(block.text for block in read(html).blocks)


def line(html):
    return text(f"<body><p>{html}</p>")


@pytest.mark.parametrize(
    "html, expected",
    [
        ("log<sub>2</sub>8 is 3", "log_(2)8 is 3"),
        ("2<sup>3</sup>3<sup>2</sup>", "2^(3)3^2"),
        ("<sup>1</sup>2019 figures", "^(1)2019 figures"),
        ('<sup><a href="#n">1</a></sup>2019 figures', "[1]2019 figures"),
        ('<a href="#n"><sup>1</sup></a>2019 figures', "[1]2019 figures"),
        ('<a href="/l">log<sub>2</sub></a>8', "log_(2)8"),
        ('<a href="/l"><sup>2</sup>8</a>', "^(2)8"),
        ('x<a href="/l"><sup>2</sup>8</a>', "x^(2)8"),
        ("log<sub>2</sub><b>8</b>", "log_(2)8"),
        ("Ca<sup>2+</sup>3", "Ca^(2+)3"),
        ("x<sup>2<sup>3</sup></sup>4", "x^(2^3)4"),
    ],
)
def test_a_figure_after_a_raised_one_does_not_run_into_it(html, expected):
    assert line(html) == expected


@pytest.mark.parametrize(
    "html, expected",
    [
        ("2<sup>n+1</sup>", "2^(n+1)"),
        ("2<sup>1/2</sup>", "2^(1/2)"),
        ("x<sup>n−1</sup>", "x^(n−1)"),
        ("e<sup>-x/2</sup>", "e^(-x/2)"),
        ("S<sub>i=1</sub>", "S_(i=1)"),
    ],
)
def test_a_figure_with_a_sign_inside_is_in_brackets(html, expected):
    assert line(html) == expected


@pytest.mark.parametrize(
    "html, expected",
    [
        ("12.5<sup>a</sup> and 3.5<sup>b</sup>", "12.5^a and 3.5^b"),
        ("10<sup>-</sup><sup>6</sup> m", "10^-6 m"),
        ("10<sup>−</sup><sup>6</sup>5", "10^(−6)5"),
        ('s<sup><a href="/w">−1</a></sup>', "s^−1"),
        ('Ca<sup><a href="/i">2+</a></sup>', "Ca^2+"),
    ],
)
def test_signs_and_table_notes_are_read_as_they_are_meant(html, expected):
    assert line(html) == expected


@pytest.mark.parametrize(
    "html, expected",
    [
        ("10<sup>-9</sup> m", "10^-9 m"),
        ("x<sup>2</sup>y", "x^2y"),
        ("10<sup>2.5</sup>", "10^2.5"),
        ("x<sub>1</sub><sup>2</sup>", "x_1^2"),
        ("Smith<sup>1,2</sup>", "Smith^1,2"),
        ("2<sup>(n+1)</sup>", "2^(n+1)"),
        ("19<sup>th</sup>2", "19th2"),
        ("2019<sup>4</sup> 5", "2019^4 5"),
        ('2019<sup><a href="#n">4</a></sup>5', "2019[4]5"),
        ("10<sup>1</sup><sup>2</sup>", "10^1^2"),
        ("a<sup>-</sup> <sup>6</sup>", "a- ^6"),
    ],
)
def test_figures_that_need_no_more_get_no_more(html, expected):
    assert line(html) == expected


# Elements that no page need close, or that one forgot to.


def test_a_head_never_closed_ends_where_the_page_begins():
    assert text("<html><head><title>T</title><body><p>The whole story</p>") == "The whole story"
    assert text("<head><title>T</title><meta name=x><p>The whole story</p>") == "The whole story"


@pytest.mark.parametrize(
    "html, expected",
    [
        (
            "<html><head><title>T</title>\nOpening words. <em>And these.</em>\n<p>First.</p>",
            "Opening words. And these.\nFirst.",
        ),
        (
            "<head><title>T</title><span>Opening words.</span><p>First.</p>",
            "Opening words.\nFirst.",
        ),
        ("<head><title>T</title>Stray words.</head><body><p>First.</p>", "Stray words.\nFirst."),
    ],
)
def test_words_that_do_not_belong_in_a_head_end_it(html, expected):
    assert (read(html).title, text(html)) == ("T", expected)


@pytest.mark.parametrize(
    "in_the_head",
    [
        " \n\t\r\f ",
        "<!-- words -->",
        "<script>var words;</script>",
        "<style>p {}</style>",
        "<noscript>No scripts.</noscript>",
        "<template><p>Later.</p></template>",
        "<noframes>No frames.</noframes>",
        "<base href='/'><basefont><bgsound><link rel=x><meta name=x>",
    ],
)
def test_what_belongs_in_a_head_does_not_end_it(in_the_head):
    html = f"<head>{in_the_head}<title>T</title></head><body><p>First.</p>"
    assert (read(html).title, text(html)) == ("T", "First.")


@pytest.mark.parametrize(
    "before_the_title, expected",
    [
        ("\ufeff", "First."),
        ("\0", "First."),
        ("Stray", "Stray\nFirst."),
        ("<x-y>", "First."),
        ("<div>", "First."),
    ],
)
def test_a_title_in_a_head_cut_short_is_not_text(before_the_title, expected):
    html = f"<head>{before_the_title}<title>T</title></head><body><p>First.</p>"
    assert (read(html).title, text(html)) == ("T", expected)


def test_a_title_never_closed_in_a_head_cut_short_keeps_the_words():
    assert "The story." in text("<head>Stray<title>T<p>The story.</p>")


@pytest.mark.parametrize("tag", ["svg", "math"])
def test_a_drawing_or_a_formula_never_closed_ends_at_the_next_block(tag):
    html = f"<article><div><{tag}><path d='M0'><p>The rest</p> of it</div><p>End</p></article>"
    assert text(html).replace("[formula]\n", "") == "The rest\nof it\nEnd"


def test_blocks_that_belong_in_a_head_or_a_drawing_are_still_left_out():
    html = (
        "<head><noscript><div>Allow scripts</div></noscript><title>T</title></head><body>"
        "<svg><foreignObject><div>in a drawing</div></foreignObject><text>drawn</text></svg><p>words</p>"
    )
    assert text(html) == "words"


def test_the_choices_of_a_box_are_left_out_and_counted():
    page = read(
        '<form><input list="c"><datalist id="c"><option>Angola</option></datalist><p>one</p></form>'
    )
    assert ([b.text for b in page.blocks], page.left_out["controls"]) == (["one"], 1)


def test_many_notes_behind_many_blanks_are_read_in_good_time():
    import time

    began = time.monotonic()
    read("<p>" + "<br>" * 40_000 + "<sup>" + '<a href="#1">1</a>,' * 10_000)
    assert time.monotonic() - began < 5


@pytest.mark.parametrize(
    "html, words",
    [
        ('<a href="/w">log<sub>2</sub>8</a>', "log_(2)8"),
        ('<a href="/f"><sup>1</sup>3</a>', "^(1)3"),
    ],
)
def test_the_words_of_a_link_have_the_same_brackets_as_the_text(html, words):
    block = read(f"<p>{html}</p>").blocks[0]
    assert (block.text, block.links[0]["text"]) == (words, words)


@pytest.mark.parametrize(
    "html, expected",
    [("2<sup>(3)</sup>4", "2^(3)4"), ("la 1,000<sup>e</sup> fois", "la 1,000e fois")],
)
def test_brackets_there_already_and_thousands(html, expected):
    assert line(html) == expected


def test_tags_in_a_title_do_not_end_the_head():
    html = "<head><title>Use of <p> tags in pages</title><meta name=x></head><body><p>text</p>"
    assert text(html) == "text"


def test_many_raised_signs_are_read_in_good_time():
    import time

    began = time.monotonic()
    assert line("x" + "<sup>-</sup>" * 24_000) == "x" + "-" * 24_000
    assert time.monotonic() - began < 5


@pytest.mark.parametrize("tag", ["script", "style"])
def test_tags_written_in_a_textarea_are_counted_as_text(tag):
    html = f"<form><textarea>Use <{tag}> here.</textarea><p>After</p></form>"
    page = read(html)
    assert ([block.text for block in page.blocks], page.left_out["controls"]) == (["After"], 3)


def test_a_textarea_without_an_end_tag_still_counts_its_words():
    assert read("<form><textarea>Use&nbsp;this box").left_out["controls"] == 3


@pytest.mark.parametrize(
    "number, raised, expected",
    [
        ("1<strong>0</strong>", "<sup>6</sup>/<sub>10</sub>", "10^6/_10"),
        ("<b>10</b>", "<sup>6</sup>/<sub>10</sub>", "10^6/_10"),
        ("12.<b>5</b>", "<sup>a</sup>", "12.5^a"),
        ("<b>12.5</b>", "<sup>a</sup>", "12.5^a"),
        ("<b>12</b>.5", "<sup>a</sup>", "12.5^a"),
        ("12<b>.</b>5", "<sup>a</sup>", "12.5^a"),
    ],
)
def test_bold_does_not_split_the_number_before_a_raised_figure(number, raised, expected):
    assert line(number + raised) == expected


@pytest.mark.parametrize("after", ["", "8"])
def test_a_subscript_inside_an_exponent_is_grouped(after):
    assert line(f"e<sup>x<sub>1</sub></sup>{after}") == f"e^(x_1){after}"


@pytest.mark.parametrize("ending", ["</form>", "</form></div>"])
def test_a_textarea_never_closed_does_not_take_the_page_with_it(ending):
    html = f"<div><form><textarea>box{ending}<h1>Story</h1><p>Real words here.</p>"
    assert text(html) == "Story\nReal words here."


def test_many_textareas_never_closed_are_read_in_good_time():
    import time

    began = time.monotonic()
    assert text("<form><textarea></form><p>x</p>" * 4000) == "\n".join("x" * 4000)
    assert time.monotonic() - began < 5


def test_a_formula_in_a_link_is_said_in_the_links_words():
    page = read("<p><a href=/x>see <math><mi>x</mi></math></a></p>")
    assert page.blocks[0].links == [{"text": "see [formula]", "href": "/x"}]


@pytest.mark.parametrize(
    "styled, plain",
    [
        ("of <b>12</b><sup>b</sup>", "of 12<sup>b</sup>"),
        ("<a href=/x></a>10<sup>b</sup>", "10<sup>b</sup>"),
        ('1<a href="#n"><sup></sup></a>0<sup>6</sup>', "10<sup>6</sup>"),
    ],
)
def test_a_number_is_read_the_same_past_bold_and_empty_links(styled, plain):
    assert line(styled) == line(plain)
