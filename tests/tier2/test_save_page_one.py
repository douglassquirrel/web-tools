"""save-page: one page kept as a source, with its text (PLAN.md, "save-page")."""

from tests.site import Answer

WORDS = " ".join(["word"] * 120)
ARTICLE = (
    "<!DOCTYPE html><html><head><title>Harbour reopens</title>"
    "<meta name='author' content='Sam Reporter'></head><body>"
    "<nav><a href='/'>Home</a></nav>"
    f"<article><h1>Harbour reopens</h1><p>{WORDS}</p></article>"
    "<footer><p>Footer.</p></footer></body></html>"
).encode()


def test_an_article_page_is_saved_as_served_with_its_text_beside_it(save, site, folders):
    sources, text = folders
    site.routes["/story"] = Answer(200, ARTICLE)
    code, out, err = save(
        site.url("/story"), "--name", "harbour", "--into", sources, "--text-into", text
    )
    assert (code, err) == (0, "")
    assert (sources / "harbour.html").read_bytes() == ARTICLE
    assert (text / "harbour.html.txt").read_text(encoding="utf-8") == (
        f"url: {site.url('/story')}\n"
        f"final_url: {site.url('/story')}\n"
        "fetched_at: 2026-01-02T03:04:05Z\n"
        "title: Harbour reopens\n"
        "status: 200\n"
        "scope: article\n"
        "author: Sam Reporter\n"
        "words: 122\n"
        "detail: \n"
        "left_out: 1 word in menus, 1 in the site's header and footer\n"
        "\n"
        "# Harbour reopens\n"
        "\n"
        f"{WORDS}\n"
    )
    assert out == (
        f"saved {sources / 'harbour.html'} and {text / 'harbour.html.txt'} (article, 122 words); "
        "left out: 1 word in menus, 1 in the site's header and footer\n"
    )
    assert sorted(p.name for p in sources.rglob("*")) == [
        "harbour.html",
        "harbour.html.txt",
        "text",
    ]


def test_a_page_with_no_article_mark_is_kept_as_the_whole_page(save, site, folders):
    sources, text = folders
    site.routes["/p"] = Answer(200, f"<html><body><div><p>{WORDS}</p></div></body></html>".encode())
    code, _out, _err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert code == 0
    header = (text / "p.html.txt").read_text(encoding="utf-8").split("\n\n")[0]
    assert "scope: whole page" in header.splitlines()
    assert "title: " in header.splitlines() and "author: " in header.splitlines()


def test_the_text_is_read_with_the_character_set_the_site_gave(save, site, folders):
    sources, text = folders
    body = ("<p>Café " + WORDS + "</p>").encode("latin-1")
    site.routes["/l"] = Answer(200, body, {"Content-Type": "text/html; charset=ISO-8859-1"})
    save(site.url("/l"), "--name", "l", "--into", sources, "--text-into", text)
    assert "Café word" in (text / "l.html.txt").read_text(encoding="utf-8")
    assert (sources / "l.html").read_bytes() == body
