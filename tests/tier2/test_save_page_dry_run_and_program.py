"""save-page: --dry-run, --help, Ctrl-C, and the command as a program (PLAN.md, "save-page")."""

import errno
import os
import subprocess
from pathlib import Path

import pytest

from tests.site import Answer, page
from webtools import newfile, save_page

COMMAND = Path(__file__).resolve().parents[2] / "save-page"
MAC_PATH = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp")}
LONG = "words " * 150


def test_dry_run_says_what_it_would_fetch_and_write_and_makes_no_request(save, site, folders):
    sources, text = folders
    code, out, err = save(
        site.url("/p"), "--name", "p", "--into", sources, "--text-into", text, "--dry-run"
    )
    assert (code, err) == (0, "")
    assert out.splitlines() == [
        f"would fetch: {site.url('/p')}",
        (
            f"would write: {sources / 'p.html'} and {text / 'p.html.txt'}"
            f" (or {sources / 'p.pdf'}, if it is a PDF)"
        ),
    ]
    assert site.requests == []
    assert sorted(p.name for p in sources.iterdir()) == ["text"]


def test_dry_run_still_refuses_a_name_that_is_taken(save, site, folders):
    sources, text = folders
    (sources / "p.html").write_bytes(b"x")
    code, _out, err = save(
        site.url("/p"), "--name", "p", "--into", sources, "--text-into", text, "--dry-run"
    )
    assert code == 2 and "already exists" in err


@pytest.mark.parametrize(
    "existing, name",
    [
        ("Story.html", "story"),
        ("STORY.pdf", "story"),
        ("story.html.txt", "STORY"),
        ("Café.html", "cafe\u0301"),
    ],
)
@pytest.mark.parametrize("folder", [0, 1])
def test_a_source_name_uses_the_folders_own_comparison(
    save, folders, existing, name, folder, monkeypatch
):
    original = folders[folder] / existing
    original.write_bytes(b"x")
    reported = next(path for path in original.parent.iterdir() if path.is_file())
    alternate = original.with_name(name + existing[existing.index("."):])
    args = ("https://news.example/p", "--name", name, "--into", folders[0],
            "--text-into", folders[1])

    def fetched(*args):
        pytest.fail("a taken name must be rejected before fetching")

    monkeypatch.setattr(save_page.fetch_page, "fetch", fetched)
    dry_run = save(*args, "--dry-run")
    if alternate.exists():
        assert dry_run == save(*args)
        code, out, err = dry_run
        assert (code, out) == (2, "")
        assert err.startswith(f"save-page: {reported} already exists")
    else:
        assert dry_run[:1] == (0,)


def test_a_distinct_name_can_be_saved_without_hard_links(save, folders, monkeypatch):
    sources, text = folders
    existing = sources / "STORY.html.txt"
    existing.write_bytes(b"old")
    lexists = os.path.lexists

    def case_sensitive_lookup(path):
        if path == str(sources / "story.html.txt"):
            return False
        return lexists(path)

    def no_hard_links(*args):
        raise OSError(errno.ENOTSUP, "Operation not supported")

    url = "https://news.example/p"
    result = {"verdict": "ok", "truncated": False, "kind": "pdf", "detail": "", "final_url": url}
    body = b"%PDF-1.4 x"
    monkeypatch.setattr(os.path, "lexists", case_sensitive_lookup)
    monkeypatch.setattr(os, "link", no_hard_links)
    monkeypatch.setattr(save_page.fetch_page, "fetch", lambda *args: (result, body))
    code, _, err = save(url, "--name", "story", "--into", sources, "--text-into", text)
    assert (code, err) == (0, "")
    assert (sources / "story.pdf").read_bytes() == body
    assert existing.read_bytes() == b"old"
    assert sorted(path.name for path in sources.iterdir()) == [
        "STORY.html.txt", "story.pdf", "text",
    ]


