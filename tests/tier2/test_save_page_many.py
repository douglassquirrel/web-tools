"""save-page --from: many pages in one run (PLAN.md, "save-page")."""

import pytest

from tests.site import page, redirect

LONG = "words " * 150


def write_list(tmp_path, text):
    path = tmp_path / "list.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_list_with_a_bad_line_and_a_refused_page_saves_the_others_and_tallies(
    save, site, folders, tmp_path
):
    sources, text = folders
    site.routes["/a"] = page(text=LONG)
    site.routes["/b"] = page(title="Just a moment...")
    site.routes["/c"] = page(text=LONG)
    listing = write_list(
        tmp_path,
        "# sources for chapter 3\n"
        f"{site.url('/a')} alpha\n"
        "\n"
        "just-one-word\n"
        f"{site.url('/b')}   beta\n"
        f"{site.url('/c')}\tgamma\n",
    )
    code, out, err = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 1
    assert err == ""
    assert out.splitlines() == [
        f"saved {sources / 'alpha.html'} and {text / 'alpha.html.txt'} (article, 150 words)",
        "line 4: not saved: expected an address and a name, got 'just-one-word'",
        "not saved beta: refused (title). Nothing was saved; save it from a browser if it is needed.",
        f"saved {sources / 'gamma.html'} and {text / 'gamma.html.txt'} (article, 150 words)",
        "saved 2 of 4; not saved 2: bad line 1, refused 1",
    ]
    assert sorted(p.name for p in sources.iterdir()) == ["alpha.html", "gamma.html", "text"]


def test_a_list_that_all_saves_exits_0(save, site, folders, tmp_path):
    sources, text = folders
    site.routes["/a"] = page(text=LONG)
    listing = write_list(tmp_path, f"{site.url('/a')} alpha\n")
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 0
    assert out.splitlines()[-1] == "saved 1 of 1"


def test_a_short_text_is_saved_and_counted_in_the_tally(save, site, folders, tmp_path):
    sources, text = folders
    site.routes["/s"] = page(text="Loading")
    listing = write_list(tmp_path, f"{site.url('/s')} short\n")
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 0
    lines = out.splitlines()
    assert lines[0].endswith("(article, 1 words); short text: check it in a browser")
    assert lines[-1] == "saved 1 of 1 (1 with short text)"


def test_a_name_used_twice_is_saved_once_and_then_refused(save, site, folders, tmp_path):
    sources, text = folders
    site.routes["/a"] = page(text=LONG)
    listing = write_list(tmp_path, f"{site.url('/a')} same\n{site.url('/a')} same\n")
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 1
    assert f"not saved same: {sources / 'same.html'} already exists" in out
    assert out.splitlines()[-1] == "saved 1 of 2; not saved 1: name taken 1"


def test_a_bad_address_or_name_on_a_line_is_a_bad_line_and_the_run_goes_on(
    save, site, folders, tmp_path
):
    sources, text = folders
    site.routes["/a"] = page(text=LONG)
    listing = write_list(
        tmp_path, f"ftp://f.example.test/x one\nhttps://x.example.test/ .dot\n{site.url('/a')} ok\n"
    )
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    lines = out.splitlines()
    assert code == 1
    assert lines[0].startswith("line 1: not saved: ") and "only http and https" in lines[0]
    assert lines[1].startswith("line 2: not saved: ") and "plain file name" in lines[1]
    assert lines[-1] == "saved 1 of 3; not saved 2: bad line 2"


def test_a_list_that_is_not_there_is_a_usage_error(save, folders, tmp_path):
    sources, text = folders
    code, _out, err = save("--from", tmp_path / "none.txt", "--into", sources, "--text-into", text)
    assert code == 2
    assert "none.txt cannot be read" in err


def test_an_address_and_from_together_are_a_usage_error(save, folders, tmp_path):
    sources, text = folders
    listing = write_list(tmp_path, "")
    code, _out, err = save(
        "https://x.example.test/", "--from", listing, "--into", sources, "--text-into", text
    )
    assert code == 2 and "not both" in err


def test_name_with_from_is_a_usage_error(save, folders, tmp_path):
    sources, text = folders
    listing = write_list(tmp_path, "")
    code, _out, err = save("--from", listing, "--name", "x", "--into", sources, "--text-into", text)
    assert code == 2 and "--name" in err


def test_neither_an_address_nor_a_list_is_a_usage_error(save, folders):
    sources, text = folders
    code, _out, err = save("--into", sources, "--text-into", text)
    assert code == 2 and "--from" in err


# Settled 12: in a list, a pause of 1 second before a page from the host just fetched.


def test_a_pause_comes_between_pages_from_the_same_host(save, site, folders, tmp_path):
    sources, text = folders
    for p in ("a", "b", "c"):
        site.routes[f"/{p}"] = page(text=LONG)
    listing = write_list(
        tmp_path, f"{site.url('/a')} a\nnot a pair\n{site.url('/b')} b\n{site.url('/c')} c\n"
    )
    save("--from", listing, "--into", sources, "--text-into", text)
    assert save.naps == [1, 1]


def test_no_pause_before_the_first_page_or_after_a_page_from_another_host(
    save, site, folders, tmp_path
):
    from webtools.save_page import same_host

    assert same_host(None, site.url("/a")) is False
    assert same_host("https://en.wikipedia.org/a", "https://EN.wikipedia.org/b") is True
    assert same_host("https://en.wikipedia.org/a", "https://news.example.test/b") is False
    sources, text = folders
    site.routes["/a"] = page(text=LONG)
    save(site.url("/a"), "--name", "a", "--into", sources, "--text-into", text)
    assert save.naps == []


def test_a_dry_run_list_does_not_pause(save, site, folders, tmp_path):
    sources, text = folders
    listing = write_list(tmp_path, f"{site.url('/a')} a\n{site.url('/b')} b\n")
    save("--from", listing, "--into", sources, "--text-into", text, "--dry-run")
    assert save.naps == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_list_goes_on_past_a_malformed_address_and_a_malformed_redirect(
    save, site, folders, tmp_path
):
    sources, text = folders
    site.routes["/moved"] = redirect("http://[::1/")
    site.routes["/good"] = page(text="words " * 150)
    listing = tmp_path / "list.txt"
    listing.write_text(
        f"http://[::1 first\nhttp://a..b/ second\n{site.url('/moved')} third\n"
        f"{site.url('/good')} fourth\n"
    )
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 1
    assert (sources / "fourth.html").exists()
    assert "saved 1 of 4" in out
