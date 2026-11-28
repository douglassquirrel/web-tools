"""fetch-page: --dry-run fetches nothing; the command runs as a program (PLAN.md, "fetch-page")."""

import json
import os
import subprocess
from pathlib import Path

from tests.site import page
from webtools import fetch_page

COMMAND = Path(__file__).resolve().parents[2] / "fetch-page"
MAC_PATH = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp")}


def test_dry_run_says_what_it_would_fetch_and_save_and_makes_no_request(fetch, site, tmp_path):
    site.routes["/p"] = page()
    target = tmp_path / "page.html"
    code, out, _err = fetch(site.url("/p"), "--save", str(target), "--dry-run")
    assert code == 0
    assert out.splitlines() == [
        f"would fetch: {site.url('/p')}",
        f"would send User-Agent: {fetch_page.USER_AGENT}",
        f"would save to: {target}",
    ]
    assert site.requests == []
    assert not target.exists()


def test_dry_run_without_save_says_nothing_would_be_saved(fetch, site):
    code, out, _ = fetch(site.url("/p"), "--dry-run", "--json")
    assert code == 0
    assert json.loads(out) == {
        "would_fetch": site.url("/p"),
        "would_send_user_agent": fetch_page.USER_AGENT,
        "would_save_to": None,
    }
    assert site.requests == []


def test_dry_run_still_refuses_bad_arguments(fetch, tmp_path):
    existing = tmp_path / "there.html"
    existing.write_bytes(b"x")
    code, _, err = fetch("https://news.example.test/", "--save", str(existing), "--dry-run")
    assert code == 2 and "already exists" in err


def test_stopping_with_control_c_is_a_plain_message_not_a_traceback(fetch, site, monkeypatch):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(fetch_page, "fetch", interrupted)
    code, _out, err = fetch(site.url("/p"))
    assert code == 130
    assert err == "fetch-page: stopped; nothing was saved.\n"


def run(*argv, cwd):
    return subprocess.run(
        [str(COMMAND), *argv],
        cwd=cwd,
        env=MAC_PATH,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_the_command_runs_under_the_macs_own_python_from_any_folder(tmp_path):
    done = run("--help", cwd=tmp_path)
    assert done.returncode == 0
    assert "usage: fetch-page" in done.stdout


def test_the_command_fetches_a_page_as_a_user_runs_it(site, tmp_path):
    site.routes["/p"] = page(title="From the program")
    done = run(site.url("/p"), "--json", cwd=tmp_path)
    assert done.returncode == 0
    assert json.loads(done.stdout)["title"] == "From the program"


def test_the_command_refuses_a_bad_address_without_a_traceback(tmp_path):
    done = run("ftp://files.example.test/a", cwd=tmp_path)
    assert done.returncode == 2
    assert done.stderr.startswith("fetch-page: ") and "Traceback" not in done.stderr
