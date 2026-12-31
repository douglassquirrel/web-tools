"""save-page: keep a web page as a source, with its text beside it."""

import argparse
import datetime
import os
import sys
import time
from typing import NamedTuple
from unicodedata import normalize
from urllib.parse import unquote_to_bytes, urlsplit

from webtools import fetch_page
from webtools.htmlpage import (
    choose,
    is_text,
    read_page,
    said_of,
    what_it_seems,
    words_left_out,
)
from webtools.newfile import write_new
from webtools.output import held_ctrl_c, print_json, showable
from webtools.page_text import plain_text
from webtools.whole import held_back

EXIT_USAGE = 2
EXIT_CANNOT_TELL = 6
EXIT_WRITE_FAILED = 9
EXIT_SHORT_TEXT = 10
EXIT_MISREAD = 11
SHORT_TEXT = 100  # words: fewer, and the page may build its text with JavaScript
EXIT_STOPPED = 130
PAUSE = 1  # seconds, before a page from the host just fetched, in a list

HELP_EPILOG = """\
what it writes:
  an HTML page  DIR/NAME.html, exactly as fetched, and TEXTDIR/NAME.html.txt: a header (url,
                final_url, fetched_at, title, status, scope, author, words, detail: what there
                is to doubt about the page, and left_out: the words not in the text), a blank line, then
                the text as page-text gives it (the article where the page marks one)
  a PDF         DIR/NAME.pdf, and no text file: make its text with a PDF tool
  anything else nothing, in either folder

The line it prints says when the page came from another address than the one asked for: the site
may have sent its front page for one that is gone.

It never writes over a file: any NAME.* in either folder blocks NAME. Nothing is left
half-done. Nothing is sent anywhere but the request for the page.

with --from FILE: one 'URL NAME' to a line (blank lines and # comments skipped); it goes on
past a failure, says what became of each page, and ends with a tally. It waits 1 second
before a page from the same site as the page just fetched, to be polite.

with --json: one object per line with the text header fields, verdict and warning. Missing
values are null. left_out gives counts as in page-text --json. A saved page has verdict "ok".
Its warning is "short text", "mostly in a form" or "perhaps misread", otherwise null.
The full warning still goes to standard error. A dry run says "would fetch". A list gives
one object per entry and no tally.

exit codes (one page):
  0   saved
  2   usage error, nothing fetched (a name that is taken or not a plain file name, a folder
      that does not exist, not one http or https address)
  3   refused      4  broken      5  unreachable      6  could not tell, or neither a page nor
  7   later                                               a PDF
  8   over the cap, so nothing was saved
  9   could not write; nothing was left
  10  saved, but under 100 words of text outside forms: the page may build its text with
      JavaScript, or be a sign-in or consent page
  11  saved, but perhaps misread: the part taken is short and the whole page is not
      (at least 100 words and three times as many); page-text --whole gives it all
exit codes (--from):
  0   every page saved
  1   some page not saved, or a line that is not 'URL NAME'
  2   usage error
"""


