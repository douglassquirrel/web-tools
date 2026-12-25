"""save-page stopped with Ctrl-C while it writes: a whole source, or nothing."""

import os
import signal

import pytest

from tests.site import Answer, page
from webtools import save_page


@pytest.mark.parametrize("ctrl_c_at_write", [1, 2])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_ctrl_c_between_the_two_files_waits_until_both_are_written(
    save, site, folders, monkeypatch, ctrl_c_at_write
):
    sources, text = folders
    site.routes["/p"] = page(text="words " * 150)
    real, writes = save_page._write_new, []

    def write_new(path, data):
        writes.append(path)
        if len(writes) == ctrl_c_at_write:
            os.kill(os.getpid(), signal.SIGINT)
        real(path, data)

    monkeypatch.setattr(save_page, "_write_new", write_new)
    code, _out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    saved = f"{sources / 'p.html'} and {text / 'p.html.txt'} were saved"
    assert (code, err) == (130, f"save-page: stopped; {saved}.\n")
    assert (sources / "p.html").read_bytes() == site.routes["/p"].body
    assert "words words" in (text / "p.html.txt").read_text()


def test_ctrl_c_works_as_ever_afterwards(save, site, folders):
    sources, text = folders
    before = signal.getsignal(signal.SIGINT)
    site.routes["/p"] = Answer(200, b"%PDF-1.4 x", {"Content-Type": "application/pdf"})
    save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert signal.getsignal(signal.SIGINT) is before
