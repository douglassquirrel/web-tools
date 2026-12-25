"""The commands on odd pages, addresses and folders: a plain message or a saved page, no traceback."""

import json
import os

import pytest

from tests.site import Answer, page
from webtools import fetch_page, page_text, save_page

LONG = "words " * 150
ODD = {
    "section": Answer(200, f"<html><p>{LONG}</p><![ if IE]><p>end</p></html>".encode()),
    "charset": Answer(
        200, f"<html><p>{LONG}</p></html>".encode(), {"Content-Type": "text/html; charset=hex"}
    ),
    "pair": Answer(
        200,
        f"<html><title>T +2AA-</title><p>{LONG}</p></html>".encode(),
        {"Content-Type": "text/html; charset=utf-7"},
    ),
}


def test_a_list_keeps_every_odd_page_with_its_text(save, site, folders, tmp_path):
    sources, text = folders
    site.routes.update({f"/{name}": answer for name, answer in ODD.items()})
    listing = tmp_path / "list.txt"
    listing.write_text("".join(f"{site.url('/' + name)} {name}\n" for name in ODD))
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert (code, out.splitlines()[-1]) == (0, "saved 3 of 3")
    for name, answer in ODD.items():
        assert (sources / f"{name}.html").read_bytes() == answer.body
        assert "words words" in (text / f"{name}.html.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(ODD))
def test_fetch_page_reports_an_odd_page(fetch, site, name):
    site.routes["/p"] = ODD[name]
    code, out, _ = fetch(site.url("/p"), "--json")
    assert (code, json.loads(out)["verdict"]) == (0, "ok")
    out.encode("utf-8")  # as printing it does


def test_a_list_goes_on_past_a_page_that_fails_in_a_way_nobody_foresaw(
    save, site, folders, tmp_path, monkeypatch
):
    sources, text = folders
    site.routes["/bad"] = page(text="unforeseen " + LONG)
    site.routes["/good"] = page(text=LONG)
    real = save_page.read_page

    def read_page(body, content_type=""):
        if b"unforeseen" in body:
            raise RuntimeError("what nobody foresaw")
        return real(body, content_type)

    monkeypatch.setattr(save_page, "read_page", read_page)
    listing = tmp_path / "list.txt"
    listing.write_text(f"{site.url('/bad')} bad\n{site.url('/good')} good\n")
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 1
    assert "not saved bad: save-page failed on it (RuntimeError: what nobody foresaw)" in out
    assert out.splitlines()[-1] == "saved 1 of 2; not saved 1: failed 1"
    assert not (sources / "bad.html").exists()
    assert (sources / "good.html").exists()


def test_an_address_with_a_byte_that_is_not_utf_8_is_a_usage_error(fetch):
    code, out, err = fetch("http://127.0.0.1:9/\udcff")
    assert (code, out) == (2, "")
    assert "cannot be read as text" in err


def test_page_text_refuses_such_an_address_too(capsys, tmp_path):
    saved = tmp_path / "p.html"
    saved.write_text("<html><p>words</p></html>")
    code = page_text.main([str(saved), "--url", "http://x.example.test/\udcff"])
    out, err = capsys.readouterr()
    assert (code, out) == (2, "")
    assert "cannot be read as text" in err


def test_a_name_with_a_null_character_is_a_bad_line_and_the_list_goes_on(
    save, site, folders, tmp_path
):
    sources, text = folders
    site.routes["/good"] = page(text=LONG)
    listing = tmp_path / "list.txt"
    listing.write_text(f"{site.url('/good')} a\0b\n{site.url('/good')} good\n")
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 1
    assert "line 1: not saved: " in out and "null character" in out
    assert (sources / "good.html").exists()


def test_a_folder_that_cannot_be_read_is_a_usage_error(save, site, folders):
    sources, text = folders
    os.chmod(text, 0)
    try:
        code, out, err = save(site.url("/"), "--name", "p", "--into", sources, "--text-into", text)
    finally:
        os.chmod(text, 0o700)
    assert (code, out) == (2, "")
    assert f"{text} cannot be read" in err
    assert site.requests == []


class Connection:
    """A stand-in that records where a connection would go, and refuses it."""

    asked = ()

    def __init__(self, host, port=None, timeout=None, context=None):
        Connection.asked = (host, port)

    def request(self, *args, **kwargs):
        raise ConnectionRefusedError

    def close(self):
        pass


@pytest.mark.parametrize(
    ("address", "asked"),
    [
        ("http://[2001:db8::80]/", ("2001:db8::80", 80)),
        ("https://[2001:db8::80]/", ("2001:db8::80", 443)),
        ("http://news.example.test/", ("news.example.test", 80)),
    ],
)
def test_an_address_without_a_port_goes_to_its_own_host_and_the_usual_port(
    fetch, monkeypatch, address, asked
):
    monkeypatch.setattr(fetch_page.http.client, "HTTPConnection", Connection)
    monkeypatch.setattr(fetch_page.http.client, "HTTPSConnection", Connection)
    assert fetch(address)[0] == 5
    assert Connection.asked == asked


def test_a_port_that_is_given_is_kept(fetch, monkeypatch):
    monkeypatch.setattr(fetch_page.http.client, "HTTPConnection", Connection)
    fetch("http://[2001:db8::80]:0/")
    assert Connection.asked == ("2001:db8::80", 0)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_list_line_that_is_not_utf_8_is_a_bad_line_and_is_not_fetched(
    save, site, folders, tmp_path
):
    sources, text = folders
    site.routes["/good"] = page(text=LONG)
    address, good = site.url("/caf").encode(), site.url("/good").encode()
    listing = tmp_path / "list.txt"
    listing.write_bytes(
        b"# caf\xe9\n" + address + b"\xe9 one\n" + good + b" n\xe9\n" + good + b" good\n"
    )
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text)
    assert code == 1
    assert "line 2: not saved: " in out and "line 3: not saved: " in out
    assert out.splitlines()[-1] == "saved 1 of 3; not saved 2: bad line 2"
    assert [request["path"] for request in site.requests] == ["/good"]
    out.encode("utf-8")  # as printing it does


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_or_a_file_that_is_not_utf_8_is_a_usage_error(save, fetch, site, folders):
    sources, text = folders
    code, out, err = save(
        site.url("/"), "--name", "n\udcff", "--into", sources, "--text-into", text
    )
    assert (code, out) == (2, "")
    assert "cannot be read as text" in err
    code, out, err = fetch(site.url("/"), "--save", str(sources / "n\udcff"))
    assert (code, out) == (2, "")
    assert "cannot be read as text" in err
    assert site.requests == []
