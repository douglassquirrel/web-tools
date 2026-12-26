"""save-page: a page whose words stand in a form may be a sign-in or consent page, and that is said."""
import pytest  # noqa: I001  (commit-green: for the marks)

import json

from tests.site import Answer
from webtools import page_text

COOKIES = (
    "<html><body><h1>Before you continue</h1><form action='/consent'><p>"
    + "cookies " * 150
    + "</p><button>Agree</button></form></body></html>"
)
SAID = "150 of its 153 words stand in a form: check that it is not a sign-in or consent page"


def run(save, site, folders, html, *flags):
    site.routes["/p"] = Answer(200, html.encode())
    sources, text = folders
    into = ("--into", sources, "--text-into", text)
    if flags:
        return save(*flags, *into)
    return save(site.url("/p"), "--name", "p", *into)


def header(folders):
    written = (folders[1] / "p.html.txt").read_text(encoding="utf-8")
    return written.split("\n\n")[0].splitlines()


def test_a_page_that_is_nearly_all_a_form_is_saved_said_and_exit_10(save, site, folders):
    code, out, err = run(save, site, folders, COOKIES)
    assert (code, err) == (10, f"save-page: p: {SAID}.\n")
    assert out.endswith(f"(whole page, 153 words); left out: 1 word in buttons and boxes; {SAID}\n")
    assert f"detail: {SAID}" in header(folders)


def test_in_a_list_it_is_on_the_line_and_in_the_tally(save, site, folders, tmp_path):
    listing = tmp_path / "list.txt"
    listing.write_text(f"{site.url('/p')} p\n")
    code, out, _ = run(save, site, folders, COOKIES, "--from", listing)
    lines = out.splitlines()
    assert (code, lines[-1]) == (0, "saved 1 of 1 (1 mostly in a form)")
    assert lines[0].count(SAID) == 1


def test_a_short_sign_in_page_is_told_of_as_a_form_and_not_as_javascript(save, site, folders):
    html = "<h1>Welcome</h1><form><p>Give your address to go on</p><button>Go</button></form>"
    code, _, err = run(save, site, folders, html)
    assert code == 10
    assert err.startswith("save-page: p: 6 of its 7 words stand in a form: ")


def test_a_story_with_a_small_form_is_not_told_of(save, site, folders):
    html = "<article><p>" + "words " * 150 + "</p><form><p>Your address here</p></form></article>"
    assert run(save, site, folders, html)[::2] == (0, "")
    assert "detail: " in header(folders)


def test_json_says_which_blocks_stand_in_a_form(tmp_path, capsys):
    path = tmp_path / "p.html"
    path.write_text("<p>one</p><form><p>two</p></form>")
    assert page_text.main([str(path), "--json"]) == 0
    blocks = json.loads(capsys.readouterr().out)["blocks"]
    assert [(b["text"], b["in_form"]) for b in blocks] == [("one", False), ("two", True)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_short_page_with_a_smaller_form_is_told_of_as_short(save, site, folders, tmp_path):
    html = "<article><p>" + "word " * 90 + "</p><form><p>" + "more " * 20 + "</p></form></article>"
    code, out, err = run(save, site, folders, html)
    assert (code, "stand in a form" in out + err) == (10, False)
    assert err == (
        "save-page: p has only 90 words of text outside its forms: the page may build its text with "
        "JavaScript. Check it, and save it from a browser if the text is missing.\n"
    )
    listing = tmp_path / "list.txt"
    listing.write_text(f"{site.url('/p')} q\n")
    _, out, _ = run(save, site, folders, html, "--from", listing)
    assert out.splitlines()[-1] == "saved 1 of 1 (1 with short text)"
