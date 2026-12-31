"""page-text: the command (PLAN.md, "page-text")."""

import json
import os
import subprocess
import unicodedata
from pathlib import Path

import pytest

from webtools import page_text

COMMAND = Path(__file__).resolve().parents[2] / "page-text"
MAC_PATH = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp")}

STORY = """<!DOCTYPE html><html><head><title>The story | Example News</title>
<meta name="author" content="Ann Writer">
<link rel="canonical" href="https://news.example.test/story">
</head><body>
<header><p>Example News</p></header>
<nav><ul><li><a href="/">Home</a></li><li><a href="/world">World</a></li></ul></nav>
<div class="advert"><p>Buy a boat today.</p></div>
<article>
<h1>The story</h1>
<p>It began with <a href="https://source.example.test/report">a report</a>.</p>
<h2>What happened</h2>
<ul><li>First thing</li><li>Second thing</li></ul>
<h3>Said</h3>
<blockquote><p>We did not expect it.</p></blockquote>
</article>
<footer><p>Copyright Example News.</p></footer>
</body></html>"""


@pytest.fixture
def run(capsys):
    def run(*argv):
        code = page_text.main([str(a) for a in argv])
        out, err = capsys.readouterr()
        return code, out, err

    return run


@pytest.fixture
def story(tmp_path):
    path = tmp_path / "story.html"
    path.write_text(STORY, encoding="utf-8")
    return path


def test_a_page_with_an_article_gives_the_header_and_the_article_text(run, story):
    code, out, err = run(story)
    assert (code, err) == (0, "")
    assert out == (
        "url: https://news.example.test/story\n"
        "title: The story | Example News\n"
        "author: Ann Writer\n"
        "scope: article\n"
        "left_out: 4 words outside the article, 2 in menus, 5 in the site's header and footer\n"
        "\n"
        "# The story\n"
        "\n"
        "It began with a report.\n"
        "\n"
        "## What happened\n"
        "\n"
        "- First thing\n"
        "\n"
        "- Second thing\n"
        "\n"
        "### Said\n"
        "\n"
        "> We did not expect it.\n"
    )


def test_whole_keeps_the_menu_the_advert_and_says_whole_page(run, story):
    code, out, _ = run(story, "--whole")
    assert code == 0
    assert "scope: whole page\n" in out
    assert "Buy a boat today." in out
    assert "# The story" in out
    assert "Home" not in out  # the menu is still not reading matter


def test_a_page_with_no_article_gives_the_whole_page_and_says_so(run, tmp_path):
    path = tmp_path / "plain.html"
    path.write_text("<html><body><h1>Notes</h1><p>One.</p></body></html>", encoding="utf-8")
    _code, out, _ = run(path)
    assert (
        out == "url: \ntitle: Notes\nauthor: \nscope: whole page\nleft_out: \n\n# Notes\n\nOne.\n"
    )


def test_the_url_flag_wins_over_the_canonical_link(run, story):
    _, out, _ = run(story, "--url", "https://given.example.test/x")
    assert out.startswith("url: https://given.example.test/x\n")


def test_og_url_is_the_address_when_there_is_no_canonical_link(run, tmp_path):
    path = tmp_path / "og.html"
    path.write_text(
        "<head><meta property='og:url' content='https://og.example.test/p'></head><p>x</p>",
        encoding="utf-8",
    )
    _, out, _ = run(path)
    assert out.startswith("url: https://og.example.test/p\n")


