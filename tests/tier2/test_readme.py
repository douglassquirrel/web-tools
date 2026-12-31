"""Check the README's offline console examples against the commands themselves."""

import re
from pathlib import Path

import pytest

from webtools import fetch_page, page_text, save_page

README = Path(__file__).resolve().parents[2] / "README.md"
COMMANDS = {
    "./fetch-page": fetch_page.main,
    "page-text": page_text.main,
    "./save-page": save_page.main,
}

STORY = """<!DOCTYPE html>
<html><head>
<title>Harbour reopens | Example Gazette</title>
<meta name="author" content="Sam Reporter">
<link rel="canonical" href="https://gazette.example.org/harbour">
</head><body>
<header>Example Gazette</header>
<nav>Home</nav>
<article>
<h1>Harbour reopens</h1>
<p>The harbour reopened on Monday,
<a href="https://council.example.org/notice">the council said</a>.</p>
<h2>What changes</h2>
<ul><li>Ferries run hourly</li><li>Parking is free until March</li></ul>
</article>
<footer>Contact</footer>
</body></html>
"""


def console_examples():
    readme = README.read_text(encoding="utf-8")
    for block in re.findall(r"^```console\n(.*?)^```$", readme, re.MULTILINE | re.DOTALL):
        # Drop only the blank separator before another prompt. Keep paragraph breaks.
        for example in re.split(r"\n(?=\$ )", block):
            prompt, _, output = example.partition("\n")
            yield prompt, output


# Require each prompt explicitly so a missing example or a lost --dry-run fails
# without running an arbitrary command from the README.
@pytest.mark.parametrize(
    "command",
    [
        "./fetch-page https://news.example.org/story --save story.html --dry-run",
        "page-text story.html",
        pytest.param(
            "page-text story.html --json",
            marks=pytest.mark.xfail(strict=True, reason="waiting for the code"),
        ),
        pytest.param(
            "./save-page https://news.example.org/story --name harbour --into sources "
            "--text-into sources/text --dry-run",
            marks=pytest.mark.xfail(strict=True, reason="waiting for the code"),
        ),
    ],
)
def test_readme_example(command, tmp_path, folders, monkeypatch, capsys):
    matches = [output for prompt, output in console_examples() if prompt == "$ " + command]
    assert len(matches) == 1, f"expected one README console example for {command}"

    monkeypatch.chdir(tmp_path)
    program, *args = command.split()
    if program == "page-text":
        (tmp_path / "story.html").write_text(STORY, encoding="utf-8")
    code = COMMANDS[program](args)
    out, err = capsys.readouterr()
    assert (code, err) == (0, "")
    assert out == matches[0]
