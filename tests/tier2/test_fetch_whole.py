"""fetch-page: only a whole page, sent as asked, is ok (PLAN.md, "fetch-page")."""

import json
import socket
import threading

import pytest

from tests.site import Answer, page, raw_server, redirect

HALF = b"<html><body><article><p>" + b"word " * 200


def facts(fetch, url, *flags):
    code, out, err = fetch(url, "--json", *flags)
    return code, json.loads(out), err


@pytest.fixture
def raw():
    """Start a server that sends exactly these bytes: gives its address."""
    stops = []

    def start(reply):
        stop, address = raw_server(reply)
        stops.append(stop)
        return address

    yield start
    for stop in stops:
        stop()


# An answer shorter than the site said it would be.


def test_a_page_that_ends_before_its_length_is_could_not_tell_and_not_saved(fetch, site, tmp_path):
    site.routes["/p"] = Answer(200, HALF, promised=80_000)
    target = tmp_path / "p.html"
    code, result, err = facts(fetch, site.url("/p"), "--save", str(target))
    said = f"the connection ended after {len(HALF)} of 80000 bytes"
    assert (code, result["verdict"], result["detail"]) == (6, "could not tell", said)
    assert (result["status"], result["size"], result["saved"]) == (200, len(HALF), None)
    assert err == f"fetch-page: could not tell what came back: {said}. Nothing was saved.\n"
    assert list(tmp_path.iterdir()) == []


def test_a_page_that_ends_within_its_first_kilobyte_is_could_not_tell(fetch, site):
    site.routes["/p"] = Answer(200, b"<p>words</p>", promised=500)
    code, result, _ = facts(fetch, site.url("/p"))
    assert (code, result["detail"]) == (6, "the connection ended after 12 of 500 bytes")


def test_a_page_cut_by_the_cap_before_its_promised_end_is_only_over_the_cap(fetch, site):
    site.routes["/p"] = Answer(200, HALF, promised=80_000)
    code, result, _ = facts(fetch, site.url("/p"), "--max-bytes", "500")
    assert (code, result["verdict"], result["truncated"]) == (0, "ok", True)


@pytest.mark.parametrize("status, code, verdict", [(404, 4, "broken"), (429, 7, "later")])
def test_a_verdict_told_by_the_status_stands_though_the_answer_ended_early(
    fetch, site, status, code, verdict
):
    site.routes["/p"] = Answer(status, b"<p>gone</p>", promised=500)
    got, result, _ = facts(fetch, site.url("/p"))
    assert (got, result["verdict"]) == (code, verdict)


def test_a_redirect_whose_own_page_ended_early_is_still_followed(fetch, site):
    site.routes["/a"] = Answer(302, b"", {"Location": "/b"}, promised=300)
    site.routes["/b"] = page(title="Arrived")
    code, result, _ = facts(fetch, site.url("/a"))
    assert (code, result["title"]) == (0, "Arrived")


def test_a_page_that_ended_early_is_not_called_a_password_form(fetch, site):
    site.routes["/p"] = Answer(200, b'<html><body><input type="password">', promised=80_000)
    code, result, _ = facts(fetch, site.url("/p"))
    assert (code, result["verdict"], result["refused_by"]) == (6, "could not tell", None)


