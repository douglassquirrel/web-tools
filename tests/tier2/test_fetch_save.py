"""fetch-page: the caps, and --save (PLAN.md, "fetch-page")."""

import json
import os
import signal

import pytest

from tests.site import Answer, page
from webtools import fetch_page, newfile


@pytest.fixture
def small_caps(monkeypatch):
    monkeypatch.setattr(fetch_page, "PAGE_CAP", 1000)
    monkeypatch.setattr(fetch_page, "PDF_CAP", 2000)


def html_of(size):
    body = b"<html><body><p>" + b"x" * size
    return body[:size]


def test_saving_writes_the_body_exactly_as_fetched(fetch, site, tmp_path):
    body = "<html><head><title>Kept</title></head><body>Café \r\n bytes</body></html>".encode()
    site.routes["/p"] = Answer(200, body)
    target = tmp_path / "kept page.html"
    code, out, err = fetch(site.url("/p"), "--save", str(target), "--json")
    assert code == 0
    assert target.read_bytes() == body
    assert json.loads(out)["saved"] == str(target)
    assert err == ""


@pytest.mark.parametrize(
    "answer, code",
    [
        (page(title="Just a moment..."), 3),
        (page(status=404), 4),
        (page(status=429), 7),
        (page(status=500), 6),
    ],
)
def test_nothing_is_written_for_anything_but_ok(fetch, site, tmp_path, answer, code):
    site.routes["/p"] = answer
    target = tmp_path / "page.html"
    got, out, err = fetch(site.url("/p"), "--save", str(target), "--json")
    assert got == code
    assert not target.exists()
    assert json.loads(out)["saved"] is None
    assert "Nothing was saved" in err or "nothing was saved" in err


def test_a_page_over_the_cap_is_cut_short_and_reported(fetch, site, small_caps):
    site.routes["/big"] = Answer(200, html_of(1001))
    code, out, _ = fetch(site.url("/big"), "--json")
    result = json.loads(out)
    assert code == 0
    assert (result["truncated"], result["size"]) == (True, 1000)


def test_a_page_exactly_at_the_cap_is_whole(fetch, site, small_caps):
    site.routes["/p"] = Answer(200, html_of(1000))
    _code, out, _ = fetch(site.url("/p"), "--json")
    assert json.loads(out)["truncated"] is False


def test_a_body_cut_short_is_never_saved_and_says_so_in_its_exit_code(
    fetch, site, tmp_path, small_caps
):
    site.routes["/big"] = Answer(200, html_of(1500))
    target = tmp_path / "big.html"
    code, _out, err = fetch(site.url("/big"), "--save", str(target))
    assert code == 8
    assert not target.exists()
    assert "over the cap of 1000 bytes" in err and "nothing was saved" in err


def test_a_pdf_has_the_larger_cap(fetch, site, small_caps):
    site.routes["/r.pdf"] = Answer(
        200, b"%PDF-1.4" + b"0" * 1492, {"Content-Type": "application/pdf"}
    )
    _code, out, _ = fetch(site.url("/r.pdf"), "--json")
    result = json.loads(out)
    assert (result["truncated"], result["size"]) == (False, 1500)


def test_a_pdf_told_only_by_its_first_bytes_has_the_larger_cap(fetch, site, small_caps):
    body = b"%PDF-1.4" + b"0" * 2100
    site.routes["/r"] = Answer(200, body, {"Content-Type": "application/octet-stream"})
    _code, out, _ = fetch(site.url("/r"), "--json")
    result = json.loads(out)
    assert (result["truncated"], result["size"]) == (True, 2000)


def test_the_real_page_cap_is_two_megabytes(fetch, site):
    site.routes["/big"] = Answer(200, html_of(2 * 1024 * 1024 + 1))
    _code, out, _ = fetch(site.url("/big"), "--json")
    result = json.loads(out)
    assert (result["truncated"], result["size"]) == (True, 2 * 1024 * 1024)


def test_the_real_pdf_cap_is_fifty_megabytes():
    assert fetch_page.PDF_CAP == 50 * 1024 * 1024


def test_a_save_that_fails_is_exit_9_with_a_plain_message_and_no_traceback(fetch, site, tmp_path):
    site.routes["/p"] = page()
    folder = tmp_path / "locked"
    folder.mkdir()
    target = folder / "page.html"
    os.chmod(folder, 0o500)
    try:
        code, _out, err = fetch(site.url("/p"), "--save", str(target))
    finally:
        os.chmod(folder, 0o700)
    assert code == 9
    assert "could not save" in err and "page.html" in err
    assert "Traceback" not in err
    assert not target.exists()


def test_a_file_made_between_the_check_and_the_save_is_not_written_over(
    fetch, site, tmp_path, monkeypatch
):
    site.routes["/p"] = page()
    target = tmp_path / "page.html"
    real_fetch = fetch_page.fetch

    def fetch_then_someone_writes(*args, **kwargs):
        result = real_fetch(*args, **kwargs)
        target.write_bytes(b"someone else's")
        return result

    monkeypatch.setattr(fetch_page, "fetch", fetch_then_someone_writes)
    code, _out, err = fetch(site.url("/p"), "--save", str(target))
    assert code == 9
    assert target.read_bytes() == b"someone else's"
    assert "already exists" in err


def test_a_save_that_fails_part_way_leaves_no_partial_file(fetch, site, tmp_path, monkeypatch):
    site.routes["/p"] = page()
    target = tmp_path / "page.html"

    class FullDisk:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()

        def write(self, data):
            self.handle.write(data[:10])
            self.handle.flush()
            raise OSError(28, "No space left on device")

    def opener(path, mode):
        return FullDisk(open(path, mode))

    monkeypatch.setattr(newfile, "open", opener, raising=False)
    code, _out, err = fetch(site.url("/p"), "--save", str(target))
    assert code == 9
    assert "No space left on device" in err
    assert not target.exists()


def test_ctrl_c_while_saving_waits_until_the_file_is_whole(fetch, site, tmp_path, monkeypatch):
    site.routes["/p"] = page()
    target = tmp_path / "p.html"
    real = fetch_page._save

    def save(path, body):
        os.kill(os.getpid(), signal.SIGINT)
        real(path, body)

    monkeypatch.setattr(fetch_page, "_save", save)
    try:
        code, out, err = fetch(site.url("/p"), "--save", str(target))
    except KeyboardInterrupt:
        pytest.fail("Ctrl-C ended the command with a traceback")
    assert (code, out) == (130, "")
    assert err == f"fetch-page: stopped; {target} was saved.\n"
    assert target.read_bytes() == site.routes["/p"].body


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_ctrl_c_while_the_save_fails_does_not_say_that_it_was_saved(
    fetch, site, tmp_path, monkeypatch
):
    site.routes["/p"] = page()
    target = tmp_path / "p.html"

    def full(path, _body):
        os.kill(os.getpid(), signal.SIGINT)
        raise fetch_page.SaveFailed(f"could not save to {path}: No space left on device")

    monkeypatch.setattr(fetch_page, "_save", full)
    code, _, err = fetch(site.url("/p"), "--save", str(target))
    assert (code, err) == (
        130,
        f"fetch-page: stopped; could not save to {target}: No space left on device.\n",
    )