def test_json_gives_the_header_and_typed_blocks_with_links(run, story):
    code, out, _ = run(story, "--json")
    result = json.loads(out)
    assert code == 0
    assert {k: result[k] for k in ("url", "title", "author", "scope")} == {
        "url": "https://news.example.test/story",
        "title": "The story | Example News",
        "author": "Ann Writer",
        "scope": "article",
    }
    assert result["blocks"][:2] == [
        {
            "kind": "heading",
            "level": 1,
            "text": "The story",
            "links": [],
            "in_article": True,
            "in_form": False,
            "styles": [],
        },
        {
            "kind": "paragraph",
            "text": "It began with a report.",
            "links": [
                {
                    "text": "a report",
                    "href": "https://source.example.test/report",
                    "absolute_url": "https://source.example.test/report",
                }
            ],
            "in_article": True,
            "in_form": False,
            "styles": [],
        },
    ]
    assert [b["kind"] for b in result["blocks"]] == [
        "heading",
        "paragraph",
        "heading",
        "list item",
        "list item",
        "heading",
        "quote",
    ]


@pytest.mark.parametrize(
    "flags, canonical, expected",
    [
        (["--url", "https://given.test/one/page"], True, "https://given.test/one/next"),
        ([], True, "https://canonical.test/two/next"),
        ([], False, "https://og.test/three/next"),
    ],
)
def test_json_resolves_links_from_the_header_url(run, tmp_path, flags, canonical, expected):
    path = tmp_path / "story.html"
    link = '<link rel="canonical" href="https://canonical.test/two/page">' if canonical else ""
    path.write_text(
        f'<head>{link}<meta property="og:url" content="https://og.test/three/page"></head>'
        '<p><a href="next">Next</a></p><article><h1>Story</h1></article>'
    )
    code, out, err = run(path, "--json", "--whole", *flags)
    assert (code, err) == (0, "")
    assert json.loads(out)["blocks"][0]["links"] == [
        {"text": "Next", "href": "next", "absolute_url": expected}
    ]


@pytest.mark.parametrize(
    "base, expected",
    [
        (" ../maps/ ", "https://site.test/news/maps/pier#north"),
        ("https://other.test/ports/", "https://other.test/ports/pier#north"),
        ("", "https://site.test/news/local/pier#north"),
        ("http://[::1", None),
    ],
)
def test_json_resolves_links_from_the_first_base_with_an_href(run, tmp_path, base, expected):
    path = tmp_path / "links.html"
    path.write_text(
        f'<head><base target="_blank"><base href="{base}"><base href="/later/"></head>'
        '<p><a href="pier#north">Pier</a></p>'
    )
    url = "https://site.test/news/local/story"
    code, out, err = run(path, "--json", "--url", url)
    assert (code, err) == (0, "")
    result = json.loads(out)
    assert result["url"] == url
    assert result["blocks"][0]["links"] == [
        {"text": "Pier", "href": "pier#north", "absolute_url": expected}
    ]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("tag", ["svg", "math", "template"])
def test_json_passes_over_a_base_inside_a_drawing_formula_or_template(run, tmp_path, tag):
    path = tmp_path / "links.html"
    path.write_text(
        f'<{tag}><base href="https://elsewhere.test/"></{tag}>'
        '<base href="/own/"><p><a href="pier">Pier</a></p>'
    )
    code, out, err = run(path, "--json", "--url", "https://site.test/news/story")
    assert (code, err) == (0, "")
    # The last block: a formula leaves a block of its own before it.
    assert json.loads(out)["blocks"][-1]["links"] == [
        {"text": "Pier", "href": "pier", "absolute_url": "https://site.test/own/pier"}
    ]


def test_json_keeps_each_href_beside_its_absolute_url(run, tmp_path):
    path = tmp_path / "links.html"
    addresses = [
        ("../news?a=1#top", "https://site.test/news?a=1#top"),
        ("/home", "https://site.test/home"),
        ("//other.test/x", "https://other.test/x"),
        ("?new", "https://site.test/dir/page?new"),
        ("#note", "https://site.test/dir/page?old#note"),
        ("mailto:editor@site.test", "mailto:editor@site.test"),
        ("", None),
        ("http://[::1", None),
        ("https:///missing", None),
        ("//:80", None),
        ("//bad host/x", None),
        ("https://a..b/", None),
        ("//other.test:bad/x", None),
        (" next ", "https://site.test/dir/next"),
    ]
    path.write_text("<p>" + "".join(f'<a href="{h}">Read</a>' for h, _ in addresses) + "</p>")
    code, out, err = run(path, "--json", "--url", "https://site.test/dir/page?old")
    assert (code, err) == (0, "")
    assert json.loads(out)["blocks"][0]["links"] == [
        {"text": "Read", "href": href, "absolute_url": url} for href, url in addresses
    ]


