"""save-page: keep a web page as a source, with its text beside it."""

import argparse
import datetime
import os
import sys

from webtools import fetch_page
from webtools.htmlpage import choose, read_page
from webtools.page_text import plain_text

EXIT_USAGE = 2
EXIT_CANNOT_TELL = 6
EXIT_WRITE_FAILED = 9
EXIT_SHORT_TEXT = 10
SHORT_TEXT = 100  # words: fewer, and the page may build its text with JavaScript


class UsageError(Exception):
    """A mistake in the arguments: exit 2, nothing fetched."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{message}\n{self.format_usage().rstrip()}")


def _parser():
    parser = _Parser(
        prog="save-page",
        description="Keep a web page as a source, with its text beside it.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("url", metavar="URL", help="one http or https address")
    parser.add_argument("--name", metavar="NAME", help="the name to keep it under (NAME.html)")
    parser.add_argument("--into", metavar="DIR", required=True, help="the folder for the page")
    parser.add_argument(
        "--text-into", metavar="DIR", required=True, help="the folder for its text (NAME.html.txt)"
    )
    parser.add_argument("--timeout", metavar="SECONDS", default="30", help="as for fetch-page")
    return parser


class WriteFailed(Exception):
    """A file could not be written; the reason, in words."""


def _write_new(path, data):
    """Write a new file, never over one; WriteFailed if it cannot, leaving no part of it."""
    try:
        handle = open(path, "xb")  # noqa: SIM115 -- opened apart, so "exists" is told from a failed write
    except FileExistsError:
        raise WriteFailed(
            f"could not write {path}: it already exists (made while fetching), "
            "and save-page never writes over a file"
        ) from None
    except OSError as problem:
        raise WriteFailed(f"could not write {path}: {problem.strerror}") from None
    try:
        with handle:
            handle.write(data)
    except OSError as problem:
        os.remove(path)
        raise WriteFailed(f"could not write {path}: {problem.strerror}") from None


def _text_of(result, body):
    page = read_page(body, result["content_type"] or "")
    scope, blocks = choose(page)
    words = sum(len(block.text.split()) for block in blocks)
    header = {
        "url": result["url"],
        "final_url": result["final_url"],
        "fetched_at": result["fetched_at"],
        "title": result["title"],
        "status": result["status"],
        "scope": scope,
        "author": page.author or None,
        "words": words,
    }
    return plain_text(header, blocks), scope, words


BROWSER = "Nothing was saved; save it from a browser if it is needed."


def _what_came_back(result):
    verdict, status, detail = result["verdict"], result["status"], result["detail"]
    if verdict == "refused":
        return f"refused ({result['refused_by']})"
    if verdict in ("broken", "later"):
        return f"{verdict} (HTTP {status})"
    if verdict == "unreachable":
        return f"unreachable ({detail})"
    return f"could not tell ({detail or f'HTTP {status}'})"


class Outcome:
    """What became of one page: its exit code, and the line to say (to stdout if saved)."""

    def __init__(self, code, line, saved, warning=None):
        self.code = code
        self.line = line
        self.saved = saved
        self.warning = warning


def _not_saved(name, code, why):
    return Outcome(code, f"not saved {name}: {why}", saved=False)


def save_one(url, name, into, text_into, timeout, clock):
    """Fetch one page and keep it, or keep nothing."""
    result, body = fetch_page.fetch(url, timeout, clock)
    if result["verdict"] != "ok":
        why = f"{_what_came_back(result)}. {BROWSER}"
        return _not_saved(name, fetch_page.EXIT_FOR[result["verdict"]], why)
    if result["truncated"]:
        cap = fetch_page.PDF_CAP if result["kind"] == "pdf" else fetch_page.PAGE_CAP
        why = f"over the cap of {cap} bytes, so it was cut short. {BROWSER}"
        return _not_saved(name, fetch_page.EXIT_TRUNCATED, why)
    if result["kind"] == "pdf":
        pdf_path = os.path.join(into, name + ".pdf")
        try:
            _write_new(pdf_path, body)
        except WriteFailed as problem:
            return _not_saved(name, EXIT_WRITE_FAILED, f"{problem}. Nothing was saved.")
        return Outcome(0, f"saved {pdf_path} (a PDF: its text is left to sources-to-text)", True)
    if result["kind"] != "html":
        why = (
            "the answer is neither a web page nor a PDF "
            f"(content type {result['content_type'] or 'not given'})."
        )
        return _not_saved(name, EXIT_CANNOT_TELL, why)
    page_path = os.path.join(into, name + ".html")
    text_path = os.path.join(text_into, name + ".html.txt")
    text, scope, words = _text_of(result, body)
    try:
        _write_new(page_path, body)
    except WriteFailed as problem:
        return _not_saved(name, EXIT_WRITE_FAILED, f"{problem}. Nothing was saved.")
    try:
        _write_new(text_path, text.encode("utf-8"))
    except WriteFailed as problem:
        os.remove(page_path)
        why = f"{problem}; {page_path} was removed again, so nothing was left."
        return _not_saved(name, EXIT_WRITE_FAILED, why)
    line = f"saved {page_path} and {text_path} ({scope}, {words} words)"
    if words < SHORT_TEXT:
        warning = (
            f"{name} has only {words} words of text: the page may build its text with "
            "JavaScript. Check it, and save it from a browser if the text is missing."
        )
        return Outcome(EXIT_SHORT_TEXT, line, True, warning)
    return Outcome(0, line, True)


def check_folder(path):
    if not os.path.isdir(path):
        raise UsageError(f"{path} is not a folder: make it first, or name another")


def check_name(name, into, text_into):
    """UsageError unless NAME is a plain file name that no NAME.* in either folder already has."""
    if not name.strip() or "/" in name or os.sep in name or name.startswith("."):
        raise UsageError(
            f"{name!r} must be a plain file name: not empty, no '/', not starting with '.'"
        )
    for folder in (into, text_into):
        for existing in sorted(os.listdir(folder)):
            if existing.startswith(name + "."):
                raise UsageError(
                    f"{os.path.join(folder, existing)} already exists: save-page never writes "
                    "over a source; choose another name"
                )


def main(argv=None, clock=None):
    try:
        args = _parser().parse_args(argv)
        if args.name is None:
            raise UsageError("give --name NAME, the name to keep the page under")
        fetch_page.check_address(args.url)
        timeout = fetch_page.check_timeout(args.timeout)
        check_folder(args.into)
        check_folder(args.text_into)
        check_name(args.name, args.into, args.text_into)
    except (UsageError, fetch_page.UsageError) as problem:
        print(f"save-page: {problem}", file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as stop:  # --help
        return stop.code
    clock = clock or (lambda: datetime.datetime.now(datetime.timezone.utc))
    outcome = save_one(args.url, args.name, args.into, args.text_into, timeout, clock)
    if outcome.saved:
        print(outcome.line)
        if outcome.warning:
            print(f"save-page: {outcome.warning}", file=sys.stderr)
    else:
        print(f"save-page: {outcome.line}", file=sys.stderr)
    return outcome.code
