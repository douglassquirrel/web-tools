"""No command lets a page's or a site's control characters reach the terminal or a text file."""

import json

import pytest

from tests.site import Answer, page, redirect
from webtools import page_text

ESC = "\x1b[2J"
WORDS = "words " * 150


def controls(text):
    return [ch for ch in text if (ord(ch) < 32 and ch != "\n") or 127 <= ord(ch) < 160]


def read(tmp_path, capsys, body, *flags):
    path = tmp_path / "p.html"
    path.write_bytes(body.encode())
    code = page_text.main([str(path), *flags])
    return code, capsys.readouterr().out


def test_a_title_with_an_escape_is_shown_without_it(fetch, site):
    site.routes["/p"] = page(title=f"News{ESC}verdict")
    code, out, _ = fetch(site.url("/p"))
    assert (code, controls(out)) == (0, [])
    assert "title: News\ufffd[2Jverdict" in out.splitlines()


@pytest.mark.parametrize("header, field", [("ETag", "etag"), ("Content-Type", "content_type")])
def test_a_header_with_control_characters_is_shown_without_them(fetch, site, header, field):
    site.routes["/p"] = Answer(200, b"<html><p>words</p>", {header: f'"a{ESC}\x9b1m"'})
    _, out, _ = fetch(site.url("/p"))
    assert controls(out) == []
    assert f'{field}: "a\ufffd[2J\ufffd1m"' in out.splitlines()


def test_json_escapes_them_and_loses_nothing(fetch, site):
    site.routes["/p"] = page(headers={"ETag": f'"a{ESC}\x9b1m\x7f"'})
    _, out, _ = fetch(site.url("/p"), "--json")
    assert controls(out) == []
    assert json.loads(out)["etag"] == f'"a{ESC}\x9b1m\x7f"'


def test_a_redirect_that_turns_the_writing_round_is_shown_without_it(fetch, site):
    to = "ftp://files.example/\u202egnp.exe\u2066"
    site.routes["/a"] = redirect(to.encode().decode("latin-1"))
    _, out, err = fetch(site.url("/a"))
    for text in (out, err):
        assert "ftp://files.example/\ufffdgnp.exe\ufffd" in text
        assert controls(text) == []


def test_save_page_shows_and_writes_none(save, site, folders):
    sources, text = folders
    site.routes["/p"] = page(title=f"News{ESC}", text=f"one{ESC}two\x7f\x90 {WORDS}")
    code, out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    written = (text / "p.html.txt").read_text(encoding="utf-8")
    assert (code, controls(out + err + written)) == (0, [])
    assert "title: News\ufffd[2J" in written.splitlines()
    assert "one\ufffd[2Jtwo\ufffd\ufffd words" in written
    assert (sources / "p.html").read_bytes() == site.routes["/p"].body


def test_save_page_says_why_not_without_them(save, site, folders):
    sources, text = folders
    site.routes["/a"] = redirect("ftp://files.example/\x9b2J")
    code, _, err = save(site.url("/a"), "--name", "p", "--into", sources, "--text-into", text)
    assert (code, controls(err)) == (6, [])


def test_page_text_gives_none_in_text_links_author_or_address(tmp_path, capsys):
    body = (
        f'<html><head><title>T{ESC}</title><meta name="author" content="A{ESC}">'
        f'<link rel="canonical" href="https://a.example/{ESC}"></head>'
        f'<body><p>one{ESC} <b>bo\x01ld</b> <a href="/x{ESC}">li\x08nk</a></p></body></html>'
    )
    code, out = read(tmp_path, capsys, body)
    assert (code, controls(out)) == (0, [])
    code, out = read(tmp_path, capsys, body, "--json")
    block = json.loads(out)["blocks"][0]
    assert block["text"] == "one\ufffd[2J bo\ufffdld li\ufffdnk"
    assert block["links"] == [{"text": "li\ufffdnk", "href": "/x\ufffd[2J"}]
    assert block["styles"] == [{"style": "bold", "text": "bo\ufffdld", "start": 8}]


def test_a_control_character_written_as_a_number_is_not_given_either(tmp_path, capsys):
    _, out = read(tmp_path, capsys, "<title>a&#27;]0;x&#7;b</title><p>one&#27;[2J&#8238;two</p>")
    assert controls(out) == []
    assert "\u202e" not in out


def test_marks_that_ordinary_pages_in_hebrew_or_arabic_use_are_kept(tmp_path, capsys):
    text = "\u2067שלום\u2069 \u202bab\u202c \u200fword\u200e"
    _, out = read(tmp_path, capsys, f"<p>{text}</p>")
    assert text in out


def test_tabs_and_line_ends_are_still_spaces(tmp_path, capsys):
    _, out = read(tmp_path, capsys, "<p>one\ttwo\r\nthree\x0cfour\x85five</p>")
    assert "one two three four five" in out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("mark", ["\u2028", "\u2029"])
def test_a_site_cannot_add_a_line_to_the_header_of_the_text_file(save, site, folders, mark):
    sources, text = folders
    to = f"/a{mark}words: 999"
    site.routes["/p"] = redirect(to.encode().decode("latin-1"))
    site.routes["/a%E2%80%A" + ("8" if mark == "\u2028" else "9") + "words:%20999"] = page(
        text=WORDS
    )
    code, out, _ = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    written = (text / "p.html.txt").read_text(encoding="utf-8")
    assert code == 0
    assert [line for line in written.splitlines() if line.startswith("words:")] == ["words: 150"]
    assert mark not in out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_shows_none(fetch, save, folders, tmp_path):
    sources, text = folders
    address = "http://news.example/\x9b2J\u202e"
    _, out, _ = fetch(address, "--dry-run", "--if-none-match", '"a\x9b"')
    assert (controls(out), "\u202e" in out) == ([], False)
    into = ["--into", sources, "--text-into", text, "--dry-run"]
    _, out, _ = save(address, "--name", "p", *into)
    assert (controls(out), "\u202e" in out) == ([], False)
    listing = tmp_path / "list.txt"
    listing.write_text(f"{address} p\n", encoding="utf-8")
    _, out, _ = save("--from", listing, *into)
    assert (controls(out), "\u202e" in out) == ([], False)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_failure_nobody_foresaw_is_told_without_them(save, folders, tmp_path, monkeypatch):
    from webtools import save_page

    def fail(*_args):
        raise RuntimeError(f"at{ESC}")

    monkeypatch.setattr(save_page, "save_one", fail)
    listing = tmp_path / "list.txt"
    listing.write_text("http://news.example/a p\n")
    _, out, _ = save("--from", listing, "--into", folders[0], "--text-into", folders[1])
    assert (controls(out), "RuntimeError: at\ufffd[2J" in out) == ([], True)
