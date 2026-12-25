"""page-text: raised and lowered figures never run into what stands before them."""

import pytest

from webtools.htmlpage import read_page


def text(html):
    return "\n".join(block.text for block in read_page(f"<body>{html}".encode()).blocks)


def links(html):
    return [link for block in read_page(f"<body>{html}".encode()).blocks for link in block.links]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "html, expected",
    [
        ("10<sup>6</sup> cells", "10^6 cells"),
        ("5<sup>2</sup>", "5^2"),
        ("10<sup>-9</sup> m", "10^-9 m"),
        ("Ca<sup>2+</sup>", "Ca^2+"),
        ("x<sup>n</sup>", "x^n"),
        ("10<sup>n</sup>", "10^n"),
        ("CO<sub>2</sub>", "CO_2"),
        ("v<sub>max</sub>", "v_max"),
        ("x<sub>1</sub><sup>2</sup>", "x_1^2"),
        ("2<sup>n + 1</sup> ways", "2^(n + 1) ways"),
        ("x<sup>2<sup>3</sup></sup>", "x^2^3"),
        ("10 <sup>6</sup>", "10 ^6"),
        ("10<sup> 6 </sup>cells", "10 ^6 cells"),
        ("<b>10</b><sup>6</sup>", "10^6"),
        ("10<sup><b>6</b></sup>", "10^6"),
        ("in 2019<sup>4</sup>, he", "in 2019^4, he"),
        ("Smith<sup>1,2</sup> and Lee<sup>2</sup>", "Smith^1,2 and Lee^2"),
    ],
)
def test_a_raised_or_lowered_figure_is_marked(html, expected):
    assert text(f"<p>{html}</p>") == expected


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "html, expected",
    [
        ('2019<sup><a href="#n4">4</a></sup> he', "2019[4] he"),
        ('2019<a href="#n4"><sup>4</sup></a> he', "2019[4] he"),
        ('so<sup><a href="#a">1</a>,<a href="#b">2</a></sup>', "so[1],[2]"),
        ('so<sup><a href="#a">1</a><a href="#b">2</a></sup>', "so[1][2]"),
        ('so<sup><a href="#a">note a</a></sup>', "so[note a]"),
        ('so<sup> <a href="#a"> 1 </a> </sup>then', "so [1] then"),
    ],
)
def test_a_mark_that_is_a_link_to_a_note_is_in_brackets(html, expected):
    assert text(f"<p>{html}</p>") == expected


@pytest.mark.parametrize(
    "html, expected",
    [
        ("the 19<sup>th</sup> century", "the 19th century"),
        ("1<sup>st.</sup>", "1st."),
        ("le 1<sup>er</sup> mai, M<sup>me</sup> B", "le 1er mai, Mme B"),
        ("la 2<sup>e</sup> fois, 3<sup>a</sup>", "la 2e fois, 3a"),
        ("Brand<sup>TM</sup> and Name<sup>®</sup>", "BrandTM and Name®"),
        ("Na<sup>+</sup>", "Na+"),
        ("word<sup>*</sup>", "word*"),
        ("<sup>1</sup> See the report.", "1 See the report."),
        ("<sub>Photo by Sam Reporter</sub>", "Photo by Sam Reporter"),
        ("Harbour <sub>photo by Sam</sub>", "Harbour photo by Sam"),
        ("a<sup></sup>b<sup> </sup>c", "ab c"),
        ('a <a href="/x">link</a> here', "a link here"),
    ],
)
def test_what_is_not_misread_stays_as_it_was(html, expected):
    assert text(f"<p>{html}</p>") == expected


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_words_of_a_link_agree_with_the_text():
    assert links('<p><a href="/w">H<sub>2</sub>O at 10<sup>6</sup> Pa</a></p>') == [
        {"text": "H_2O at 10^6 Pa", "href": "/w"}
    ]
    assert text('<p>on <a href="/w"><sup>1</sup>H and more</a></p>') == "on ^1H and more"
    assert links('<p>2019<a href="#n"><sup>4</sup></a></p>') == [{"text": "4", "href": "#n"}]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_bold_runs_still_begin_where_they_say():
    block = read_page(b"<p>10<sup>6</sup> <b>big<sup>2</sup> cells</b> and <b>so</b></p>").blocks[0]
    assert block.text == "10^6 big^2 cells and so"
    assert [block.text[s["start"] :][: len(s["text"])] for s in block.styles] == [
        s["text"] for s in block.styles
    ]
    assert [s["text"] for s in block.styles] == ["big^2 cells", "so"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "html, expected",
    [
        ("<p>10<sup>6 cells were seen</p><p>Next</p>", "10^6 cells were seen\nNext"),
        ("<p>10<sup>6</p>", "10^6"),
        ('<p>so<a href="#n"><sup>4</p><p>on</p>', "so^4\non"),
    ],
)
def test_a_figure_whose_tags_are_not_in_order_loses_no_text(html, expected):
    assert text(html) == expected


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_many_raised_figures_are_read_in_good_time():
    import time

    body = "<p>" + "x<sup>2</sup> " * 60_000 + "<sup>" * 3000 + "1</p>"
    began = time.monotonic()
    assert text(body).startswith("x^2 x^2 ")
    assert time.monotonic() - began < 10


# Formulas and forms.


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_formula_leaves_a_word_where_it_stood():
    html = "<p>the rate is <math><mi>r</mi><mo>=</mo><mn>5</mn></math> a year</p>"
    assert text(html) == "the rate is [formula] a year"


def test_a_hidden_formula_leaves_none():
    assert text("<p>a <span hidden><math><mi>r</mi></math></span> b</p>") == "a b"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_page_all_in_one_form_is_read_without_its_controls():
    html = (
        '<form action="/"><input type="hidden" value="x"><h1>Harbour</h1><p>It reopened.</p>'
        "<select><option>One</option></select><button>Send</button><textarea>Say</textarea></form>"
    )
    assert text(html) == "Harbour\nIt reopened."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_form_never_closed_loses_nothing_after_it():
    assert text("<div><form><button>Go</button><p>one</p></div><p>two</p>") == "one\ntwo"


# What is left out is counted.


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_words_left_out_are_counted_by_where_they_stood():
    html = (
        "<header>Site name here</header><nav><a href='/'>Home</a> <a href='/n'>News</a></nav>"
        "<article><p>The story.</p><aside>See also this one</aside><p hidden>secret</p>"
        "<button>Share it</button><script>var a = 1;</script><style>p { x: y }</style>"
        "<svg><text>drawn words</text></svg></article>"
        "<noscript>Please allow scripts</noscript><footer>All rights kept by us</footer>"
    )
    assert read_page(html.encode()).left_out == {
        "menus": 2,
        "asides": 4,
        "header_and_footer": 8,
        "controls": 2,
        "hidden": 4,
    }


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_page_with_nothing_left_out_counts_none():
    assert set(read_page(b"<p>words</p>").left_out.values()) == {0}


@pytest.mark.parametrize(
    "mark",
    ['<a href="#n4">[4]</a>', '[<a href="#n4">4</a>]', "[4]"],
)
def test_a_mark_in_brackets_of_its_own_gets_no_more(mark):
    assert text(f"<p>2019<sup>{mark}</sup></p>") == "2019[4]"


@pytest.mark.parametrize(
    "html, expected",
    [("<p>a<sup><p>one</p>two</sup></p>", "a\none\ntwo"), ("<p>a</sup>b</p>", "ab")],
)
def test_tags_that_raise_nothing_change_nothing(html, expected):
    assert text(html) == expected