@pytest.mark.parametrize("url", [None, "/relative", "https://[::1", "https://site.test:bad"])
def test_json_without_a_usable_page_address_leaves_absolute_urls_null(run, tmp_path, url):
    path = tmp_path / "links.html"
    path.write_text('<p><a href="next">Next</a> <a href="https://other.test/">Away</a></p>')
    flags = ["--url", url] if url else []
    code, out, err = run(path, "--json", *flags)
    assert (code, err) == (0, "")
    result = json.loads(out)
    assert result["url"] == url
    assert result["blocks"][0]["links"] == [
        {"text": "Next", "href": "next", "absolute_url": None},
        {"text": "Away", "href": "https://other.test/", "absolute_url": None},
    ]


def test_json_with_whole_marks_what_is_outside_the_article(run, story):
    _, out, _ = run(story, "--json", "--whole")
    blocks = json.loads(out)["blocks"]
    assert blocks[0] == {
        "kind": "paragraph",
        "text": "Buy a boat today.",
        "links": [],
        "in_article": False,
        "in_form": False,
        "styles": [],
    }
    assert json.loads(out)["scope"] == "whole page"


def test_json_holds_the_same_text_as_the_plain_output_block_for_block(run, story):
    _, plain, _ = run(story)
    _, out, _ = run(story, "--json")
    blocks = json.loads(out)["blocks"]
    marks = {"heading": None, "list item": "- ", "quote": "> ", "paragraph": ""}
    rendered = [
        ("#" * b["level"] + " " if b["kind"] == "heading" else marks[b["kind"]]) + b["text"]
        for b in blocks
    ]
    assert plain.split("\n\n", 1)[1].rstrip("\n").split("\n\n") == rendered


def test_no_author_and_no_address_are_null_in_json(run, tmp_path):
    path = tmp_path / "bare.html"
    path.write_text("<p>Just this.</p>", encoding="utf-8")
    result = json.loads(run(path, "--json")[1])
    assert (result["url"], result["title"], result["author"]) == (None, None, None)


def test_a_latin1_page_declared_in_its_meta_tag_is_read(run, tmp_path):
    path = tmp_path / "latin.html"
    path.write_bytes(b'<meta charset="ISO-8859-1"><p>Caf\xe9 cr\xe8me</p>')
    assert run(path)[1].endswith("Café crème\n")


@pytest.mark.parametrize("name", ["UTF-16LE", "utf-16-be", "UTF-16"])
def test_charset_reads_a_utf_16_page_without_a_byte_order_mark(run, tmp_path, name):
    path = tmp_path / "story.html"
    html = "<title>Café</title><p>Thé à la menthe</p>"
    path.write_bytes(html.encode("utf-16-le" if name == "UTF-16" else name))
    code, out, err = run(path, "--charset", name)
    assert (code, err) == (0, "")
    assert "title: Café\n" in out
    assert out.endswith("\n\nThé à la menthe\n")


def test_charset_overrides_meta_for_the_header_and_json_blocks(run, tmp_path):
    path = tmp_path / "story.html"
    path.write_bytes(b'<meta charset="utf-8"><h1>Caf\xe9</h1><p>\x801</p>')
    code, out, err = run("--charset", "latin1", path, "--json")
    assert (code, err) == (0, "")
    result = json.loads(out)
    assert result["title"] == "Café"
    assert [block["text"] for block in result["blocks"]] == ["Café", "€1"]


