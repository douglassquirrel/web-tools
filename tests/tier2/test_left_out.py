"""page-text and save-page say how many words they left out, and where they stood."""

import json

import pytest

from tests.site import Answer
from webtools import page_text

STORY = (
    "<html><body><nav>Home News</nav><article><h1>Harbour</h1><p>"
    + "words " * 109
    + "</p></article>"
    "<div><p>" + "more " * 300 + "</p></div><footer>By us</footer></body></html>"
)
SAID = "300 words outside the article, 2 in menus, 2 in the site's header and footer"
NONE = {
    "outside": 0,
    "menus": 0,
    "asides": 0,
    "header_and_footer": 0,
    "controls": 0,
    "hidden": 0,
}


@pytest.fixture
def read(tmp_path, capsys):
    def run(html, *flags):
        path = tmp_path / "p.html"
        path.write_text(html)
        assert page_text.main([str(path), *flags]) == 0
        return capsys.readouterr().out

    return run


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_header_says_it_after_the_lines_there_were(read):
    header = read(STORY).split("\n\n")[0].splitlines()
    assert [line.split(":")[0] for line in header] == [
        "url",
        "title",
        "author",
        "scope",
        "left_out",
    ]
    assert header[-1] == f"left_out: {SAID}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_header_line_is_empty_when_nothing_was_left_out(read):
    assert "left_out: \n" in read("<p>only this</p>")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_json_gives_the_counts_beside_the_names_there_were(read):
    data = json.loads(read(STORY, "--json"))
    assert list(data) == ["url", "title", "author", "scope", "left_out", "blocks"]
    assert data["left_out"] == {**NONE, "outside": 300, "menus": 2, "header_and_footer": 2}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_whole_nothing_is_outside(read):
    assert json.loads(read(STORY, "--json", "--whole"))["left_out"]["outside"] == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_word_is_one_word(read):
    assert "left_out: 1 word in menus\n" in read("<nav>Home</nav><p>text</p>")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_every_place_has_its_words(read):
    html = (
        "<aside>a</aside><button>b</button><p hidden>c</p><main><p>text here</p></main><p>out</p>"
    )
    said = "1 word outside the main part, 1 in asides, 1 in buttons and boxes, 1 hidden"
    assert f"left_out: {said}\n" in read(html)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_save_page_says_it_on_its_line_and_in_the_text_file(save, site, folders):
    sources, text = folders
    site.routes["/p"] = Answer(200, STORY.encode())
    code, out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert (code, err) == (0, "")
    assert out.endswith(f"(article, 110 words); left out: {SAID}\n")
    header = (text / "p.html.txt").read_text(encoding="utf-8").split("\n\n")[0].splitlines()
    assert header[-2:] == ["detail: ", f"left_out: {SAID}"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_page_all_in_one_form_is_saved_whole(save, site, folders):
    sources, text = folders
    body = (
        "<html><body><form><p>" + "words " * 150 + "</p><button>Send</button></form></body></html>"
    )
    site.routes["/p"] = Answer(200, body.encode())
    code, out, _ = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert (code, "(whole page, 150 words); left out: 1 word in buttons and boxes" in out) == (
        0,
        True,
    )
