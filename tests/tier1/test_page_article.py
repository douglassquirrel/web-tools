"""page-text: the article where the page marks it, the whole page otherwise (Settled 7)."""

from webtools.htmlpage import choose, read_page

PAGE = """<html><body>
<nav><ul><li>Home</li><li>News</li></ul></nav>
<div class="advert"><p>Buy a boat.</p></div>
<article><h1>The story</h1><p>It began.</p><ul><li>a point</li></ul></article>
<div class="related"><p>Read next.</p></div>
<footer><p>Copyright.</p></footer>
</body></html>"""


def chosen(html, whole=False):
    scope, blocks = choose(read_page(html.encode("utf-8")), whole=whole)
    return scope, [(b.text, b.in_article) for b in blocks]


def test_a_page_with_an_article_gives_only_the_article():
    assert chosen(PAGE) == (
        "article",
        [("The story", True), ("It began.", True), ("a point", True)],
    )


def test_whole_keeps_the_rest_of_the_page_and_marks_what_is_in_the_article():
    assert chosen(PAGE, whole=True) == (
        "whole page",
        [
            ("Buy a boat.", False),
            ("The story", True),
            ("It began.", True),
            ("a point", True),
            ("Read next.", False),
        ],
    )


def test_a_page_with_no_article_or_main_gives_the_whole_page():
    html = "<body><div><p>One.</p></div><p>Two.</p></body>"
    assert chosen(html) == ("whole page", [("One.", False), ("Two.", False)])


def test_main_is_taken_with_scope_main_when_there_is_no_article_tag():
    html = "<body><p>Outside.</p><main><p>Inside.</p></main></body>"
    assert chosen(html) == ("main", [("Inside.", True)])


def test_role_main_is_taken_with_scope_main_when_there_is_neither():
    html = "<body><p>Outside.</p><div role='main'><p>Inside.</p></div></body>"
    assert chosen(html) == ("main", [("Inside.", True)])


def test_with_no_headline_main_wins_over_an_article_inside_it():
    # Changed by Settled 9: an <article> inside <main> may be a card; with no headline, take <main>.
    html = "<main><p>Teaser.</p><article><p>The piece.</p></article></main>"
    assert chosen(html) == ("main", [("Teaser.", True), ("The piece.", True)])


def test_with_no_headline_and_no_main_the_article_with_most_words_is_taken():
    html = (
        "<article><img src=a.png></article>"
        "<article><p>Short card.</p></article>"
        "<article><p>The longest of the three stories.</p></article>"
        "<article><p>Another card here.</p></article>"
    )
    assert chosen(html) == ("article", [("The longest of the three stories.", True)])


def test_on_a_tie_in_words_the_first_article_is_taken():
    html = "<article><p>One two.</p></article><article><p>Three four.</p></article>"
    assert chosen(html) == ("article", [("One two.", True)])


# beyond-ai's Request 13: the page's own article, not the first <article>.

CARDS = "".join(f"<article><h3>Card {n}</h3><p>Read this.</p></article>" for n in range(3))


def test_a_story_in_main_with_its_headline_beats_the_article_cards_after_it():
    html = (
        "<body><header><h1>Site name</h1></header>"
        "<main><h1>The story</h1><p>The story's long text.</p><p>More of it.</p>"
        f"{CARDS}</main><h1 class='title'>Footer heading</h1></body>"
    )
    scope, blocks = chosen(html)
    assert scope == "main"
    assert [text for text, _ in blocks][:3] == [
        "The story",
        "The story's long text.",
        "More of it.",
    ]


def test_the_article_holding_the_headline_beats_card_articles_beside_it():
    html = f"<body>{CARDS}<article><h1>The story</h1><p>Its text.</p></article>{CARDS}</body>"
    assert chosen(html) == ("article", [("The story", True), ("Its text.", True)])


def test_the_innermost_container_holding_the_headline_is_taken():
    html = "<main><p>Teaser.</p><article><h1>The story</h1><p>Its text.</p></article></main>"
    assert chosen(html) == ("article", [("The story", True), ("Its text.", True)])


def test_one_article_and_no_main_is_taken_as_before():
    html = "<body><p>Outside.</p><article><h2>Head</h2><p>Body.</p></article></body>"
    assert chosen(html) == ("article", [("Head", True), ("Body.", True)])


def test_a_headline_in_no_container_falls_back_to_main():
    html = "<body><h1>Loose headline</h1><main><p>Inside.</p></main></body>"
    assert chosen(html) == ("main", [("Inside.", True)])


def test_a_headline_in_a_menu_does_not_count():
    html = f"<nav><h1>Menu</h1></nav>{CARDS}<main><p>The text.</p></main>"
    assert chosen(html)[0] == "main"


def test_whole_marks_the_chosen_part_in_article():
    html = f"<main><h1>The story</h1><p>Text.</p>{CARDS}</main><p>After.</p>"
    scope, blocks = chosen(html, whole=True)
    assert scope == "whole page"
    assert blocks[-1] == ("After.", False)
    assert all(flag for _, flag in blocks[:-1])


def test_a_page_with_no_text_at_all_is_an_empty_whole_page():
    assert chosen("<html><body></body></html>") == ("whole page", [])