class UsageError(Exception):
    """A mistake in the arguments: exit 2, nothing fetched."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{message}\n{self.format_usage().rstrip()}")


def _parser():
    options = "--into DIR --text-into DIR [--timeout SECONDS] [--dry-run] [--json]"
    parser = _Parser(
        prog="save-page",
        description="Keep a web page as a source, with its text beside it.",
        usage=(
            f"save-page URL --name NAME {options}\n"
            f"       save-page --from FILE {options}"
        ),
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("url", metavar="URL", nargs="?", help="one http or https address")
    parser.add_argument("--name", metavar="NAME", help="the name to keep it under (NAME.html)")
    parser.add_argument(
        "--from",
        dest="listing",
        metavar="FILE",
        help="many pages: one 'URL NAME' to a line (blank lines and # comments skipped)",
    )
    parser.add_argument("--into", metavar="DIR", required=True, help="the folder for the page")
    parser.add_argument(
        "--text-into", metavar="DIR", required=True, help="the folder for its text (NAME.html.txt)"
    )
    parser.add_argument("--timeout", metavar="SECONDS", default="30", help="as for fetch-page")
    parser.add_argument("--json", action="store_true", help="print one JSON object per page")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="say what would be fetched and written; fetch nothing",
    )
    return parser


class WriteFailed(Exception):
    """A file could not be written; the reason, in words."""


def _write_new(path, data):
    """Write a new file, whole and never over one; WriteFailed if it cannot."""
    try:
        write_new(path, data)
    except FileExistsError:
        raise WriteFailed(
            f"could not write {path}: it already exists (made while fetching), "
            "and save-page never writes over a file"
        ) from None
    except OSError as problem:
        raise WriteFailed(f"could not write {path}: {problem.strerror}") from None


def _count(blocks):
    return sum(len(block.text.split()) for block in blocks)


class _Reading(NamedTuple):
    """The text file for a page, and what is to be said of it."""

    text: str
    header: dict
    page_words: int
    outside_forms: int  # of the words
    left_out: str
    form: str  # what to say of a page whose words mostly stand in a form, or ""


def _of_a_form(words, outside_forms):
    in_forms = words - outside_forms
    if outside_forms >= SHORT_TEXT or in_forms <= outside_forms:
        return ""
    return (
        f"{in_forms} of its {words} words stand in a form: "
        "check that it is not a sign-in or consent page"
    )


def _header(result, note=None):
    """The text header, in file order, with unknown values left empty."""
    return {
        "url": result.get("url"),
        "final_url": result.get("final_url"),
        "fetched_at": result.get("fetched_at"),
        "title": result.get("title"),
        "status": result.get("status"),
        "scope": None,
        "author": None,
        "words": None,
        "detail": "; ".join(filter(None, (result.get("detail"), note))) or None,
        "left_out": None,
    }


def _text_of(result, body):
    page = read_page(body, result["content_type"] or "")
    scope, blocks = choose(page)
    words = _count(blocks)
    outside_forms = _count(block for block in blocks if not block.in_form)
    form = _of_a_form(words, outside_forms)
    header = _header(result, form)
    header.update(
        scope=scope,
        author=page.author or None,
        words=words,
        left_out=words_left_out(page, blocks),
    )
    left_out = said_of(header["left_out"], scope)
    page_words = _count(page.blocks)
    text = plain_text({**header, "left_out": left_out}, blocks)
    return _Reading(text, header, page_words, outside_forms, left_out, form)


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
    """What became of one page, for the plain line, JSON report and list tally."""

    def __init__(self, code, line, header, saved, warning=None, note=None):
        self.code = code
        self.line = line
        self.header = header
        self.saved = saved
        self.warning = warning  # for stderr, one page
        self.note = note  # added to the line, in a list
        self.in_doubt = False  # saved, though not known to be the page as it is
        self.sent_on = False  # saved from another address than the one asked for
        self.mostly_a_form = False  # saved, though perhaps a sign-in or consent page


def _not_saved(name, code, why, result):
    # Keep the site's explanation when fetching failed. A failure after fetching needs its own.
    note = why if result.get("verdict") == "ok" or not result.get("detail") else None
    header = _header(result, note)
    return Outcome(code, f"not saved {name}: {why}", header, saved=False)


def _write_both(page_path, page_bytes, text_path, text_bytes):
    """Write the page and its text, or neither: WriteFailed says what was left, which is nothing."""
    try:
        _write_new(page_path, page_bytes)
    except WriteFailed as problem:
        raise WriteFailed(f"{problem}. Nothing was saved.") from None
    try:
        _write_new(text_path, text_bytes)
    except WriteFailed as problem:
        os.remove(page_path)
        raise WriteFailed(
            f"{problem}; {page_path} was removed again, so nothing was left."
        ) from None


def _same_page_key(address):
    """What is left of an address without what changes on the way to the same page."""
    parts = urlsplit(address)
    usual = {"http": 80, "https": 443}[parts.scheme.lower()]
    host = parts.hostname.encode("idna").rstrip(b".").removeprefix(b"www.")
    port = parts.port or usual
    path = tuple(map(unquote_to_bytes, parts.path.rstrip("/").split("/")))
    query = tuple(
        tuple(map(unquote_to_bytes, field.split("=", 1)))
        for field in parts.query.replace("+", " ").split("&")
    )
    return host, None if port == usual else port, path, query


def sent_on(asked, final):
    """Whether a page came from another address than the one asked for.

    From http to https, with or without www. or a last /, it is the same one.
    """
    return _same_page_key(asked) != _same_page_key(final)


def save_one(url, name, into, text_into, timeout, clock):
    """Fetch one page and keep it, or keep nothing."""
    result, body = fetch_page.fetch(url, timeout, clock)
    if result["verdict"] != "ok":
        why = f"{showable(_what_came_back(result))}. {BROWSER}"
        return _not_saved(name, fetch_page.EXIT_FOR[result["verdict"]], why, result)
    if result["truncated"]:
        cap = fetch_page.PDF_CAP if result["kind"] == "pdf" else fetch_page.PAGE_CAP
        why = f"over the cap of {cap} bytes, so it was cut short. {BROWSER}"
        return _not_saved(name, fetch_page.EXIT_TRUNCATED, why, result)
    said = [result["detail"]] if result["detail"] else []
    elsewhere = sent_on(url, result["final_url"])
    if elsewhere:
        said.append(f"sent on to {result['final_url']}: check that it is the page")
    outcome = _keep(result, body, name, into, text_into, "".join(f"; {showable(s)}" for s in said))
    outcome.in_doubt = bool(result["detail"])
    outcome.sent_on = elsewhere
    return outcome


def _keep(result, body, name, into, text_into, doubt):
    """Write an ok page and its text, or a PDF; doubt is added to the line that says so."""
    if result["kind"] == "pdf":
        pdf_path = os.path.join(into, name + ".pdf")
        try:
            with held_ctrl_c(f"; {pdf_path} was saved"):
                _write_new(pdf_path, body)
        except WriteFailed as problem:
            return _not_saved(name, EXIT_WRITE_FAILED, f"{problem}. Nothing was saved.", result)
        note = "a PDF: no text file is written for it; make its text with a PDF tool"
        return Outcome(0, f"saved {pdf_path} ({note})" + doubt, _header(result, note), True)
    called = showable(result["content_type"] or "not given")
    if result["kind"] != "html":
        why = f"the answer is neither a web page nor a PDF (content type {called})."
        return _not_saved(name, EXIT_CANNOT_TELL, why, result)
    seems = what_it_seems(body, result["content_type"] or "")
    if seems:
        why = f"the site calls it a web page (content type {called}), but it seems to be {seems}."
        return _not_saved(name, EXIT_CANNOT_TELL, why, result)
    page_path = os.path.join(into, name + ".html")
    text_path = os.path.join(text_into, name + ".html.txt")
    text, header, page_words, outside_forms, left_out, form = _text_of(result, body)
    scope, words = header["scope"], header["words"]
    text_bytes = text.encode("utf-8")  # before anything is written, in case it cannot be
    try:
        with held_ctrl_c(f"; {page_path} and {text_path} were saved"), held_back():
            _write_both(page_path, body, text_path, text_bytes)
    except WriteFailed as problem:
        return _not_saved(name, EXIT_WRITE_FAILED, str(problem), result)
    omitted = f"; left out: {left_out}" if left_out else ""
    omitted += f"; {form}" if form else ""
    line = f"saved {page_path} and {text_path} ({scope}, {words} words){omitted}{doubt}"
    if words < SHORT_TEXT and page_words >= SHORT_TEXT and page_words >= 3 * words:
        warning = (
            f"{name} may be misread: the part taken ({scope}) holds {words} words, but the whole "
            f"page has {page_words}. Check it; page-text --whole gives the whole page."
        )
        note = f"perhaps misread: the whole page has {page_words} words; try page-text --whole"
        return Outcome(EXIT_MISREAD, line, header, True, warning, note)
    if form:
        outcome = Outcome(EXIT_SHORT_TEXT, line, header, True, f"{name}: {form}.")
        outcome.mostly_a_form = True
        return outcome
    if outside_forms < SHORT_TEXT:
        where = " outside its forms" if outside_forms < words else ""
        warning = (
            f"{name} has only {outside_forms} words of text{where}: the page may build its text with "
            "JavaScript. Check it, and save it from a browser if the text is missing."
        )
        note = "short text: check it in a browser"
        return Outcome(EXIT_SHORT_TEXT, line, header, True, warning, note)
    return Outcome(0, line, header, True)


def check_folder(path):
    if not os.path.isdir(path):
        raise UsageError(f"{path} is not a folder: make it first, or name another")
    try:
        os.listdir(path)  # name_taken must be able to
    except OSError as problem:
        raise UsageError(f"{path} cannot be read: {problem.strerror}") from None


def check_name_form(name):
    """UsageError unless NAME is a plain file name."""
    if not name.strip() or "/" in name or os.sep in name or name.startswith("."):
        raise UsageError(
            f"{name!r} must be a plain file name: not empty, no '/', not starting with '.'"
        )
    if not is_text(name):
        raise UsageError(f"{name!r} cannot be read as text: give another name")
    if "\0" in name:
        raise UsageError(f"{name!r} has a null character, which no file name can hold")


def name_taken(name, into, text_into):
    """Why NAME cannot be used (an existing NAME.* in either folder), or None."""
    prefix = name + "."
    folded = normalize("NFC", prefix).casefold()
    dots = prefix.count(".")
    for folder in (into, text_into):
        entries = set(os.listdir(folder))
        for existing in sorted(entries):
            if not existing.startswith(prefix):
                if not normalize("NFC", existing).casefold().startswith(folded):
                    continue
                # The lookup itself respects the spelling rules of this disk.
                alternate = prefix + existing.split(".", dots)[-1]
                if alternate in entries or not os.path.lexists(os.path.join(folder, alternate)):
                    continue
            return (
                f"{os.path.join(folder, existing)} already exists: save-page never writes "
                "over a source; choose another name"
            )
    return None


FAILED = 1  # in a list, a page that failed in a way save-page does not know
NOT_SAVED_AS = {
    FAILED: "failed",
    3: "refused",
    4: "broken",
    5: "unreachable",
    6: "could not tell",
    7: "later",
    8: "over the cap",
    9: "write failed",
}


def _parse_line(line):
    """(URL, NAME) from one line of a list; UsageError saying why not."""
    parts = line.split()
    if len(parts) != 2:
        raise UsageError(f"expected an address and a name, got {line.strip()!r}")
    url, name = parts
    fetch_page.check_address(url)
    check_name_form(name)
    return url, name


def would_write(name, into, text_into):
    page_path = os.path.join(into, name + ".html")
    text_path = os.path.join(text_into, name + ".html.txt")
    pdf_path = os.path.join(into, name + ".pdf")
    return f"would write: {page_path} and {text_path} (or {pdf_path}, if it is a PDF)"


def same_host(previous, url):
    """Whether url is on the host of the page fetched just before (previous, or None)."""
    if previous is None:
        return False
    return urlsplit(previous).hostname == urlsplit(url).hostname


def _report_json(outcome):
    verdict = "ok" if outcome.saved else NOT_SAVED_AS[outcome.code]
    warning = None
    if outcome.code == EXIT_SHORT_TEXT:
        warning = "mostly in a form" if outcome.mostly_a_form else "short text"
    elif outcome.code == EXIT_MISREAD:
        warning = "perhaps misread"
    print_json({**outcome.header, "verdict": verdict, "warning": warning})
    if not outcome.saved or outcome.sent_on:
        print(f"save-page: {showable(outcome.line)}", file=sys.stderr)
    if outcome.warning:
        print(f"save-page: {showable(outcome.warning)}", file=sys.stderr)


def _unfetched_json(url, verdict, detail):
    header = _header({"url": url, "detail": detail})
    print_json({**header, "verdict": verdict, "warning": None})


def save_many(
    listing, into, text_into, timeout, clock, out, dry_run=False, sleep=time.sleep, as_json=False
):
    """Each URL NAME line of the list, going on past failures; exit 0 only if all were saved."""
    saved = short = misread = in_doubt = elsewhere = forms = 0
    not_saved = {}
    seen = 0
    previous = None  # the address fetched just before, for the pause
    for number, line in enumerate(listing.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        seen += 1
        try:
            url, name = _parse_line(line)
        except (UsageError, fetch_page.UsageError) as problem:
            message = f"line {number}: not saved: {problem}"
            if as_json:
                _unfetched_json(None, "bad line", message)
            else:
                print(message, file=out)
            not_saved["bad line"] = not_saved.get("bad line", 0) + 1
            continue
        taken = name_taken(name, into, text_into)
        if taken:
            if as_json:
                _unfetched_json(url, "name taken", taken)
            else:
                print(f"not saved {name}: {taken}", file=out)
            not_saved["name taken"] = not_saved.get("name taken", 0) + 1
            continue
        if dry_run:
            saved += 1
            if as_json:
                _unfetched_json(url, "would fetch", would_write(name, into, text_into))
            else:
                print(f"would fetch: {showable(url)} as {name}", file=out)
            continue
        if same_host(previous, url):
            sleep(PAUSE)
        previous = url
        try:
            outcome = save_one(url, name, into, text_into, timeout, clock)
        except Exception as problem:  # noqa: BLE001 -- one page nobody foresaw must not end the list
            failure = showable(f"{type(problem).__name__}: {problem}")
            why = f"save-page failed on it ({failure}). {BROWSER}"
            outcome = _not_saved(name, FAILED, why, {"url": url})
        if as_json:
            _report_json(outcome)
        else:
            print(outcome.line + (f"; {outcome.note}" if outcome.note else ""), file=out)
        if outcome.saved:
            saved += 1
            short += outcome.code == EXIT_SHORT_TEXT and not outcome.mostly_a_form
            forms += outcome.mostly_a_form
            misread += outcome.code == EXIT_MISREAD
            in_doubt += outcome.in_doubt
            elsewhere += outcome.sent_on
        else:
            why = NOT_SAVED_AS[outcome.code]
            not_saved[why] = not_saved.get(why, 0) + 1
    if as_json:
        return 1 if not_saved else 0
    tally = f"{'would fetch' if dry_run else 'saved'} {saved} of {seen}"
    flagged = [f"{short} with short text"] if short else []
    flagged += [f"{misread} perhaps misread"] if misread else []
    flagged += [f"{forms} mostly in a form"] if forms else []
    flagged += [f"{in_doubt} in doubt"] if in_doubt else []
    flagged += [f"{elsewhere} sent on"] if elsewhere else []
    if flagged:
        tally += f" ({', '.join(flagged)})"
    if not_saved:
        counts = ", ".join(f"{why} {n}" for why, n in sorted(not_saved.items()))
        tally += f"; not saved {sum(not_saved.values())}: {counts}"
    print(tally, file=out)
    return 1 if not_saved else 0


def _read_listing(path):
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as handle:
            return handle.read()
    except OSError as problem:
        raise UsageError(f"{path} cannot be read: {problem.strerror}") from None


def main(argv=None, clock=None, sleep=None):
    try:
        args = _parser().parse_args(argv)
        if args.url and args.listing:
            raise UsageError("give an address or --from FILE, not both")
        if not args.url and not args.listing:
            raise UsageError(
                "give an address and --name, or --from FILE with one 'URL NAME' a line"
            )
        timeout = fetch_page.check_timeout(args.timeout)
        check_folder(args.into)
        check_folder(args.text_into)
        if args.listing:
            if args.name is not None:
                raise UsageError(
                    "--name goes with one address; with --from, each line names its page"
                )
            listing = _read_listing(args.listing)
        else:
            if args.name is None:
                raise UsageError("give --name NAME, the name to keep the page under")
            fetch_page.check_address(args.url)
            check_name_form(args.name)
            taken = name_taken(args.name, args.into, args.text_into)
            if taken:
                raise UsageError(taken)
    except (UsageError, fetch_page.UsageError) as problem:
        print(f"save-page: {problem}", file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as stop:  # --help
        return stop.code
    clock = clock or (lambda: datetime.datetime.now(datetime.timezone.utc))
    sleep = sleep or time.sleep
    try:
        return _run(args, listing if args.listing else None, timeout, clock, sleep)
    except KeyboardInterrupt as stop:
        print(f"save-page: stopped{stop}.", file=sys.stderr)
        return EXIT_STOPPED


def _run(args, listing, timeout, clock, sleep):
    if listing is not None:
        return save_many(
            listing, args.into, args.text_into, timeout, clock, sys.stdout, args.dry_run, sleep,
            as_json=args.json,
        )
    if args.dry_run:
        plan = would_write(args.name, args.into, args.text_into)
        if args.json:
            _unfetched_json(args.url, "would fetch", plan)
        else:
            print(f"would fetch: {showable(args.url)}")
            print(plan)
        return 0
    outcome = save_one(args.url, args.name, args.into, args.text_into, timeout, clock)
    if args.json:
        _report_json(outcome)
    elif outcome.saved:
        print(outcome.line)
        if outcome.warning:
            print(f"save-page: {outcome.warning}", file=sys.stderr)
    else:
        print(f"save-page: {outcome.line}", file=sys.stderr)
    return outcome.code
