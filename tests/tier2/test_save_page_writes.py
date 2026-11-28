"""save-page: nothing half-done, and a short text flagged (PLAN.md, "save-page")."""

import os

from tests.site import page
from webtools import save_page

LONG = "words " * 150


def everything(sources):
    return sorted(str(p.relative_to(sources)) for p in sources.rglob("*"))


def test_if_the_text_cannot_be_written_the_page_is_not_left_behind(save, site, folders):
    sources, text = folders
    site.routes["/p"] = page(text=LONG)
    os.chmod(text, 0o500)
    try:
        code, out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    finally:
        os.chmod(text, 0o700)
    assert (code, out) == (9, "")
    assert everything(sources) == ["text"]
    assert "could not write" in err and "p.html.txt" in err
    assert "nothing was left" in err and "Traceback" not in err


def test_if_the_page_cannot_be_written_nothing_is_written(save, site, folders):
    sources, text = folders
    site.routes["/p"] = page(text=LONG)
    os.chmod(sources, 0o500)
    try:
        code, _out, err = save(
            site.url("/p"), "--name", "p", "--into", sources, "--text-into", text
        )
    finally:
        os.chmod(sources, 0o700)
    assert code == 9
    assert "could not write" in err and "p.html" in err
    assert everything(sources) == ["text"]


def test_a_file_that_appears_while_fetching_is_not_written_over(save, site, folders, monkeypatch):
    sources, text = folders
    site.routes["/p"] = page(text=LONG)
    real = save_page.fetch_page.fetch

    def fetch_then_someone_writes(*args, **kwargs):
        got = real(*args, **kwargs)
        (sources / "p.html").write_bytes(b"someone else's")
        return got

    monkeypatch.setattr(save_page.fetch_page, "fetch", fetch_then_someone_writes)
    code, _out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert code == 9
    assert (sources / "p.html").read_bytes() == b"someone else's"
    assert not (text / "p.html.txt").exists()
    assert "already exists" in err


def test_a_page_with_little_text_is_saved_with_a_warning_and_its_own_exit_code(save, site, folders):
    sources, text = folders
    site.routes["/js"] = page(text="Loading, please wait")
    code, out, err = save(site.url("/js"), "--name", "js", "--into", sources, "--text-into", text)
    assert code == 10
    assert (sources / "js.html").exists() and (text / "js.html.txt").exists()
    assert "words: 3" in (text / "js.html.txt").read_text(encoding="utf-8")
    assert out.startswith("saved ")
    assert err == (
        "save-page: js has only 3 words of text: the page may build its text with JavaScript. "
        "Check it, and save it from a browser if the text is missing.\n"
    )


def test_ninety_nine_words_is_short_and_a_hundred_is_not(save, site, folders):
    sources, text = folders
    site.routes["/a"] = page(text="w " * 99)
    site.routes["/b"] = page(text="w " * 100)
    assert save(site.url("/a"), "--name", "a", "--into", sources, "--text-into", text)[0] == 10
    assert save(site.url("/b"), "--name", "b", "--into", sources, "--text-into", text)[0] == 0