def test_a_page_sent_without_a_length_is_ok_and_says_its_end_is_not_known(fetch, raw):
    address = raw(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n<p>words</p>")
    code, result, err = facts(fetch, address)
    assert (code, result["verdict"], err) == (0, "ok", "")
    assert result["detail"] == (
        "the site did not say how long the page is, so whether all of it came is not known"
    )


def test_a_page_sent_in_chunks_is_known_to_be_whole(fetch, raw):
    address = raw(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\n\r\n"
        b"c\r\n<p>words</p>\r\n0\r\n\r\n"
    )
    code, result, _ = facts(fetch, address)
    assert (code, result["verdict"], result["detail"]) == (0, "ok", None)


# An answer that is packed.


@pytest.mark.parametrize(
    "packing", ["gzip", "GZIP", "x-gzip", "deflate", "br", "zstd", "identity, gzip"]
)
def test_a_packed_answer_is_could_not_tell_and_not_saved(fetch, site, tmp_path, packing):
    site.routes["/p"] = Answer(200, b"\x1f\x8b\x08 packed", {"Content-Encoding": packing})
    target = tmp_path / "p.html"
    code, result, err = facts(fetch, site.url("/p"), "--save", str(target))
    said = f"the site sent it packed ({packing}), which it was asked not to"
    assert (code, result["verdict"], result["detail"]) == (6, "could not tell", said)
    assert said in err
    assert not target.exists()


@pytest.mark.parametrize("packing", ["", "identity", "Identity", "none", "utf-8"])
def test_an_answer_that_only_seems_to_name_a_packing_is_ok(fetch, site, packing):
    site.routes["/p"] = page(headers={"Content-Encoding": packing})
    assert facts(fetch, site.url("/p"))[0] == 0


# An answer that is no page.


@pytest.mark.parametrize("status", [201, 202, 206])
def test_a_success_that_is_not_the_page_is_could_not_tell_with_its_status(
    fetch, site, tmp_path, status
):
    site.routes["/p"] = page(status=status)
    target = tmp_path / "p.html"
    code, result, err = facts(fetch, site.url("/p"), "--save", str(target))
    assert (code, result["verdict"], result["status"]) == (6, "could not tell", status)
    assert err == f"fetch-page: could not tell what came back: HTTP {status}. Nothing was saved.\n"
    assert not target.exists()


def test_a_page_passed_on_by_a_go_between_is_ok(fetch, site):
    site.routes["/p"] = page(status=203)
    assert facts(fetch, site.url("/p"))[0] == 0


def test_a_200_with_nothing_in_it_is_could_not_tell(fetch, site, tmp_path):
    site.routes["/p"] = Answer(200, b"")
    target = tmp_path / "p.html"
    code, result, _ = facts(fetch, site.url("/p"), "--save", str(target))
    assert (code, result["verdict"]) == (6, "could not tell")
    assert result["detail"] == "the site answered HTTP 200 with nothing in it"
    assert not target.exists()


@pytest.mark.parametrize("status, action", [(202, "challenge"), (405, "captcha")])
def test_the_bot_check_of_amazons_firewall_is_refused_by_its_header(fetch, site, status, action):
    site.routes["/p"] = page(status=status, headers={"x-amzn-waf-action": action})
    code, result, _ = facts(fetch, site.url("/p"))
    assert (code, result["refused_by"]) == (3, "challenge header")


# From https to http.


def test_a_redirect_from_https_to_http_is_followed_and_said(fetch, monkeypatch):
    from webtools import fetch_page

    def once(url, *_args, **_kwargs):
        if url.startswith("https:"):
            return fetch_page.Answer(302, {"location": "http://news.example.test/b"}, b"")
        return fetch_page.Answer(200, {"content-type": "text/html"}, b"<p>words</p>")

    monkeypatch.setattr(fetch_page, "_get_once", once)
    code, result, err = facts(fetch, "https://news.example.test/a")
    assert (code, result["verdict"], err) == (0, "ok", "")
    assert result["detail"] == (
        "a redirect led from https to http (http://news.example.test/b), "
        "where anybody on the way can change the page"
    )


def test_a_redirect_within_http_is_not_remarked_on(fetch, site):
    site.routes["/a"] = redirect("/b")
    site.routes["/b"] = page()
    assert facts(fetch, site.url("/a"))[1]["detail"] is None


# An answer sent in pieces that breaks off, or cannot be put together.

CHUNKED = b"Content-Type: text/html\r\nTransfer-Encoding: chunked\r\n"
BROKE_OFF = "the connection ended before the whole answer had come"


@pytest.mark.parametrize(
    "chunks", [b"c\r\n<p>words</p>\r\n", b"50\r\n<p>words</p>", b"-5\r\nwords"]
)
def test_a_page_whose_pieces_break_off_is_could_not_tell_and_not_saved(
    fetch, raw, tmp_path, chunks
):
    address = raw(b"HTTP/1.1 200 OK\r\n" + CHUNKED + b"\r\n" + chunks)
    target = tmp_path / "p.html"
    code, result, _ = facts(fetch, address, "--save", str(target))
    assert (code, result["status"], result["detail"]) == (6, 200, BROKE_OFF)
    assert not target.exists()


def test_a_later_piece_that_breaks_off_is_could_not_tell_too(fetch, raw):
    address = raw(
        b"HTTP/1.1 200 OK\r\n" + CHUNKED + b"\r\n800\r\n" + b"x" * 2048 + b"\r\n800\r\nxx"
    )
    code, result, _ = facts(fetch, address)
    assert (code, result["detail"]) == (6, BROKE_OFF)


@pytest.mark.parametrize(
    "status, code, verdict", [(403, 3, "refused"), (404, 4, "broken"), (429, 7, "later")]
)
def test_a_verdict_told_by_the_status_stands_though_the_pieces_broke_off(
    fetch, raw, status, code, verdict
):
    address = raw(b"HTTP/1.1 %d Said\r\n" % status + CHUNKED + b"\r\n50\r\n<p>gone")
    got, result, _ = facts(fetch, address)
    assert (got, result["verdict"], result["status"]) == (code, verdict, status)


def test_a_redirect_whose_own_page_broke_off_in_pieces_is_still_followed(fetch, site, raw):
    site.routes["/b"] = page(title="Arrived")
    to = site.url("/b").encode()
    address = raw(b"HTTP/1.1 302 Found\r\nLocation: " + to + b"\r\n" + CHUNKED + b"\r\n50\r\n<p>")
    code, result, _ = facts(fetch, address)
    assert (code, result["title"]) == (0, "Arrived")


def test_a_connection_reset_in_the_middle_of_a_page_is_could_not_tell(fetch, site, monkeypatch):
    from webtools import fetch_page

    def reset(*_args):
        raise ConnectionResetError(54, "Connection reset by peer")

    monkeypatch.setattr(fetch_page.http.client.HTTPResponse, "read", reset)
    site.routes["/p"] = page()
    code, result, _ = facts(fetch, site.url("/p"))
    assert (code, result["status"], result["detail"]) == (6, 200, BROKE_OFF)


# An answer that is packed and does not say so where it should.


def test_a_packed_page_that_does_not_say_so_is_could_not_tell(fetch, site, tmp_path):
    site.routes["/p"] = Answer(200, b"\x1f\x8b\x08" + b"x" * 90)
    target = tmp_path / "p.html"
    code, result, _ = facts(fetch, site.url("/p"), "--save", str(target))
    said = "the site sent it packed (gzip), which it was asked not to"
    assert (code, result["detail"], target.exists()) == (6, said, False)


def test_a_packed_file_that_is_what_was_asked_for_is_ok(fetch, site):
    site.routes["/f"] = Answer(200, b"\x1f\x8b\x08 x", {"Content-Type": "application/gzip"})
    assert facts(fetch, site.url("/f"))[0] == 0


def test_a_page_packed_for_the_way_is_could_not_tell(fetch, raw):
    address = raw(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: gzip, chunked\r\n\r\n"
        b"c\r\n<p>words</p>\r\n0\r\n\r\n"
    )
    code, result, _ = facts(fetch, address)
    said = "the site sent it packed (gzip, chunked), which it was asked not to"
    assert (code, result["detail"]) == (6, said)


@pytest.mark.parametrize("sent", ["binary", "8bit", "none", "utf-8"])
def test_a_way_of_sending_that_is_no_packing_is_passed_over(fetch, raw, sent):
    address = raw(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 12\r\n"
        b"Transfer-Encoding: " + sent.encode() + b"\r\n\r\n<p>words</p>"
    )
    code, result, _ = facts(fetch, address)
    assert (code, result["verdict"], result["detail"]) == (0, "ok", None)


@pytest.mark.parametrize("sent", ["gzip", "chunked, chunked", "x, chunked"])
def test_a_way_of_sending_that_cannot_be_undone_is_could_not_tell(fetch, raw, sent):
    address = raw(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
        b"Transfer-Encoding: " + sent.encode() + b"\r\n\r\nc\r\n<p>words</p>\r\n0\r\n\r\n"
    )
    code, result, _ = facts(fetch, address)
    assert (code, f"packed ({sent})" in result["detail"]) == (6, True)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("first", ["gzip", "identity"])
def test_ways_of_sending_on_two_lines_are_read_together(fetch, raw, first):
    address = raw(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: "
        + first.encode()
        + b"\r\n"
        b"Transfer-Encoding: chunked\r\n\r\nc\r\n<p>words</p>\r\n0\r\n\r\n"
    )
    code, result, _ = facts(fetch, address)
    assert (code, f"packed ({first}, chunked)" in str(result["detail"])) == (6, True)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_packings_on_two_lines_are_read_together(fetch, raw):
    address = raw(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Encoding: br\r\n"
        b"Content-Encoding: identity\r\nContent-Length: 5\r\n\r\nxxxxx"
    )
    assert facts(fetch, address)[0] == 6


def test_the_same_way_of_sending_said_twice_is_ok(fetch, raw):
    address = raw(
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\n"
        b"Transfer-Encoding: chunked\r\n\r\nc\r\n<p>words</p>\r\n0\r\n\r\n"
    )
    assert facts(fetch, address)[0] == 0


# A site that stops sending half way.

STALLED = "the site stopped sending before the whole answer had come"


@pytest.fixture
def stalling():
    """Start a server that sends these bytes and then nothing, the connection left open."""
    held = []

    def start(reply):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        held.append(sock)

        def serve():
            connection, _ = sock.accept()
            held.append(connection)
            connection.recv(65536)
            connection.sendall(reply)

        threading.Thread(target=serve, daemon=True).start()
        return f"http://127.0.0.1:{sock.getsockname()[1]}/"

    yield start
    for one in held:
        one.close()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(
    "status, code, detail", [(200, 6, STALLED), (404, 4, None), (403, 3, None)]
)
@pytest.mark.parametrize("body", [b"<p>half", b"<p>half" + b"x" * 5000])
def test_a_page_that_stalls_half_way_keeps_its_status(
    fetch, stalling, tmp_path, status, code, detail, body
):
    head = b"HTTP/1.1 %d Said\r\nContent-Type: text/html\r\nContent-Length: 80000\r\n\r\n" % status
    target = tmp_path / "p.html"
    got, result, _ = facts(fetch, stalling(head + body), "--timeout", "0.2", "--save", str(target))
    assert (got, result["status"], result["detail"]) == (code, status, detail)
    assert not target.exists()


def test_a_site_that_stalls_before_its_answer_is_still_unreachable(fetch, stalling):
    assert facts(fetch, stalling(b"HTTP/1.1 200"), "--timeout", "0.2")[0] == 5
