"""fetch-page --save and save-page: a file has its name only when it is whole, whatever stops the command."""

import builtins
import errno
import os
import signal
from pathlib import Path

import pytest

from tests.site import Answer, page

LONG = "words " * 150


def test_the_readme_explains_the_empty_name_left_on_disks_without_hard_links():
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    promise = readme.split("**Nothing is left half-done.**", 1)[1].split("\n-", 1)[0]
    assert all(
        text in promise for text in ("without hard links", "empty file", "remove it by hand")
    )


@pytest.fixture
def at_each_write(monkeypatch):
    """Have something done at each write to a new file: at_each_write(what)."""
    real = builtins.open

    class Watched:
        def __init__(self, handle, what):
            self.handle, self.what = handle, what

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()

        def write(self, data):
            self.handle.write(data[:10])
            self.handle.flush()
            self.what()
            self.handle.write(data[10:])

    def watch(what):
        def opener(path, mode="r", *args, **kwargs):
            handle = real(path, mode, *args, **kwargs)
            return Watched(handle, what) if mode == "xb" else handle

        monkeypatch.setattr(builtins, "open", opener)

    return watch


@pytest.fixture
def at_stop():
    """Have something done when a stop is acted on, in place of the end of the command."""
    before = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGHUP)}
    yield lambda what: [signal.signal(number, lambda *_: what()) for number in before]
    for number, handler in before.items():
        signal.signal(number, handler)


def files(folder):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


def save_one(save, site, folders):
    sources, text = folders
    return save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)


def test_a_saved_page_has_its_name_only_when_it_is_whole(fetch, site, tmp_path, at_each_write):
    site.routes["/p"] = page()
    target, there = tmp_path / "p.html", []
    at_each_write(lambda: there.append(target.exists()))
    assert fetch(site.url("/p"), "--save", str(target))[0] == 0
    assert there == [False]
    assert target.read_bytes() == site.routes["/p"].body
    assert files(tmp_path) == ["p.html"]


def test_a_source_and_its_text_have_their_names_only_when_they_are_whole(
    save, site, folders, at_each_write
):
    site.routes["/p"] = page(text=LONG)
    sources, text = folders
    mine = [sources / "p.html", text / "p.html.txt"]
    there = []
    at_each_write(lambda: there.append([path.exists() for path in mine]))
    assert save_one(save, site, folders)[0] == 0
    assert there == [[False, False], [True, False]]
    assert files(sources) == ["p.html", "text/p.html.txt"]


def test_a_stop_by_sigterm_while_saving_waits_until_the_file_is_whole(
    fetch, site, tmp_path, at_each_write, at_stop
):
    site.routes["/p"] = page()
    target, found = tmp_path / "p.html", []
    at_each_write(lambda: os.kill(os.getpid(), signal.SIGTERM))
    at_stop(lambda: found.append(target.exists() and target.read_bytes()))
    fetch(site.url("/p"), "--save", str(target))
    assert found == [site.routes["/p"].body]


@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGHUP])
def test_a_stop_waits_until_a_source_has_its_text_too(
    save, site, folders, at_each_write, at_stop, stop
):
    site.routes["/p"] = page(text=LONG)
    found = []
    at_each_write(lambda: os.kill(os.getpid(), stop))
    at_stop(lambda: found.append(files(folders[0])))
    save_one(save, site, folders)
    assert found == [["p.html", "text/p.html.txt"]]


def test_a_stop_by_sigterm_while_a_pdf_is_saved_waits_until_it_is_whole(
    save, site, folders, at_each_write, at_stop
):
    site.routes["/p"] = Answer(200, b"%PDF-1.4 " + b"x" * 90, {"Content-Type": "application/pdf"})
    found = []
    at_each_write(lambda: os.kill(os.getpid(), signal.SIGTERM))
    at_stop(lambda: found.append((folders[0] / "p.pdf").read_bytes()))
    save_one(save, site, folders)
    assert found == [site.routes["/p"].body]


def test_a_disk_that_fills_up_leaves_nothing_at_all(save, site, folders, at_each_write):
    site.routes["/p"] = page(text=LONG)

    def full():
        raise OSError(errno.ENOSPC, "No space left on device")

    at_each_write(full)
    code, _, err = save_one(save, site, folders)
    assert (code, "No space left on device" in err) == (9, True)
    assert files(folders[0]) == []


def test_a_file_name_as_long_as_the_disk_allows_can_be_saved(fetch, site, tmp_path):
    site.routes["/p"] = page()
    target = tmp_path / ("p" * 250 + ".html")
    assert fetch(site.url("/p"), "--save", str(target))[0] == 0
    assert files(tmp_path) == [target.name]


def test_a_disk_without_hard_links_can_be_saved_to(fetch, site, tmp_path, monkeypatch):
    def link(*_args, **_kwargs):
        raise OSError(errno.ENOTSUP, "Operation not supported")

    monkeypatch.setattr(os, "link", link)
    site.routes["/p"] = page()
    target = tmp_path / "p.html"
    assert fetch(site.url("/p"), "--save", str(target))[0] == 0
    assert target.read_bytes() == site.routes["/p"].body
    assert files(tmp_path) == ["p.html"]
