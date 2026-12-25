"""fetch-page: fetch one web page safely and say what came back."""

import argparse
import datetime
import http.client
import json
import math
import os
import re
import socket
import ssl
import sys
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urljoin, urlsplit

from webtools.htmlpage import kind_of, read_page

EXIT_USAGE = 2
EXIT_TRUNCATED = 8
EXIT_SAVE_FAILED = 9
EXIT_STOPPED = 130

# A refusal that arrives looking like a page: each test has a name, reported as refused_by.
BOT_TITLES = (
    "just a moment",
    "access denied",
    "attention required",
    "are you a robot",
    "verify you are human",
    "verify you are a human",
    "security check",
    "verification required",
    "complete this challenge",
    "checking your browser",
    "one more step",
)
SIGN_IN_PATH_PARTS = {"login", "signin", "sign-in", "sign_in"}
SIGN_IN_HOST_STARTS = ("accounts.", "login.", "signin.", "auth.", "sso.")
# Cloudflare's scripts/jsd/ is its passive script, put on ordinary pages it lets through.
CHALLENGE_PLATFORM = re.compile(
    rb"challenge-platform(?!\\?/(?:h\\?/[^/\\]+\\?/)?scripts\\?/jsd\\?/)"
)
CHALLENGE_MARKERS = (
    b"cf-chl-",
    b"g-recaptcha",
    b"h-captcha",
    b"cf-turnstile",
    b"friendlycaptcha",
    b"frc-captcha",
)
SMALL_PAGE = 50 * 1024
PASSWORD_FIELD = re.compile(rb"<input[^>]*type\s*=\s*[\"']?password", re.IGNORECASE)
ARTICLE_TAG = re.compile(rb"<article[\s>]", re.IGNORECASE)


