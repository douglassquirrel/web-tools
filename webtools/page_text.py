"""page-text: the readable text of a saved web page."""

import argparse
import json
import os
import re
import sys

from webtools.htmlpage import choose, decode, is_text, read_page

EXIT_USAGE = 2
EXIT_UNREADABLE = 3
EXIT_NOT_HTML = 4
EXIT_STOPPED = 130

SIGNATURES = (
    (b"%PDF", "a PDF"),
    (b"\x89PNG", "an image"),
    (b"\xff\xd8\xff", "an image"),
    (b"GIF8", "an image"),
    (b"PK\x03\x04", "a zip file (an epub, or a Word file, perhaps)"),
)
A_TAG = re.compile(r"<[a-zA-Z!/]")

HELP_EPILOG = """\
output:
  A header (url, title, author, scope), a blank line, then each block as a paragraph:
  headings as "#" marks to their level, list items as "- ", quotes as "> ", links as their text.
  Only the page's own article is given: the innermost <article>, <main> or role="main" that
  holds the headline (the first h1); with no headline, the first <main>, else the <article>
  with the most words. scope says which: "article", "main", or "whole page" when the page
  marks none (or with --whole).
  --json gives one object: url, title, author, scope, and blocks, each with kind (heading,
  paragraph, list item, quote), level (headings only), text, links (text and href),
  in_article, and styles (bold runs: each {"style": "bold", "text", "start"}, start being where
  the run begins in text).

It reads the file and nothing else: no request is made, and nothing is written.

exit codes:
  0  the text was given
  2  usage error
  3  the file is not there, is a folder, or cannot be read
  4  the file is not HTML (a PDF, an image, plain text ...)
"""


class Refusal(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal(f"{message}\n{self.format_usage().rstrip()}", EXIT_USAGE)


def _parser():
    parser = _Parser(
        prog="page-text",
        description="Give the readable text of a saved web page (an HTML file).",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("file", metavar="FILE", help="an HTML file")
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    parser.add_argument(
        "--whole", action="store_true", help="the whole page, even when it marks an article"
    )
    parser.add_argument(
        "--url", metavar="URL", help="the page's address (else its canonical link or og:url)"
    )
    return parser


def _read(path):
    if os.path.isdir(path):
        raise Refusal(f"{path} is a folder: give an HTML file.", EXIT_UNREADABLE)
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        raise Refusal(f"{path} is not there: check the name.", EXIT_UNREADABLE) from None
    except OSError as problem:
        raise Refusal(f"{path} cannot be read: {problem.strerror}.", EXIT_UNREADABLE) from None


def what_it_seems(body):
    """None for HTML; otherwise what the file seems to be, in words."""
    if not body.strip():
        return "empty"
    for signature, words in SIGNATURES:
        if body.startswith(signature):
            return words
    if b"\x00" in body[:1024]:
        return "binary data"
    if not A_TAG.search(decode(body[:4096])):
        return "plain text"
    return None


def _shown(block):
    if block.kind == "heading":
        return "#" * block.level + " " + block.text
    if block.kind == "list item":
        return "- " + block.text
    if block.kind == "quote":
        return "> " + block.text
    return block.text


def _as_json(block):
    data = {"kind": block.kind}
    if block.kind == "heading":
        data["level"] = block.level
    data.update(
        text=block.text, links=block.links, in_article=block.in_article, styles=block.styles
    )
    return data


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if args.url and not is_text(args.url):
            raise Refusal(f"{args.url!r} cannot be read as text: give the address", EXIT_USAGE)
        body = _read(args.file)
        seems = what_it_seems(body)
        if seems:
            raise Refusal(
                f"{args.file} seems to be {seems}; page-text reads HTML only.", EXIT_NOT_HTML
            )
        page = read_page(body)
    except Refusal as problem:
        print(f"page-text: {problem}", file=sys.stderr)
        return problem.code
    except SystemExit as stop:  # --help
        return stop.code
    except KeyboardInterrupt:
        print("page-text: stopped.", file=sys.stderr)
        return EXIT_STOPPED
    scope, blocks = choose(page, whole=args.whole)
    header = {
        "url": args.url or page.canonical or page.og_url or None,
        "title": page.title or None,
        "author": page.author or None,
        "scope": scope,
    }
    if args.json:
        header["blocks"] = [_as_json(block) for block in blocks]
        print(json.dumps(header, ensure_ascii=False))
        return 0
    sys.stdout.write(plain_text(header, blocks))
    return 0


def plain_text(header, blocks):
    """The plain output: `name: value` header lines, a blank line, then each block as a paragraph."""
    parts = ["\n".join(f"{key}: {'' if value is None else value}" for key, value in header.items())]
    parts += [_shown(block) for block in blocks]
    return "\n\n".join(parts) + "\n"
