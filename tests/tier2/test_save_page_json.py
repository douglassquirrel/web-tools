"""save-page --json: one report per input, including the ones that were not saved."""

import json

import pytest

from tests.tier2.test_save_page_one import ARTICLE
from webtools import fetch_page, save_page
from webtools.fetch_page import Answer

URL = "https://news.example.test/story"
HTML = {"content-type": "text/html"}


@pytest.fixture
def answers(monkeypatch):
    replies = []

    def get(*args):
        if not replies:
            pytest.fail("unexpected request")
        return replies.pop(0)

    monkeypatch.setattr(fetch_page, "_get", get)
    return replies


@pytest.fixture
def into(folders):
    return "--into", folders[0], "--text-into", folders[1]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_html_gives_the_header_and_verdict_and_keeps_both_files(save, answers, folders, into):
    answers.append(Answer(200, HTML, ARTICLE))
    code, out, err = save(URL, "--name", "story", *into, "--json")
    assert (code, err) == (0, "")
    assert json.loads(out) == {
        "url": URL,
        "final_url": URL,
        "fetched_at": "2026-01-02T03:04:05Z",
        "title": "Harbour reopens",
        "status": 200,
        "scope": "article",
        "author": "Sam Reporter",
        "words": 122,
        "detail": None,
        "left_out": {
            "outside": 0, "menus": 1, "asides": 0, "header_and_footer": 1,
            "controls": 0, "hidden": 0,
        },
        "verdict": "ok",
        "warning": None,
    }
    assert (folders[0] / "story.html").read_bytes() == ARTICLE
    written = (folders[1] / "story.html.txt").read_bytes()
    assert b"detail: \nleft_out: 1 word in menus, 1 in the site's header and footer\n\n" in written

    answers.append(Answer(200, HTML, ARTICLE))
    code, out, err = save(URL, "--name", "plain", *into)
    assert (code, err) == (0, "")
    assert out == (
        f"saved {folders[0] / 'plain.html'} and {folders[1] / 'plain.html.txt'} "
        "(article, 122 words); left out: 1 word in menus, 1 in the site's header and footer\n"
    )
    assert (folders[1] / "plain.html.txt").read_bytes() == written


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_short_text_is_flagged_even_if_the_word_count_includes_forms(save, answers, into):
    body = b"<p>" + b"word " * 90 + b"</p><form><p>" + b"more " * 20 + b"</p></form>"
    answers.append(Answer(200, HTML, body))
    code, out, err = save(URL, "--name", "short", *into, "--json")
    data = json.loads(out)
    assert code == 10 and "90 words of text outside its forms" in err
    assert data["verdict"] == "ok" and data["words"] == 110
    assert data["warning"] == "short text"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_redirect_doubt_and_form_warning_survive(save, answers, into, folders):
    answers.extend([
        Answer(302, {"location": "/other"}, b""),
        Answer(200, HTML, b"<form><p>Sign here</p></form>", open_ended=True),
    ])
    code, out, err = save(URL, "--name", "form", *into, "--json")
    data = json.loads(out)
    assert code == 10 and data["verdict"] == "ok"
    assert data["warning"] == "mostly in a form"
    assert data["url"] == URL and data["final_url"].endswith("/other")
    assert data["title"] is data["author"] is None
    assert "whether all of it came" in data["detail"]
    assert "2 of its 2 words stand in a form" in data["detail"]
    assert "sent on" in err and "sign-in" in err
    assert f"detail: {data['detail']}\n" in (folders[1] / "form.html.txt").read_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_list_keeps_order_and_has_no_tally_on_stdout(save, answers, tmp_path, into, folders):
    listing = tmp_path / "list"
    listing.write_text(
        f"# first\n{URL} a\n\ninvalid\n{URL} a\n{URL}/gone b\n{URL}/pdf c\n{URL}/short d\n"
    )
    answers.extend([
        Answer(200, HTML, ARTICLE),
        Answer(404, HTML, b"<title>Gone</title>"),
        Answer(200, {"content-type": "application/pdf"}, b"%PDF-1.7"),
        Answer(200, HTML, b"<p>Loading</p>"),
    ])
    code, out, err = save("--json", "--from", listing, *into)
    assert code == 1 and save.naps == [1, 1, 1]
    reports = [json.loads(line) for line in out.splitlines()]
    assert [r["verdict"] for r in reports] == [
        "ok", "bad line", "name taken", "broken", "ok", "ok"
    ]
    assert [r["warning"] for r in reports] == [None, None, None, None, None, "short text"]
    assert "line 4" in reports[1]["detail"] and reports[1]["url"] is None
    assert reports[2]["url"] == URL and reports[2]["fetched_at"] is None
    assert reports[3]["status"] == 404 and reports[3]["words"] is None
    assert reports[4]["scope"] is reports[4]["left_out"] is None
    assert "PDF" in reports[4]["detail"]
    assert (folders[0] / "c.pdf").read_bytes() == b"%PDF-1.7"
    assert reports[5]["words"] == 1 and "JavaScript" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "answer, code, verdict, reason",
    [
        (Answer(200, HTML, b"<title>Just a moment</title>"), 3, "refused", "title"),
        (Answer(200, HTML, ARTICLE, truncated=True), 8, "over the cap", "cut short"),
        (Answer(200, HTML, b"plain words"), 6, "could not tell", "plain text"),
        (Answer(429, {"retry-after": "90"}, b""), 7, "later", "90 seconds"),
    ],
)
def test_unsaved_pages_say_why(save, answers, into, folders, answer, code, verdict, reason):
    answers.append(answer)
    got, out, err = save(URL, "--name", "x", *into, "--json")
    assert got == code and err.startswith("save-page: not saved x:")
    data = json.loads(out)
    assert data["verdict"] == verdict and reason in data["detail"]
    assert data["status"] == answer.status and data["url"] == URL
    assert data["scope"] is data["words"] is data["left_out"] is None
    assert list(folders[0].iterdir()) == [folders[1]]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_write_failure_is_not_reported_as_ok(save, answers, into, monkeypatch):
    def full(*args):
        raise save_page.WriteFailed("no space")

    answers.append(Answer(200, HTML, ARTICLE))
    monkeypatch.setattr(save_page, "_write_new", full)
    code, out, err = save(URL, "--name", "story", *into, "--json")
    data = json.loads(out)
    assert code == 9 and data["verdict"] == "write failed"
    assert "no space" in data["detail"] and "Nothing was saved" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_list_goes_on_after_an_unexpected_failure(save, answers, into, tmp_path, monkeypatch):
    listing = tmp_path / "list"
    listing.write_text(f"{URL} a\n{URL}/next b\n")
    answers.append(Answer(200, HTML, ARTICLE))
    fetch = fetch_page.fetch

    def fail_first(url, *args):
        if url == URL:
            raise RuntimeError("unexpected")
        return fetch(url, *args)

    monkeypatch.setattr(fetch_page, "fetch", fail_first)
    code, out, _ = save("--from", listing, *into, "--json")
    first, second = map(json.loads, out.splitlines())
    assert code == 1 and first["verdict"] == "failed"
    assert first["url"] == URL and "RuntimeError: unexpected" in first["detail"]
    assert second["verdict"] == "ok" and second["words"] == 122


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_possible_misreading_still_warns_but_counts_as_saved(save, answers, into, tmp_path):
    body = b"<article><h1>Heading</h1></article><p>" + b"more " * 100 + b"</p>"
    answers.extend([Answer(200, HTML, body)] * 2)
    code, out, err = save(URL, "--name", "single", *into, "--json")
    assert code == 11 and "page-text --whole" in err
    data = json.loads(out)
    assert data["verdict"] == "ok" and data["left_out"]["outside"] == 100
    assert data["warning"] == "perhaps misread"
    listing = tmp_path / "list"
    listing.write_text(f"{URL} again\n")
    code, out, err = save("--from", listing, *into, "--json")
    assert code == 0 and "page-text --whole" in err
    assert json.loads(out) == data


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_address_with_a_line_break_is_still_a_usage_error(save, answers, into):
    address = URL + "/café\u2028words"
    code, out, err = save(address, "--name", "p", *into, "--json", "--dry-run")
    assert (code, out) == (2, "")
    assert "is not one address" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_dry_run_escapes_the_address_and_fetches_nothing(save, answers, into, tmp_path):
    address = URL + "/café\u202ewords"
    code, out, err = save(address, "--name", "p", *into, "--json", "--dry-run")
    assert (code, err) == (0, "")
    assert len(out.splitlines()) == 1 and "\u202e" not in out
    data = json.loads(out)
    assert data["verdict"] == "would fetch" and data["url"] == address
    assert data["warning"] is None
    assert data["status"] is data["fetched_at"] is None
    assert "p.html" in data["detail"]

    listing = tmp_path / "list"
    listing.write_text(f"{URL} a\n{URL} b\n")
    code, out, _ = save("--from", listing, *into, "--dry-run", "--json")
    assert code == 0 and not save.naps
    assert [json.loads(line)["verdict"] for line in out.splitlines()] == ["would fetch"] * 2