def is_sign_in_address(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host.startswith(SIGN_IN_HOST_STARTS):
        return True
    return any(part.lower() in SIGN_IN_PATH_PARTS for part in parts.path.split("/"))


def refusal_test(headers, final_url, kind, body, title):
    """The name of the first refusal test this answer fails, or None."""
    lowered = (title or "").lower().replace("…", "...")
    if any(phrase in lowered for phrase in BOT_TITLES):
        return "title"
    if is_sign_in_address(final_url):
        return "sign-in address"
    if headers.get("cf-mitigated", "").strip().lower() == "challenge":
        return "challenge header"
    if kind == "html" and len(body) < SMALL_PAGE:
        lowered_body = body.lower()
        if CHALLENGE_PLATFORM.search(lowered_body) or any(
            marker in lowered_body for marker in CHALLENGE_MARKERS
        ):
            return "challenge markup"
        no_article = not ARTICLE_TAG.search(body)
        if PASSWORD_FIELD.search(body) and no_article:
            return "password form"
        if b"captcha" in lowered_body and no_article:
            return "captcha"
    return None


def classify(status, headers, final_url, kind, body, title):
    """The verdict for one answer, and the name of the refusal test that fired (or None)."""
    if status in (401, 403):
        return ("refused", "status")
    if status in (404, 410):
        return ("broken", None)
    if status == 429:
        return ("later", None)
    test = refusal_test(headers, final_url, kind, body, title)
    if test:
        return ("refused", test)
    if status == 503:
        return ("later", None)
    if 200 <= status < 300:
        return ("ok", None)
    return ("could not tell", None)


class UsageError(Exception):
    """A mistake in the arguments: exit 2, nothing fetched."""


def check_address(address):
    """The address, unchanged, if it is one http(s) address; otherwise UsageError saying why."""
    if not address.strip():
        raise UsageError("no address was given: give one http or https address")
    if any(ch.isspace() or ord(ch) < 32 for ch in address):
        raise UsageError(
            f"{address!r} is not one address (it has a space or a line break): give one address"
        )
    parts = urlsplit(address)
    if parts.scheme.lower() not in ("http", "https"):
        raise UsageError(
            f"{address!r} cannot be fetched: only http and https addresses are, "
            "written in full (https://...)"
        )
    if not parts.hostname:
        raise UsageError(f"{address!r} has no host: give an address like https://example.org/page")
    try:
        _ = parts.port  # reading it raises ValueError for a port that is not a number
    except ValueError:
        raise UsageError(f"{address!r} has a port that is not a number") from None
    return address


HELP_EPILOG = """\
verdicts:
  ok              the page came back (2xx, and not a refusal)
  broken          404 or 410: the page is not there
  refused         401 or 403, or a bot check or sign-in page (refused_by names the test)
  later           429, or 503 with no sign of a bot check: the site may answer later
  unreachable     no answer: a name that does not resolve, a refused connection, a timeout
  could not tell  anything else, or too many redirects (the status says more)

exit codes:
  0  ok (and saved, if --save was given)
  2  usage error: nothing was fetched
  3  refused
  4  broken
  5  unreachable
  6  could not tell
  7  later
  8  ok, but the body was over the cap, so nothing was saved
  9  ok, but saving failed

It sends nothing but the request for the page (and its redirects): no cookies, no stored state,
no archive service, no lookup, no telemetry. It names itself as a browser does, except to
Wikimedia's sites (Wikipedia and its sisters), whose policy asks tools to say who they are:
there, and everywhere with --named, it sends
"web-tools-fetch-page/1 (https://github.com/douglassquirrel/web-tools)".
With --user-agent it sends the text given instead, everywhere.
"""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{message}\n{self.format_usage().rstrip()}")


def _parser():
    parser = _Parser(
        prog="fetch-page",
        description="Fetch one web page safely and say what came back.",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("url", metavar="URL", help="one http or https address")
    parser.add_argument(
        "--save", metavar="FILE", help="write the body, exactly as fetched, to FILE (a new file)"
    )
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    parser.add_argument(
        "--timeout",
        metavar="SECONDS",
        default="30",
        help="give up on a silent site after this long (default 30)",
    )
    agent = parser.add_mutually_exclusive_group()
    agent.add_argument(
        "--user-agent",
        metavar="TEXT",
        help="send exactly this as the User-Agent, to every site (not with --named)",
    )
    agent.add_argument(
        "--named",
        action="store_true",
        help="tell any site that the request comes from this program, for a service meant for "
        "programs (the name sent, below, gives this repository's address)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="say what would be fetched and saved; fetch nothing"
    )
    return parser


def check_timeout(text):
    try:
        value = float(text)
    except ValueError:
        value = None
    if value is None or not math.isfinite(value) or value <= 0:
        raise UsageError(f"the timeout must be a positive number of seconds, not {text!r}")
    return value


def _check_save(path):
    if path is None:
        return None
    if os.path.lexists(path):
        raise UsageError(
            f"{path} already exists: fetch-page never writes over a file; name a new one"
        )
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        raise UsageError(f"the folder for {path} does not exist: make it first, or name another")
    return path


def _header_text(flag, text, charset):
    """The text, unchanged, if it can be sent as a header; otherwise UsageError saying why."""
    if not text.strip():
        raise UsageError(f"the text for {flag} is empty: give the text to send")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise UsageError(
            f"{text!r} has a control character (a line break, say): {flag} takes plain text"
        )
    try:
        text.encode(charset)
    except UnicodeEncodeError as problem:
        raise UsageError(
            f"{text[problem.start]!r} in the text for {flag} cannot be sent in a request's header"
        ) from None
    return text


def _extra_headers(args):
    """The headers the flags ask for, to send with every request."""
    extra = {}
    if args.named:
        extra["User-Agent"] = NAMED_AGENT
    if args.user_agent is not None:
        extra["User-Agent"] = _header_text("--user-agent", args.user_agent, "ascii")
    return extra


def main(argv=None, clock=None):
    try:
        args = _parser().parse_args(argv)
        check_address(args.url)
        check_timeout(args.timeout)
        _check_save(args.save)
        extra = _extra_headers(args)
    except UsageError as problem:
        print(f"fetch-page: {problem}", file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as stop:  # --help
        return stop.code
    if args.dry_run:
        agent = extra.get("User-Agent") or user_agent_for(args.url)
        if args.json:
            would = {
                "would_fetch": args.url,
                "would_send_user_agent": agent,
                "would_save_to": args.save,
            }
            print(json.dumps(would, ensure_ascii=False))
        else:
            print(f"would fetch: {args.url}")
            print(f"would send User-Agent: {agent}")
            print(f"would save to: {args.save}" if args.save else "would save: nothing (no --save)")
        return 0
    clock = clock or (lambda: datetime.datetime.now(datetime.timezone.utc))
    try:
        result, body = fetch(args.url, check_timeout(args.timeout), clock, extra)
    except KeyboardInterrupt:
        print("fetch-page: stopped; nothing was saved.", file=sys.stderr)
        return EXIT_STOPPED
    code = EXIT_FOR[result["verdict"]]
    warning = _warning(result)
    if args.save and warning:
        warning += " Nothing was saved."
    elif args.save and result["truncated"]:
        cap = PDF_CAP if result["kind"] == "pdf" else PAGE_CAP
        warning = (
            f"the body is over the cap of {cap} bytes, so it was cut short and nothing was saved."
        )
        code = EXIT_TRUNCATED
    elif args.save:
        try:
            _save(args.save, body)
            result["saved"] = args.save
        except SaveFailed as problem:
            warning = str(problem)
            code = EXIT_SAVE_FAILED
    _report(result, args.json)
    if warning:
        print(f"fetch-page: {warning}", file=sys.stderr)
    return code


EXIT_FOR = {"ok": 0, "refused": 3, "broken": 4, "unreachable": 5, "could not tell": 6, "later": 7}
FIELDS = (
    "verdict",
    "refused_by",
    "url",
    "final_url",
    "status",
    "content_type",
    "kind",
    "title",
    "size",
    "truncated",
    "fetched_at",
    "last_modified",
    "saved",
    "detail",
)
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15"
)
# Wikimedia's policy asks automated clients to name themselves and say how to reach their maker,
# and limits generic agents; other sites may refuse anything that does not look like a browser.
NAMED_AGENT = "web-tools-fetch-page/1 (https://github.com/douglassquirrel/web-tools)"
WIKIMEDIA = (
    "wikipedia.org",
    "wikimedia.org",
    "wiktionary.org",
    "wikidata.org",
    "wikiquote.org",
    "wikibooks.org",
    "wikisource.org",
    "wikinews.org",
    "wikiversity.org",
    "wikivoyage.org",
    "mediawiki.org",
)


def user_agent_for(url):
    """The named agent for Wikimedia's sites and their subdomains, the browser-like one elsewhere."""
    host = (urlsplit(url).hostname or "").lower()
    if any(host == site or host.endswith("." + site) for site in WIKIMEDIA):
        return NAMED_AGENT
    return USER_AGENT


REQUEST_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
    "Accept-Language": "en",
    "Accept-Encoding": "identity",
    "Connection": "close",
}
MAX_REDIRECTS = 5
REDIRECTS = (301, 302, 303, 307, 308)
PATH_SAFE = "/%;:@&=+$,!~*'()-._"
QUERY_SAFE = PATH_SAFE + "?"
PAGE_CAP = 2 * 1024 * 1024
PDF_CAP = 50 * 1024 * 1024
SNIFF = 1024


class Unanswered(Exception):
    """No answer came: the verdict is unreachable."""


class Unreadable(Exception):
    """Something came, but not an HTTP answer that can be read: could not tell."""


def _get(url, timeout, extra):
    """One GET, no redirects followed: (status, headers, body, truncated).

    Raises Unanswered or Unreadable, with the reason in plain words, for every way it can fail.
    """
    host = urlsplit(url).hostname
    try:
        return _get_once(url, timeout, extra)
    except socket.gaierror:
        raise Unanswered(f"the name {host} does not resolve") from None
    except ConnectionRefusedError:
        raise Unanswered(f"the connection to {host} was refused") from None
    except socket.timeout:
        raise Unanswered(f"no answer within {timeout:g} seconds from {host}") from None
    except http.client.RemoteDisconnected:
        raise Unanswered(f"{host} closed the connection without answering") from None
    except ssl.SSLError as problem:
        raise Unreadable(f"the secure connection failed: {problem}") from None
    except http.client.HTTPException as problem:
        raise Unreadable(f"the answer was not readable HTTP ({type(problem).__name__})") from None
    except OSError as problem:
        raise Unanswered(
            f"the connection to {host} failed: {problem.strerror or problem}"
        ) from None


def _get_once(url, timeout, extra):
    parts = urlsplit(url)
    if parts.scheme.lower() == "https":
        connection = http.client.HTTPSConnection(
            parts.hostname, parts.port, timeout=timeout, context=ssl.create_default_context()
        )
    else:
        connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=timeout)
    target = quote(parts.path or "/", safe=PATH_SAFE)
    if parts.query:
        target += "?" + quote(parts.query, safe=QUERY_SAFE)
    try:
        sent = {**REQUEST_HEADERS, "User-Agent": user_agent_for(url), **extra}
        connection.request("GET", target, headers=sent)
        response = connection.getresponse()
        headers = {name.lower(): value for name, value in response.getheaders()}
        first = response.read(SNIFF)
        kind = kind_of(headers.get("content-type", ""), first)
        cap = PDF_CAP if kind == "pdf" else PAGE_CAP
        rest = response.read(max(cap + 1 - len(first), 0))
        body = first + rest
        truncated = len(body) > cap
        return response.status, headers, body[:cap], truncated
    finally:
        connection.close()