def test_charset_takes_precedence_over_a_misleading_byte_order_mark(run, tmp_path):
    path = tmp_path / "story.html"
    # The first two bytes of the UTF-32LE mark alone would suggest UTF-16LE.
    path.write_bytes("\ufeff<p>Café</p>".encode("utf-32-le"))
    code, out, err = run(path, "--charset", "UTF-32LE")
    assert (code, err) == (0, "")
    assert out.split("\n\n", 1)[1] == "Café\n"


def test_charset_keeps_the_replacement_for_unreadable_bytes(run, tmp_path):
    path = tmp_path / "story.html"
    path.write_bytes(b"<meta charset=latin1><p>Bad \xff byte</p>")
    code, out, err = run(path, "--charset", "utf-8")
    assert (code, err) == (0, "")
    assert out.endswith("Bad � byte\n")


@pytest.mark.parametrize("name", ["unknown-set", "", "hex", "idna", "utf-8;", "utf-8\udcff"])
def test_an_unknown_or_unsuitable_charset_is_a_usage_error_before_reading(run, tmp_path, name):
    code, out, err = run(tmp_path / "missing.html", "--charset", name)
    assert (code, out) == (2, "")
    assert err.startswith("page-text: ") and "--charset" in err and repr(name) in err
    assert "unknown" in err and "Traceback" not in err


def test_charset_does_not_turn_a_pdf_into_html(run, tmp_path):
    path = tmp_path / "story.pdf"
    path.write_bytes(b"%PDF-1.7\n" + "<p>Words</p>".encode("utf-16-le"))
    code, out, err = run(path, "--charset", "UTF-16LE")
    assert (code, out) == (4, "")
    assert "seems to be a PDF" in err


def test_bytes_that_are_not_utf8_still_give_text(run, tmp_path):
    path = tmp_path / "bad.html"
    path.write_bytes(b"<p>Good \xff\xfe bytes</p>")
    code, out, _ = run(path)
    assert code == 0
    assert out.endswith("Good �� bytes\n")


def test_a_file_name_with_spaces_quotes_and_decomposed_accents_is_read(run, tmp_path):
    name = unicodedata.normalize("NFD", 'café "it\'s" $x.html')
    path = tmp_path / name
    path.write_text("<p>Named.</p>", encoding="utf-8")
    assert run(path)[1].endswith("Named.\n")


def test_a_file_that_is_not_there_is_refused(run, tmp_path):
    code, out, err = run(tmp_path / "missing.html")
    assert (code, out) == (3, "")
    assert err == f"page-text: {tmp_path / 'missing.html'} is not there: check the name.\n"


def test_a_folder_is_refused(run, tmp_path):
    code, _, err = run(tmp_path)
    assert code == 3
    assert "is a folder" in err


def test_a_file_that_cannot_be_read_is_refused(run, tmp_path):
    path = tmp_path / "locked.html"
    path.write_text("<p>x</p>", encoding="utf-8")
    os.chmod(path, 0)
    try:
        code, _, err = run(path)
    finally:
        os.chmod(path, 0o600)
    assert code == 3
    assert "cannot be read" in err and "Traceback" not in err


@pytest.mark.parametrize(
    "content, seems",
    [
        (b"%PDF-1.7\n...", "a PDF"),
        (b"\x89PNG\r\n\x1a\n...", "an image"),
        (b"\xff\xd8\xff\xe0...", "an image"),
        (b"GIF89a...", "an image"),
        (b"PK\x03\x04...", "a zip file (an epub, or a Word file, perhaps)"),
        (b"some\x00binary", "binary data"),
        (b"Just some plain words, no markup at all.", "plain text"),
        (b"", "empty"),
    ],
)
def test_a_file_that_is_not_html_is_refused_saying_what_it_seems_to_be(
    run, tmp_path, content, seems
):
    path = tmp_path / "thing.html"
    path.write_bytes(content)
    code, out, err = run(path)
    assert (code, out) == (4, "")
    assert err == f"page-text: {path} seems to be {seems}; page-text reads HTML only.\n"


