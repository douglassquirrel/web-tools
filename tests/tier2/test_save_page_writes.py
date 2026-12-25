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


# Settled 9: a part taken that is short, on a page that is not, is "perhaps misread" (exit 11).

CARD_AND_STORY = (
    "<html><body><article><p>A card for another story.</p></article>"
    f"<div><p>{LONG}</p></div></body></html>"
).encode()


def test_a_short_part_on_a_long_page_is_saved_as_perhaps_misread_with_exit_11(save, site, folders):
    from tests.site import Answer

    sources, text = folders
    site.routes["/m"] = Answer(200, CARD_AND_STORY)
    code, out, err = save(site.url("/m"), "--name", "m", "--into", sources, "--text-into", text)
    assert code == 11
    assert out.startswith("saved ") and (text / "m.html.txt").exists()
    assert err == (
        "save-page: m may be misread: the part taken (article) holds 5 words, but the whole page "
        "has 155. Check it; page-text --whole gives the whole page.\n"
    )


def test_a_short_part_on_a_page_short_throughout_is_still_exit_10(save, site, folders):
    from tests.site import Answer

    sources, text = folders
    body = b"<article><p>one two</p></article><p>three four five six seven eight nine</p>"
    site.routes["/s"] = Answer(200, body)
    code, _out, err = save(site.url("/s"), "--name", "s", "--into", sources, "--text-into", text)
    assert code == 10
    assert "JavaScript" in err


def test_a_long_page_less_than_three_times_the_part_is_not_misread(save, site, folders):
    from tests.site import Answer

    sources, text = folders
    body = ("<article><p>" + "a " * 50 + "</p></article><p>" + "b " * 99 + "</p>").encode()
    site.routes["/n"] = Answer(200, body)
    code, _out, _err = save(site.url("/n"), "--name", "n", "--into", sources, "--text-into", text)
    assert code == 10


def test_in_a_list_a_misread_page_is_said_and_counted(save, site, folders, tmp_path):
    from tests.site import Answer

    sources, text = folders
    site.routes["/m"] = Answer(200, CARD_AND_STORY)
    listing = tmp_path / "list.txt"
    listing.write_text(f"{site.url('/m')} m\n", encoding="utf-8")
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    lines = out.splitlines()
    assert code == 0
    assert lines[0].endswith(
        "(article, 5 words); left out: 150 words outside the article; "
        "perhaps misread: the whole page has 155 words; try page-text --whole"
    )
    assert lines[-1] == "saved 1 of 1 (1 perhaps misread)"