def _in_utc(moment):
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def last_modified_of(headers):
    """The Last-Modified time in UTC, or None: missing, unreadable, or with no time zone."""
    try:
        moment = parsedate_to_datetime(headers.get("last-modified", ""))
        # A time with no zone is not known to be UTC, so it is not given as if it were.
        return _in_utc(moment) if moment.tzinfo else None
    except (TypeError, ValueError, IndexError, OverflowError):  # how it fails varies by version
        return None


def fetch(url, timeout, clock, extra=None):
    """Fetch one address and return the facts about it (a dict of FIELDS) and the body.

    extra: headers to send with every request, in place of any of the same name.
    """
    result = dict.fromkeys(FIELDS)
    result.update(url=url, final_url=url, truncated=False)
    result["fetched_at"] = _in_utc(clock())
    current = url
    hops = 0
    while True:
        result["final_url"] = current
        try:
            status, headers, body, truncated = _get(current, timeout, extra or {})
        except Unanswered as problem:
            result.update(verdict="unreachable", detail=str(problem))
            return result, b""
        except Unreadable as problem:
            return _cannot_tell(result, str(problem))
        result["status"] = status
        if status not in REDIRECTS:
            break
        location = headers.get("location", "").strip()
        if not location:
            return _cannot_tell(result, f"a {status} redirect with no address to go to")
        if hops == MAX_REDIRECTS:
            return _cannot_tell(
                result, f"more than {MAX_REDIRECTS} redirects; the next was to {location}"
            )
        following = urljoin(current, location)
        if urlsplit(following).scheme.lower() not in ("http", "https"):
            return _cannot_tell(result, f"a redirect to {following}, which is not http or https")
        current = following
        hops += 1
    content_type = headers.get("content-type", "")
    kind = kind_of(content_type, body[:SNIFF])
    title = (read_page(body, content_type).title or None) if kind == "html" else None
    verdict, refused_by = classify(status, headers, current, kind, body, title)
    result.update(
        verdict=verdict,
        refused_by=refused_by,
        status=status,
        content_type=content_type or None,
        kind=kind,
        title=title,
        size=len(body),
        truncated=truncated,
        last_modified=last_modified_of(headers),
    )
    wait = headers.get("retry-after", "").strip()
    if verdict == "later" and wait:
        unit = f"{wait} seconds" if wait.isdigit() else f"until {wait}"
        result["detail"] = f"the site asks to wait {unit}"
    return result, body