def test_dry_run_with_a_list_goes_through_every_line_and_fetches_nothing(
    save, site, folders, tmp_path
):
    sources, text = folders
    (sources / "taken.html").write_bytes(b"x")
    listing = tmp_path / "list.txt"
    listing.write_text(
        f"{site.url('/a')} alpha\nbad line here\n{site.url('/b')} taken\n", encoding="utf-8"
    )
    code, out, _ = save("--from", listing, "--into", sources, "--text-into", text, "--dry-run")
    assert code == 1
    assert out.splitlines() == [
        f"would fetch: {site.url('/a')} as alpha",
        "line 2: not saved: expected an address and a name, got 'bad line here'",
        (
            f"not saved taken: {sources / 'taken.html'} already exists: save-page never writes over "
            "a source; choose another name"
        ),
        "would fetch 1 of 3; not saved 2: bad line 1, name taken 1",
    ]
    assert site.requests == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_help_names_the_forms_and_every_exit_code(save):
    code, out, _ = save("--help")
    assert code == 0
    assert "--from FILE" in out and "--dry-run" in out
    single, listing = out.splitlines()[:2]
    assert "save-page URL" in single and "[--json]" in single
    assert "save-page --from FILE" in listing and "[--json]" in listing
    assert "waits 1 second" in out
    for exit_code in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11):
        assert f"  {exit_code} " in out


def test_a_missing_folder_flag_is_a_usage_error(save, site):
    code, _out, err = save(site.url("/p"), "--name", "p")
    assert code == 2 and "--into" in err and "usage: save-page" in err


def test_stopping_with_control_c_is_a_plain_message(save, site, folders, monkeypatch):
    sources, text = folders

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(save_page.fetch_page, "fetch", interrupted)
    code, _out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert (code, err) == (130, "save-page: stopped.\n")


def test_a_pdf_that_cannot_be_written_saves_nothing(save, site, folders):
    sources, text = folders
    site.routes["/r"] = Answer(200, b"%PDF-1.4", {"Content-Type": "application/pdf"})
    os.chmod(sources, 0o500)
    try:
        code, _out, err = save(
            site.url("/r"), "--name", "r", "--into", sources, "--text-into", text
        )
    finally:
        os.chmod(sources, 0o700)
    assert code == 9 and "could not write" in err and "r.pdf" in err


def test_a_write_failing_part_way_leaves_no_part_of_the_file(save, site, folders, monkeypatch):
    sources, text = folders
    site.routes["/p"] = page(text=LONG)

    class FullDisk:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()

        def write(self, data):
            self.handle.write(data[:5])
            self.handle.flush()
            raise OSError(28, "No space left on device")

    def opener(path, mode):
        return FullDisk(open(path, mode))

    monkeypatch.setattr(newfile, "open", opener, raising=False)
    code, _out, err = save(site.url("/p"), "--name", "p", "--into", sources, "--text-into", text)
    assert code == 9 and "No space left on device" in err
    assert sorted(p.name for p in sources.iterdir()) == ["text"]


def program(*argv, cwd):
    return subprocess.run(
        [str(COMMAND), *map(str, argv)],
        cwd=cwd,
        env=MAC_PATH,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_the_command_saves_a_page_as_a_user_runs_it(site, folders, tmp_path):
    sources, text = folders
    site.routes["/p"] = page(text=LONG)
    done = program(
        site.url("/p"), "--name", "p", "--into", sources, "--text-into", text, cwd=tmp_path
    )
    assert done.returncode == 0
    assert (text / "p.html.txt").exists()


def test_the_command_refuses_without_a_traceback(folders, tmp_path):
    sources, text = folders
    done = program(
        "ftp://f.example.test/", "--name", "p", "--into", sources, "--text-into", text, cwd=tmp_path
    )
    assert done.returncode == 2
    assert done.stderr.startswith("save-page: ") and "Traceback" not in done.stderr
