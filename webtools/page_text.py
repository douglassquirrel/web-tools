"""page-text: the readable text of a saved web page."""

import argparse
import os
import sys
from urllib.parse import urljoin, urlsplit

from webtools.htmlpage import (
    choose,
    is_text,
    page_codec,
    read_page,
    said_of,
    what_it_seems,
    words_left_out,
)
from webtools.output import print_json, showable

EXIT_USAGE = 2
EXIT_UNREADABLE = 3
EXIT_NOT_HTML = 4
EXIT_STOPPED = 130

HELP_EPILOG = """\
output:
  A header (url, title, author, scope, left_out), a blank line, then each block as a paragraph:
  headings as "#" marks to their level, list items as "- ", quotes as "> ", links as their text.
  Only the page's own article is given: the innermost <article>, <main> or role="main" that
  holds the headline (the first h1); with no headline, the first <main>, else the <article>
  with the most words. scope says which: "article", "main", or "whole page" when the page
  marks none (or with --whole). left_out says how many words of the page are not in the text, and
  where they stood (outside the article, in menus ...).
  A raised figure is given as 10^6 or 2^(n+1), a lowered one as CO_2, a footnote's link as [4], and a formula as
  [formula].
  --json gives one object: url, title, author, scope, left_out (numbers), and blocks, each with kind
  (heading, paragraph, list item, quote), level (headings only), text, links (text, href, absolute_url),
  in_article, in_form, and styles (bold runs: each {"style": "bold", "text", "start"}, start being where
  the run begins in text). Each href stays as written. For absolute_url, page-text resolves the
  first <base href> against the header url, then each link against that base. A missing or empty
  base uses the header url. absolute_url is null if the page address or base is unusable, the
  link's href is empty or the link cannot be resolved.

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


def _charset(name):
    codec = page_codec(name)
    if codec is None:
        raise Refusal(f"--charset: unknown character set for HTML: {name!r}.", EXIT_USAGE)
    return codec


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
    parser.add_argument(
        "--charset",
        metavar="NAME",
        type=_charset,
        help="read the file as NAME (e.g. UTF-16LE), overriding any byte-order mark or meta tag. "
        "A wrong choice can garble text. Unreadable bytes become �.",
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


def _shown(block):
    if block.kind == "heading":
        return "#" * block.level + " " + block.text
    if block.kind == "list item":
        return "- " + block.text
    if block.kind == "quote":
        return "> " + block.text
    return block.text


def _has_host(parts):
    # urlsplit alone accepts a bad port or an empty label in the host name.
    if not parts.hostname or any(ch.isspace() for ch in parts.hostname):
        return False
    _ = parts.port
    parts.hostname.encode("idna")
    return True


def _absolute_url(page_url, href):
    href = href.strip()
    if not page_url or not href:
        return None
    try:
        page = urlsplit(page_url)
        if not page.scheme or not _has_host(page):
            return None
        link = urlsplit(href)
        if (href.startswith("//") or link.scheme in ("http", "https")) and not _has_host(link):
            return None
        address = urljoin(page_url, href)
        return address if urlsplit(address).scheme else None
    except ValueError:
        return None


def _as_json(block, base_url):
    data = {"kind": block.kind}
    if block.kind == "heading":
        data["level"] = block.level
    data.update(
        text=block.text,
        links=[
            {**link, "absolute_url": _absolute_url(base_url, link["href"])}
            for link in block.links
        ],
        in_article=block.in_article,
        in_form=block.in_form,
        styles=block.styles,
    )
    return data


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if args.url and not is_text(args.url):
            raise Refusal(f"{args.url!r} cannot be read as text: give the address", EXIT_USAGE)
        body = _read(args.file)
        seems = what_it_seems(body, charset=args.charset)
        if seems:
            raise Refusal(
                f"{args.file} seems to be {seems}; page-text reads HTML only.", EXIT_NOT_HTML
            )
        page = read_page(body, charset=args.charset)
    except Refusal as problem:
        print(f"page-text: {problem}", file=sys.stderr)
        return problem.code
    except SystemExit as stop:  # --help
        return stop.code
    except KeyboardInterrupt:
        print("page-text: stopped.", file=sys.stderr)
        return EXIT_STOPPED
    scope, blocks = choose(page, whole=args.whole)
    left_out = words_left_out(page, blocks)
    header = {
        "url": args.url or page.canonical or page.og_url or None,
        "title": page.title or None,
        "author": page.author or None,
        "scope": scope,
    }
    if args.json:
        header["left_out"] = left_out
        base_url = header["url"]
        if page.base_href:
            base_url = _absolute_url(base_url, page.base_href)
        header["blocks"] = [_as_json(block, base_url) for block in blocks]
        print_json(header)
        return 0
    header["left_out"] = said_of(left_out, scope)
    print(plain_text(header, blocks), end="")
    return 0


def plain_text(header, blocks):
    """The plain output: `name: value` header lines, a blank line, then each block as a paragraph."""
    lines = [
        f"{key}: {'' if value is None else showable(str(value))}" for key, value in header.items()
    ]
    parts = ["\n".join(lines)]
    parts += [_shown(block) for block in blocks]
    return "\n\n".join(parts) + "\n"