def _cannot_tell(result, detail):
    result.update(verdict="could not tell", detail=detail)
    return result, b""


def _warning(result):
    """The plain message on stderr for anything but ok, or None."""
    verdict, status, detail = result["verdict"], result["status"], result["detail"]
    if verdict == "refused":
        why = f"HTTP {status}" if result["refused_by"] == "status" else result["refused_by"]
        return (
            f"the site refused ({why}): it gave a bot check or sign-in page, not the page. "
            "Open it in a browser if you need it."
        )
    if verdict == "broken":
        return f"the page is not there (HTTP {status}). Check the address."
    if verdict == "later":
        wait = f": {detail}" if detail else ""
        return f"the site asked to be tried later (HTTP {status}){wait}. Try again later."
    if verdict == "unreachable":
        return f"{detail}. Check the address and the connection."
    if verdict == "could not tell":
        return f"could not tell what came back: {detail or f'HTTP {status}'}."
    return None


class SaveFailed(Exception):
    """The page was fetched, but could not be saved: exit 9."""


def _save(path, body):
    """Write body to path, which must not exist; never writes over a file."""
    try:
        handle = open(path, "xb")  # noqa: SIM115 -- opened apart, so "exists" is told from a failed write
    except FileExistsError:
        raise SaveFailed(
            f"could not save to {path}: it already exists now (made while fetching), "
            "and fetch-page never writes over a file"
        ) from None
    except OSError as problem:
        raise SaveFailed(f"could not save to {path}: {problem.strerror}") from None
    try:
        with handle:
            handle.write(body)
    except OSError as problem:
        os.remove(path)
        raise SaveFailed(
            f"could not save to {path}: {problem.strerror}; nothing was left"
        ) from None


def _shown(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _report(result, as_json):
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        for field in FIELDS:
            print(f"{field}: {_shown(result[field])}")
