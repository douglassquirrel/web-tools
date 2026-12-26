"""save-page: a page that came from another address than the one asked for is said to be."""

import pytest

from tests.site import Answer, page, redirect
from webtools import save_page

LONG = "words " * 150


def run_one(save, address, folders):
    sources, text = folders
    return save(address, "--name", "src", "--into", sources, "--text-into", text)


def test_a_page_sent_on_is_saved_and_its_line_says_where_from(save, site, folders):
    site.routes["/story"] = redirect("/")
    site.routes["/"] = page(text=LONG)
    code, out, err = run_one(save, site.url("/story"), folders)
    assert (code, err) == (0, "")
    assert out.endswith(
        f"(article, 150 words); sent on to {site.url('/')}: check that it is the page\n"
    )


def test_a_pdf_sent_on_is_said_too(save, site, folders):
    site.routes["/r"] = redirect("/other.pdf")
    site.routes["/other.pdf"] = Answer(200, b"%PDF-1.4 x", {"Content-Type": "application/pdf"})
    _, out, _ = run_one(save, site.url("/r"), folders)
    assert f"sent on to {site.url('/other.pdf')}: check that it is the page" in out


def test_in_a_list_the_tally_counts_pages_sent_on_and_the_exit_code_stays(
    save, site, folders, tmp_path
):
    sources, text = folders
    site.routes["/a"] = redirect("/")
    site.routes["/"] = site.routes["/b"] = page(text=LONG)
    site.routes["/c"] = redirect("/c/")
    site.routes["/c/"] = page(text=LONG)
    listing = tmp_path / "list.txt"
    listing.write_text("".join(f"{site.url(p)} n{p[1:]}\n" for p in ("/a", "/b", "/c")))
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert (code, out.splitlines()[-1]) == (0, "saved 3 of 3 (1 sent on)")


@pytest.mark.parametrize(
    "final",
    [
        "https://news.example/story",
        "http://www.news.example/story",
        "https://www.news.example/story/",
        "https://news.example:443/story",
        "http://NEWS.example/story",
        "http://news.example:80/story#part",
    ],
)
def test_the_same_page_by_another_spelling_is_not_sent_on(final):
    assert save_page.sent_on("http://news.example/story", final) is False


def test_the_same_letters_written_as_percent_signs_are_the_same_page():
    asked, final = "http://news.example/café?q=é", "http://news.example/caf%C3%A9?q=%c3%a9"
    assert save_page.sent_on(asked, final) is False


@pytest.mark.parametrize(
    "final",
    [
        "http://news.example/",
        "http://news.example/story2",
        "http://news.example/story?from=old",
        "http://other.example/story",
        "http://news.example:8080/story",
        "http://m.news.example/story",
    ],
)
def test_another_address_is_sent_on(final):
    assert save_page.sent_on("http://news.example/story", final) is True


# What is in doubt, where the programs that read the text file and the tally see it.

ENDLESS = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n<article><p>" + LONG.encode()
NOT_KNOWN = "the site did not say how long the page is, so whether all of it came is not known"


@pytest.fixture
def endless():
    from tests.site import raw_server

    stop, address = raw_server(ENDLESS)
    yield address
    stop()


def header(folders, name="src"):
    written = (folders[1] / f"{name}.html.txt").read_text(encoding="utf-8")
    return dict(line.split(":", 1) for line in written.split("\n\n")[0].splitlines())


def test_a_doubt_is_in_the_header_of_the_text_file(save, endless, folders):
    run_one(save, endless, folders)
    assert header(folders)["detail"] == " " + NOT_KNOWN


def test_a_page_without_a_doubt_has_an_empty_detail_after_the_names_there_were(save, site, folders):
    site.routes["/p"] = page(text=LONG)
    run_one(save, site.url("/p"), folders)
    names = "url final_url fetched_at title status scope author words detail left_out"
    assert " ".join(header(folders)) == names
    assert header(folders)["detail"].strip() == ""


def test_the_tally_counts_the_pages_in_doubt(save, endless, folders, tmp_path):
    listing = tmp_path / "list.txt"
    listing.write_text(f"{endless} a\n")
    code, out, _ = save("--from", listing, "--into", folders[0], "--text-into", folders[1])
    assert (code, out.splitlines()[-1]) == (0, "saved 1 of 1 (1 in doubt)")


def test_two_names_that_differ_in_bytes_of_an_older_character_set_are_two_pages():
    assert save_page.sent_on("http://news.example/caf%E9", "http://news.example/caf%E8") is True


def test_a_host_name_in_its_own_letters_or_as_it_is_looked_up_is_the_same():
    asked, final = "http://café.example/a", "https://xn--caf-dma.example/a"
    assert save_page.sent_on(asked, final) is False


@pytest.mark.parametrize(
    "one, other, changed",
    [
        ("/?q=red%26sort%3Dnew", "/?q=red&sort=new", True),
        ("/?a%3Db", "/?a=b", True),
        ("/a%2Fb", "/a/b", True),
        ("/a%2F", "/a", True),
        ("/?a=1&b=2", "/?a=1&%62=2", False),
        ("/?q=a+b", "/?q=a%20b", False),
        ("/?q=a%2Bb", "/?q=a+b", True),
        ("/", "/?", False),
    ],
)
def test_address_escapes_preserve_path_and_query_boundaries(one, other, changed):
    host = "https://news.example"
    assert save_page.sent_on(host + one, host + other) is changed
    assert save_page.sent_on(host + other, host + one) is changed


def test_the_save_line_reports_a_changed_query_without_a_server(save, folders, monkeypatch):
    asked = "https://news.example/?q=red%26sort%3Dnew"
    final = "https://news.example/?q=red&sort=new"
    result = {
        "verdict": "ok", "truncated": False, "kind": "pdf", "detail": "", "final_url": final,
    }
    monkeypatch.setattr(save_page.fetch_page, "fetch", lambda *args: (result, b"%PDF-1.4 x"))
    code, out, err = run_one(save, asked, folders)
    assert (code, err) == (0, "")
    assert out.endswith(f"; sent on to {final}: check that it is the page\n")
    assert (folders[0] / "src.pdf").read_bytes() == b"%PDF-1.4 x"
