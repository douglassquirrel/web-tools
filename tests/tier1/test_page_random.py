"""No word lost without a word, for both the chosen text and the whole page."""

from random import Random

import pytest

from webtools.htmlpage import choose, read_page, words_left_out

# Markup and the single word it represents. Number each occurrence so that
# repeating one word cannot make up for losing another.
WORDS = (
    ("elm{}", "elm{}"),
    ("caf&eacute;{}", "café{}"),
    ("海🌊{}", "海🌊{}"),
    ("un<b>bro</b>ken{}", "unbroken{}"),
    ("<strong><a href='#oak'>oak{}</a></strong>", "oak{}"),
    ("x{}<sup>2</sup>3", "x{}^(2)3"),
    ("y{}<sub>4</sub>", "y{}_4"),
    ("<a href='#n'>z{}<sup>5</sup></a>", "z{}^5"),
    ("<b>high\ud800{}</b>", "high�{}"),
    ("<a href='low\udfff'>low\udfff{}</a>", "low�{}"),
)

OMITTED = (
    ("<nav>{}</nav>", "menus"),
    ("<aside>{}</aside>", "asides"),
    ("<button>{}</button>", "controls"),
    ("<select><option>{}</option></select>", "controls"),
    ("<div hidden>{}</div>", "hidden"),
    ("<p aria-hidden='true'>{}</p>", "hidden"),
    ("<noscript>{}</noscript>", "hidden"),
)
READABLE = (
    "<p>{}</p>",
    "<blockquote>{}</blockquote>",
    "<ul><li>{}</li></ul>",
    "<form><p>{}</p></form>",
    "<p><em>{}</p>",
    "<p>{}",
    "<div>{}</div>",
    "<svg><p>{}</p>",  # The paragraph ends the unclosed drawing.
)
UNCOUNTED = (
    "<script>ignored words</script>",
    "<svg><text>drawing</text></svg>",
    "<b><a href='/m'><math><mi>x</mi></math></a></b>",
    "<![endif]-->",
)


def random_page(seed):
    rng = Random(seed)
    words = []

    def run(place):
        pieces = []
        for _ in range(rng.randint(1, 6)):
            markup, text = rng.choice(WORDS)
            n = len(words)
            pieces.append(markup.format(n))
            words.append((text.format(n), place))
        return rng.choice((" ", "\n", "&nbsp;", " \t ")).join(pieces)

    def section(place):
        parts = []
        for _ in range(rng.randint(1, 8)):
            kind = rng.choice(("readable", "omitted", "uncounted"))
            if kind == "readable":
                parts.append(rng.choice(READABLE).format(run(place)))
            elif kind == "omitted":
                wrapper, where = rng.choice(OMITTED)
                parts.append(wrapper.format(run(where)))
            else:
                parts.append(rng.choice(UNCOUNTED))
        return " ".join(parts)

    # A single container with a headline makes the selection known in advance.
    container = rng.choice(
        ("<article>{}</article>", "<main>{}</main>", "<div role='main'>{}</div>", "{}")
    )
    outside = "outside" if container != "{}" else None
    body = " ".join(
        [
            f"<header>{run('header_and_footer')}</header>",
            section(outside),
            container.format(f"<h1>{run(None)}</h1>" + section(None)),
            section(outside),
            f"<footer>{run('header_and_footer')}</footer>",
        ]
    )
    # Present lone halves as character references, UTF-7 shifts or UTF-16 code units.
    encoding = rng.choice(("utf-8", "utf-7", "utf-16"))
    html = (
        f"<html><head><meta charset='{encoding}'>"
        "<meta name='author' content='A\ud800'><link rel='canonical' href='/\udfff'>"
        f"<body>{body}</body></html>"
    )
    errors = "xmlcharrefreplace" if encoding == "utf-8" else "surrogatepass"
    return html.encode(encoding, errors), words


def check_no_surrogates(page):
    # Strict UTF-8 catches lone halves even in links and bold runs.
    for value in (page.title, page.author, page.canonical, page.og_title, page.og_url):
        value.encode("utf-8")
    for block in page.blocks:
        block.text.encode("utf-8")
        for link in block.links:
            link["text"].encode("utf-8")
            link["href"].encode("utf-8")
        for style in block.styles:
            style["text"].encode("utf-8")


@pytest.mark.parametrize("seed", Random(20261231).sample(range(1_000_000), 500))
def test_no_word_lost_without_a_word(seed):
    body, words = random_page(seed)
    page = read_page(body)
    check_no_surrogates(page)
    for whole in (False, True):
        _, blocks = choose(page, whole=whole)
        left_out = words_left_out(page, blocks)
        expected = []
        omitted = dict.fromkeys(
            ("outside", "menus", "asides", "header_and_footer", "controls", "hidden"), 0
        )
        for word, place in words:
            if place is None or (whole and place == "outside"):
                expected.append(word)
            else:
                omitted[place] += 1

        actual = [w for block in blocks for w in block.text.split() if w != "[formula]"]
        assert actual == expected
        assert left_out == omitted
        assert len(actual) + sum(left_out.values()) == len(words)
