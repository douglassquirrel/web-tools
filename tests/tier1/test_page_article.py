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


def test_main_is_the_article_when_there_is_no_article_tag():
    html = "<body><p>Outside.</p><main><p>Inside.</p></main></body>"
    assert chosen(html) == ("article", [("Inside.", True)])


def test_role_main_is_the_article_when_there_is_neither():
    html = "<body><p>Outside.</p><div role='main'><p>Inside.</p></div></body>"
    assert chosen(html) == ("article", [("Inside.", True)])


def test_an_article_tag_wins_over_main():
    html = "<main><p>Teaser.</p><article><p>The piece.</p></article></main>"
    assert chosen(html) == ("article", [("The piece.", True)])


def test_the_first_article_with_text_is_the_article():
    html = (
        "<article><img src=a.png></article>"
        "<article><p>First with words.</p></article>"
        "<article><p>A second story.</p></article>"
    )
    assert chosen(html) == ("article", [("First with words.", True)])


def test_a_page_with_no_text_at_all_is_an_empty_whole_page():
    assert chosen("<html><body></body></html>") == ("whole page", [])