def test_no_file_is_a_usage_error(run):
    code, _, err = run()
    assert code == 2
    assert "usage: page-text" in err


def test_help_explains_the_output_and_exit_codes(run):
    code, out, _ = run("--help")
    assert code == 0
    for words in [
        "--whole",
        "--json",
        "--url",
        "--charset NAME",
        '"article"',
        '"main"',
        '"whole page"',
        "headline",
        "styles (bold runs",
        "absolute_url",
        "  3 ",
        "  4 ",
    ]:
        assert words in out


def test_stopping_with_control_c_is_a_plain_message(run, story, monkeypatch):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(page_text, "read_page", interrupted)
    code, _, err = run(story)
    assert (code, err) == (130, "page-text: stopped.\n")


def program(*argv, cwd):
    return subprocess.run(
        [str(COMMAND), *map(str, argv)],
        cwd=cwd,
        env=MAC_PATH,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_the_command_runs_under_the_macs_own_python_from_any_folder(story, tmp_path):
    done = program(story, cwd=tmp_path)
    assert done.returncode == 0
    assert "# The story" in done.stdout


def test_the_command_refuses_a_pdf_without_a_traceback(tmp_path):
    path = tmp_path / "r.pdf"
    path.write_bytes(b"%PDF-1.4")
    done = program(path, cwd=tmp_path)
    assert done.returncode == 4
    assert "seems to be a PDF" in done.stderr and "Traceback" not in done.stderr


def test_json_gives_each_blocks_bold_runs_and_plain_output_is_unchanged(run, tmp_path):
    path = tmp_path / "talk.html"
    path.write_text(
        "<article><p><strong>Robin</strong>: Welcome back.</p>"
        "<p>Editor's Note: <b>read this</b>.</p><p>No bold.</p></article>",
        encoding="utf-8",
    )
    blocks = json.loads(run(path, "--json")[1])["blocks"]
    assert [b["styles"] for b in blocks] == [
        [{"style": "bold", "text": "Robin", "start": 0}],
        [{"style": "bold", "text": "read this", "start": 15}],
        [],
    ]
    assert run(path)[1].split("\n\n", 1)[1] == (
        "Robin: Welcome back.\n\nEditor's Note: read this.\n\nNo bold.\n"
    )


@pytest.mark.parametrize("shortened", [["--js"], ["--who"], ["--ur", "https://example.test/"]])
def test_a_shortened_flag_is_refused(run, tmp_path, shortened):
    saved = tmp_path / "story.html"
    saved.write_text(STORY, encoding="utf-8")
    code, out, err = run(str(saved), *shortened)
    assert (code, out) == (2, "")
    assert f"unrecognized arguments: {shortened[0]}" in err


def test_a_packed_file_is_refused_saying_so(tmp_path, capsys):
    from webtools import page_text

    path = tmp_path / "p.html"
    path.write_bytes(b"\x1f\x8b\x08" + b"words <p> " * 50)
    assert page_text.main([str(path)]) == 4
    assert "seems to be packed (gzip); page-text reads HTML only" in capsys.readouterr().err


def test_a_utf_16_page_that_save_page_would_keep_is_read(tmp_path, capsys):
    from webtools import page_text

    path = tmp_path / "p.html"
    path.write_bytes("\ufeff<html><body><p>Harbour words</p></body></html>".encode("utf-16-le"))
    assert page_text.main([str(path)]) == 0
    assert "Harbour words" in capsys.readouterr().out


def test_a_utf_16_page_that_does_not_show_it_is_refused_and_not_misread(tmp_path, capsys):
    from webtools import page_text

    path = tmp_path / "p.html"
    path.write_bytes("<html><body><p>Harbour words</p></body></html>".encode("utf-16-le"))
    assert page_text.main([str(path)]) == 4
    assert "binary data" in capsys.readouterr().err
