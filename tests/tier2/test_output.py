"""Every command's output: closed early, or to a terminal that cannot show the text."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.site import page

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

FOLDER = Path(__file__).resolve().parents[2]
ENV = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp")}
ASCII = dict(ENV, PYTHONIOENCODING="ascii")


def run(command, *arguments, env=ENV):
    done = subprocess.run(
        [str(FOLDER / command), *map(str, arguments)],
        check=False,
        env=env,
        capture_output=True,
        timeout=30,
    )
    return done.returncode, done.stdout, done.stderr


@waiting
@pytest.mark.parametrize("flags", [[], ["--json"]])
def test_page_text_ends_quietly_when_its_output_is_closed(tmp_path, flags):
    saved = tmp_path / "long.html"
    saved.write_text("<html>" + "<p>many words here</p>" * 20_000 + "</html>")
    with subprocess.Popen(
        [str(FOLDER / "page-text"), str(saved), *flags],
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as running:
        assert running.stdout.read(4)
        running.stdout.close()
        err = running.stderr.read()
        code = running.wait(timeout=30)
    assert (code, err) == (141, b"")


@waiting
@pytest.mark.parametrize("command", ["fetch-page", "save-page"])
def test_a_short_output_closed_before_it_is_written_ends_quietly(site, folders, command):
    sources, text = folders
    site.routes["/p"] = page(text="words " * 150)
    arguments = [site.url("/p")]
    if command == "save-page":
        arguments += ["--name", "p", "--into", str(sources), "--text-into", str(text)]
    reading, writing = os.pipe()
    os.close(reading)
    try:
        done = subprocess.run(
            [str(FOLDER / command), *arguments],
            env=ENV,
            check=False,
            stdout=writing,
            stderr=subprocess.PIPE,
            timeout=30,
        )
    finally:
        os.close(writing)
    assert (done.returncode, done.stderr) == (141, b"")
    if command == "save-page":
        assert (sources / "p.html").exists() and (text / "p.html.txt").exists()


@waiting
def test_a_character_the_terminal_cannot_show_is_a_question_mark(tmp_path):
    saved = tmp_path / "p.html"
    saved.write_text("<html><p>café 中</p></html>", encoding="utf-8")
    code, out, err = run("page-text", saved, env=ASCII)
    assert (code, err) == (0, b"")
    assert out.endswith(b"\n\ncaf? ?\n")


@waiting
def test_json_for_such_a_terminal_is_escaped_and_loses_nothing(tmp_path):
    saved = tmp_path / "p.html"
    saved.write_text("<html><p>café 中</p></html>", encoding="utf-8")
    code, out, err = run("page-text", saved, "--json", env=ASCII)
    assert (code, err) == (0, b"")
    assert json.loads(out.decode("ascii"))["blocks"][0]["text"] == "café 中"


@waiting
def test_fetch_and_save_page_succeed_on_such_a_terminal(site, folders):
    sources, text = folders
    site.routes["/p"] = page(title="Café", text="words " * 150)
    code, out, err = run("fetch-page", site.url("/p"), env=ASCII)
    assert (code, err) == (0, b"")
    assert b"title: Caf?\n" in out
    where = ["--into", sources, "--text-into", text]
    code, out, err = run("save-page", site.url("/p"), "--name", "é", *where, env=ASCII)
    assert (code, err) == (0, b"")
    assert (sources / "é.html").exists()


def test_json_for_a_terminal_that_can_show_it_is_as_before(tmp_path):
    saved = tmp_path / "p.html"
    saved.write_text("<html><p>café 中</p></html>", encoding="utf-8")
    code, out, _ = run("page-text", saved, "--json")
    assert code == 0
    assert "café 中" in out.decode("utf-8")
