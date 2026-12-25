"""fetch-page: fetch one web page safely and say what came back."""

import argparse
import datetime
import http.client
import ipaddress
import os
import re
import socket
import ssl
import sys
from email.utils import format_datetime, parsedate_to_datetime
from typing import NamedTuple
from urllib.parse import quote, urljoin, urlsplit

from webtools.htmlpage import is_text, kind_of, read_page
from webtools.newfile import write_new
from webtools.output import held_ctrl_c, print_json, showable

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
CHALLENGE_HEADERS = (
    ("cf-mitigated", ("challenge",)),  # Cloudflare
    ("x-amzn-waf-action", ("challenge", "captcha")),  # Amazon
)
PACKINGS = {"gzip", "x-gzip", "deflate", "compress", "x-compress", "br", "zstd", "dcb", "dcz"}
GZIP_START = b"\x1f\x8b"
WEB_IPV6 = ipaddress.ip_network("2000::/3")  # all that is given out to the web so far
NAT64 = ipaddress.ip_network("64:ff9b::/96")  # an IPv4 address, for a network that has only IPv6
PROXIES = ipaddress.ip_network(
    "198.18.0.0/15"
)  # kept for tests; some proxies and VPNs give one to each site
SMALL_PAGE = 50 * 1024
NAME_WITHOUT_DOT = re.compile(r"[a-z][a-z0-9-]*")  # not 2130706433, which is a number written oddly
LOCAL_ENDINGS = (".localhost", ".local", ".lan", ".internal", ".home.arpa", ".test")
NUMBER_WITH_CARD = re.compile(r"[0-9a-f:]+%[a-z0-9]+")  # fe80::1%en0: by which network card
PASSWORD_FIELD = re.compile(rb"<input[^>]*type\s*=\s*[\"']?password", re.IGNORECASE)
ARTICLE_TAG = re.compile(rb"<article[\s>]", re.IGNORECASE)


def is_sign_in_address(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host.startswith(SIGN_IN_HOST_STARTS):
        return True
    return any(part.lower() in SIGN_IN_PATH_PARTS for part in parts.path.split("/"))


def _is_small(headers, body, truncated):
    """Whether the whole page is known to be small: of one cut short, by its Content-Length."""
    if not truncated:
        return len(body) < SMALL_PAGE
    length = headers.get("content-length", "").strip()
    return bool(re.fullmatch(r"[0-9]{1,5}", length)) and int(length) < SMALL_PAGE


def refusal_test(headers, final_url, kind, body, title, truncated=False):
    """The name of the first refusal test this answer fails, or None."""
    lowered = (title or "").lower().replace("…", "...")
    if any(phrase in lowered for phrase in BOT_TITLES):
        return "title"
    if is_sign_in_address(final_url):
        return "sign-in address"
    if any(headers.get(name, "").strip().lower() in said for name, said in CHALLENGE_HEADERS):
        return "challenge header"
    if kind == "html" and _is_small(headers, body, truncated):
        lowered_body = body.lower()
        if CHALLENGE_PLATFORM.search(lowered_body) or any(
            marker in lowered_body for marker in CHALLENGE_MARKERS
        ):
            return "challenge markup"
        # Of a page cut short, an article may lie past the cut.
        no_article = not truncated and not ARTICLE_TAG.search(body)
        if PASSWORD_FIELD.search(body) and no_article:
            return "password form"
        if b"captcha" in lowered_body and no_article:
            return "captcha"
    return None


def classify(status, headers, final_url, kind, body, title, conditional=False, truncated=False):
    """The verdict for one answer, and the name of the refusal test that fired (or None).

    conditional: whether the request asked for the page only if it had changed.
    truncated: whether the body was cut short, so that its size says nothing of the page's.
    """
    if status in (401, 403):
        return ("refused", "status")
    if status in (404, 410):
        return ("broken", None)
    if status == 429:
        return ("later", None)
    test = refusal_test(headers, final_url, kind, body, title, truncated)
    if test:
        return ("refused", test)
    if status == 503:
        return ("later", None)
    if status == 304 and conditional:
        return ("not changed", None)
    if status in (200, 203):  # 203 is a 200 passed on by a go-between; no other is a whole page
        return ("ok", None)
    return ("could not tell", None)


class Answer(NamedTuple):
    """One answer from a site, its redirect not followed."""

    status: int
    headers: dict  # names in lower case
    body: bytes  # as much of it as was read
    truncated: bool = False  # cut short by the cap
    broken_off: str = ""  # how it ended before all of it had come, in words
    chunked: bool = False  # sent in chunks that were put together
    open_ended: bool = False  # the site did not say how long it is
    public: bool = True  # whether it came from out on the web


def _packing(answer, kind):
    """How the site packed the answer, or None."""
    # Browsers pass over a name that is no packing, and so does this: some sites send "utf-8" here.
    said = answer.headers.get("content-encoding", "").strip()
    if {name.strip().lower() for name in said.split(",")} & PACKINGS:
        return said
    # Packed for the way only, or in chunks that http.client puts together only where it says no more.
    sent = answer.headers.get("transfer-encoding", "")
    ways = {name.strip().lower() for name in sent.split(",")}
    if ways & PACKINGS or ("chunked" in ways and not answer.chunked):
        return sent
    return "gzip" if kind != "other" and answer.body.startswith(GZIP_START) else None


def why_not_the_page(answer, kind):
    """Why an answer that seems ok is not the whole page, as it is; or None."""
    packing = _packing(answer, kind)
    if packing:
        return f"the site sent it packed ({packing}), which it was asked not to"
    if answer.broken_off:
        return answer.broken_off
    if not answer.body:
        return f"the site answered HTTP {answer.status} with nothing in it"
    return None


def _ip(address):
    """An IP address as it is, also when an IPv4 one is written as an IPv6 one (::ffff:1.2.3.4)."""
    ip = ipaddress.ip_address(address.partition("%")[0])
    return getattr(ip, "ipv4_mapped", None) or ip


def _carried(ip):
    """The IPv4 address that an IPv6 one leads to, or None."""
    if ip in NAT64:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.sixtofour


def is_public(address):
    """Whether an IP address is one of the web's, not kept for one machine or a private network."""
    ip = _ip(address)
    if ip.version == 6:
        carried = _carried(ip)
        return is_public(str(carried)) if carried else ip in WEB_IPV6 and ip.is_global
    return ip.is_global or ip in PROXIES


def is_near(address, own):
    """Whether an address is this machine's own, or in IPv6 on its own network, public or not."""
    ip, own_ip = _ip(address), _ip(own)
    if ip.version == own_ip.version == 6:
        return ip in ipaddress.ip_network((own_ip, 64), strict=False)
    return ip == own_ip


def may_be_local(address):
    """Whether an address is plainly local as written: a number, or a name the web does not have.

    Any other name may come from a page, and whoever has it can make it lead to this machine.
    """
    host = urlsplit(address).hostname.rstrip(".")
    if "%" in host and not NUMBER_WITH_CARD.fullmatch(host):
        return False
    try:
        _ip(host)
    except ValueError:
        return bool(NAME_WITHOUT_DOT.fullmatch(host)) or host.endswith(LOCAL_ENDINGS)
    return True


class UsageError(Exception):
    """A mistake in the arguments: exit 2, nothing fetched."""


def _is_web(address):
    return address.partition(":")[0].lower() in ("http", "https")


def _is_secure(address):
    return address.partition(":")[0].lower() == "https"


def _malformed(address):
    """What is wrong with the form of an http(s) address, in words to follow it, or None."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return "cannot be read as an address"
    if not parts.hostname:
        return "has no host"
    try:
        _ = parts.port  # reading it raises ValueError for one that cannot be used
    except ValueError:
        return "has a port that is not a number from 0 to 65535"
    try:
        parts.hostname.encode("idna")  # what the connection does first with a host name
    except UnicodeError:
        return "has a host name that cannot be looked up"
    return None


def check_address(address):
    """The address, unchanged, if it is one http(s) address; otherwise UsageError saying why."""
    if not address.strip():
        raise UsageError("no address was given: give one http or https address")
    if any(ch.isspace() or ord(ch) < 32 for ch in address):
        raise UsageError(
            f"{address!r} is not one address (it has a space or a line break): give one address"
        )
    if not is_text(address):
        raise UsageError(f"{address!r} cannot be read as text: give one address")
    if not _is_web(address):
        raise UsageError(
            f"{address!r} cannot be fetched: only http and https addresses are, "
            "written in full (https://...)"
        )
    problem = _malformed(address)
    if problem:
        raise UsageError(f"{address!r} {problem}: give an address like https://example.org/page")
    return address


HELP_EPILOG = """\
verdicts:
  ok              the page came back whole (200 or 203), as far as can be known, and is not a
                  refusal; detail says what there is to doubt
  not changed     304, to --if-none-match or --if-modified-since: the page is as it was
  broken          404 or 410: the page is not there
  refused         401 or 403, or a bot check or sign-in page (refused_by names the test)
  later           429, or 503 with no sign of a bot check: the site may answer later
  unreachable     no answer: a name that does not resolve, a refused connection, a timeout
  could not tell  anything else: a page that broke off or was sent packed, too many redirects, or
                  one that is not followed (detail or the status says more)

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
  10 not changed

Nothing is sent to this machine or a private network by a redirect from the web, or by a name that
leads there, unless you give its number (http://127.0.0.1:8000/) or a plainly local name (localhost).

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
        help="give up on a silent site after this long (default 30, at most 86400)",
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
        "--if-none-match",
        metavar="TEXT",
        help="answer only if the page has changed: TEXT is the etag an earlier fetch reported",
    )
    parser.add_argument(
        "--if-modified-since",
        metavar="TIME",
        help="the same, by time: TIME is the last_modified an earlier fetch reported "
        "(2026-12-25T14:05:09Z)",
    )
    parser.add_argument(
        "--max-bytes",
        metavar="N",
        help="read at most N bytes, in place of 2 MB for a page and 50 MB for a PDF",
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
    if value is None or not 0 < value <= LONGEST_TIMEOUT:  # nan and inf fail this too
        raise UsageError(
            "the timeout must be a number of seconds above 0 and "
            f"at most {LONGEST_TIMEOUT} (a day), not {text!r}"
        )
    return value


def _max_bytes(text):
    if text is None:
        return None
    if not re.fullmatch(r"[1-9][0-9]{0,30}", text):
        raise UsageError(f"--max-bytes takes a whole number of bytes above 0, not {text!r}")
    return int(text)


def _check_save(path):
    if path is None:
        return None
    if not is_text(path):
        raise UsageError(f"{path!r} cannot be read as text: give another file name")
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
    if args.if_none_match is not None:
        # Python reads headers as latin-1, so an etag it reported goes back as the bytes it was.
        extra["If-None-Match"] = _header_text("--if-none-match", args.if_none_match, "latin-1")
    if args.if_modified_since is not None:
        extra["If-Modified-Since"] = _http_time(args.if_modified_since)
    return extra


def _http_time(text):
    """A time as last_modified reports it, written as HTTP writes one."""
    try:
        moment = datetime.datetime.strptime(text, TIME_FORM)
    except ValueError:
        raise UsageError(
            f"--if-modified-since takes a time in UTC like 2026-12-25T14:05:09Z, not {text!r}"
        ) from None
    return format_datetime(moment.replace(tzinfo=datetime.timezone.utc), usegmt=True)


def main(argv=None, clock=None):
    try:
        args = _parser().parse_args(argv)
        check_address(args.url)
        check_timeout(args.timeout)
        _check_save(args.save)
        extra = _extra_headers(args)
        max_bytes = _max_bytes(args.max_bytes)
    except UsageError as problem:
        print(f"fetch-page: {problem}", file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as stop:  # --help
        return stop.code
    if args.dry_run:
        agent = extra.get("User-Agent") or user_agent_for(args.url)
        conditions = [(name, extra[name]) for name in CONDITIONS if name in extra]
        if args.json:
            would = {
                "would_fetch": args.url,
                "would_send_user_agent": agent,
                "would_save_to": args.save,
            }
            for name, value in conditions:
                would["would_send_" + name.lower().replace("-", "_")] = value
            print_json(would)
        else:
            print(f"would fetch: {showable(args.url)}")
            print(f"would send User-Agent: {showable(agent)}")
            for name, value in conditions:
                print(f"would send {name}: {showable(value)}")
            print(f"would save to: {args.save}" if args.save else "would save: nothing (no --save)")
        return 0
    clock = clock or (lambda: datetime.datetime.now(datetime.timezone.utc))
    try:
        result, body = fetch(args.url, check_timeout(args.timeout), clock, extra, max_bytes)
    except KeyboardInterrupt:
        print("fetch-page: stopped; nothing was saved.", file=sys.stderr)
        return EXIT_STOPPED
    code = EXIT_FOR[result["verdict"]]
    warning = _warning(result)
    if args.save and warning:
        warning += " Nothing was saved."
    elif args.save and result["truncated"]:
        cap = _cap_for(result["kind"], max_bytes)
        warning = (
            f"the body is over the cap of {cap} bytes, so it was cut short and nothing was saved."
        )
        code = EXIT_TRUNCATED
    elif args.save:
        try:
            with held_ctrl_c(f"; {args.save} was saved"):
                _save(args.save, body)
            result["saved"] = args.save
        except KeyboardInterrupt as stop:
            print(f"fetch-page: stopped{stop}.", file=sys.stderr)
            return EXIT_STOPPED
        except SaveFailed as problem:
            warning = str(problem)
            code = EXIT_SAVE_FAILED
    _report(result, args.json)
    if warning:
        print(f"fetch-page: {warning}", file=sys.stderr)
    return code


EXIT_FOR = {
    "ok": 0,
    "refused": 3,
    "broken": 4,
    "unreachable": 5,
    "could not tell": 6,
    "later": 7,
    "not changed": 10,
}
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
    "etag",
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
CONDITIONS = ("If-None-Match", "If-Modified-Since")
LONGEST_TIMEOUT = 24 * 60 * 60  # seconds; far longer ones overflow in the socket code
MAX_REDIRECTS = 5
REDIRECTS = (301, 302, 303, 307, 308)
PATH_SAFE = "/%;:@&=+$,!~*'()-._"
QUERY_SAFE = PATH_SAFE + "?"
PAGE_CAP = 2 * 1024 * 1024
PDF_CAP = 50 * 1024 * 1024
SNIFF = 1024
PIECE = 1024 * 1024
FOLD = re.compile(r"[\r\n]+[ \t]*")  # a header carried on to the next line
ALL_COUNT = ("content-encoding", "transfer-encoding")  # headers that may be given in several lines
# A year of two digits, between the month and the time: 25 Dec 26 14:05, 25-Dec-26 14:05.
TWO_DIGIT_YEAR = re.compile(r"\d[ -][a-z]+[ -]\d\d\s+\d\d?:", re.IGNORECASE)
TIME_FORM = "%Y-%m-%dT%H:%M:%SZ"


class Unanswered(Exception):
    """No answer came: the verdict is unreachable."""


class Unreadable(Exception):
    """Something came, but not an HTTP answer that can be read: could not tell."""


class NotPublic(Exception):
    """A page out on the web led to this machine or a private network: could not tell."""


def _cap_for(kind, max_bytes):
    return max_bytes or (PDF_CAP if kind == "pdf" else PAGE_CAP)


def _peer_address(sock):
    return sock.getpeername()[0]


def _own_address(sock):
    return sock.getsockname()[0]


class Connection(http.client.HTTPConnection):
    """A connection that looks at the address it has reached before anything is sent there.

    At the address and not the name, since any name can be made to point to this machine.
    """

    public_only = False
    public = None  # whether the address reached is public, once connected

    def connect(self):
        super().connect()
        address = _peer_address(self.sock)
        self.public = is_public(address) and not is_near(address, _own_address(self.sock))
        if self.public_only and not self.public:
            raise NotPublic(
                f"which is on this machine or a private network ({address}): nothing was sent there"
            )


class SecureConnection(http.client.HTTPSConnection, Connection):
    """The same: HTTPSConnection connects by way of Connection, and only then begins TLS."""


def _get(url, timeout, extra, max_bytes, public_only=False):
    """One GET, no redirects followed: an Answer.

    Raises Unanswered or Unreadable, with the reason in plain words, for every way it can fail;
    with public_only also NotPublic, before anything is sent.
    """
    host = urlsplit(url).hostname
    try:
        return _get_once(url, timeout, extra, max_bytes, public_only)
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


def _read_up_to(response, limit):
    """At most limit bytes of the body, and how it broke off, in words, or "".

    In pieces, since read(N) sets aside N bytes, however few come.
    """
    pieces = []
    broken_off = ""
    while limit > 0:
        try:
            piece = response.read(min(limit, PIECE))
        except socket.timeout:
            piece = b""
            broken_off = "the site stopped sending before the whole answer had come"
        except (http.client.IncompleteRead, OSError, ValueError) as problem:
            # ValueError: a length below 0 before a piece, in later Pythons.
            piece = getattr(problem, "partial", b"")
            broken_off = "the connection ended before the whole answer had come"
        pieces.append(piece)
        limit -= len(piece)
        if broken_off or not piece:
            break
    return b"".join(pieces), broken_off


def _headers_of(response):
    """The headers, their names in lower case; the last of a name counts, but all of ALL_COUNT."""
    headers = {}
    for name, value in response.getheaders():
        name, value = name.lower(), FOLD.sub(" ", value)
        if name in ALL_COUNT and name in headers:
            value = f"{headers[name]}, {value}"
        headers[name] = value
    return headers


def _location(headers):
    """The address a redirect gives, as text.

    Python reads headers as latin-1, a character for each byte. A site that writes an address in
    raw UTF-8 means its characters; of any other set only the bytes are known, and are sent back.
    """
    text = headers.get("location", "").strip(" \t\r\n")  # not all white space: a byte may look it
    raw = text.encode("latin-1", errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return "".join(chr(byte) if byte < 128 else f"%{byte:02X}" for byte in raw)


def _get_once(url, timeout, extra, max_bytes, public_only):
    parts = urlsplit(url)
    # Given no port, http.client looks for one in the host, and takes the end of an IPv6 one for it.
    port = parts.port
    if parts.scheme.lower() == "https":
        connection = SecureConnection(
            parts.hostname,
            443 if port is None else port,
            timeout=timeout,
            context=ssl.create_default_context(),
        )
    else:
        connection = Connection(parts.hostname, 80 if port is None else port, timeout=timeout)
    target = quote(parts.path or "/", safe=PATH_SAFE)
    if parts.query:
        target += "?" + quote(parts.query, safe=QUERY_SAFE)
    try:
        sent = {**REQUEST_HEADERS, "User-Agent": user_agent_for(url), **extra}
        connection.public_only = public_only
        connection.request("GET", target, headers=sent)
        response = connection.getresponse()
        open_ended = response.length is None and not response.chunked
        headers = _headers_of(response)
        first, broken_off = _read_up_to(response, SNIFF)
        kind = kind_of(headers.get("content-type", ""), first)
        cap = _cap_for(kind, max_bytes)
        rest = b""
        if not broken_off:
            rest, broken_off = _read_up_to(response, cap + 1 - len(first))
        body = first + rest
        truncated = len(body) > cap
        if truncated:
            broken_off = ""
        elif response.length and not broken_off:  # http.client says nothing of this
            promised = len(body) + response.length
            broken_off = f"the connection ended after {len(body)} of {promised} bytes"
        return Answer(
            response.status,
            headers,
            body[:cap],
            truncated,
            broken_off,
            bool(response.chunked),
            open_ended,
            connection.public,
        )
    finally:
        connection.close()


def _in_utc(moment):
    return moment.astimezone(datetime.timezone.utc).strftime(TIME_FORM)


def last_modified_of(headers):
    """The Last-Modified time in UTC, or None: missing, unreadable, or with no time zone."""
    text = headers.get("last-modified", "")
    try:
        moment = parsedate_to_datetime(text)
        # Some servers write year 1 for "no date", and the parser reads it as 2001.
        if str(moment.year) not in text and not TWO_DIGIT_YEAR.search(text):
            return None
        # A time with no zone is not known to be UTC, so it is not given as if it were.
        return _in_utc(moment) if moment.tzinfo else None
    except Exception:  # noqa: BLE001 -- the parser fails in many ways, UnboundLocalError among them
        return None


def fetch(url, timeout, clock, extra=None, max_bytes=None):
    """Fetch one address and return the facts about it (a dict of FIELDS) and the body.

    extra: headers to send with every request, in place of any of the same name.
    max_bytes: the most of the body to read, in place of the usual caps.
    """
    result = dict.fromkeys(FIELDS)
    result.update(url=url, final_url=url, truncated=False)
    result["fetched_at"] = _in_utc(clock())
    current = url
    hops = 0
    # The address given must be public unless it is plainly local; after one on the web, all must.
    public_only = not may_be_local(url)
    unprotected = None  # the address a redirect left https for
    while True:
        came_from, result["final_url"] = result["final_url"], current
        try:
            answer = _get(current, timeout, extra or {}, max_bytes, public_only)
        except Unanswered as problem:
            result.update(verdict="unreachable", detail=str(problem))
            return result, b""
        except Unreadable as problem:
            return _cannot_tell(result, str(problem))
        except NotPublic as problem:
            result["final_url"] = came_from
            if hops:
                return _cannot_tell(result, f"a redirect to {current}, {problem}")
            meant = "if it is meant, give the number in place of the name"
            return _cannot_tell(result, f"{current}, {problem}; {meant}")
        public_only = public_only or answer.public
        result["status"] = answer.status
        if answer.status not in REDIRECTS:
            break
        location = _location(answer.headers)
        if not location:
            return _cannot_tell(result, f"a {answer.status} redirect with no address to go to")
        if hops == MAX_REDIRECTS:
            return _cannot_tell(
                result, f"more than {MAX_REDIRECTS} redirects; the next was to {location}"
            )
        try:
            following = urljoin(current, location)
        except ValueError:
            return _cannot_tell(
                result, f"a redirect to {location}, which cannot be read as an address"
            )
        if not _is_web(following):
            return _cannot_tell(result, f"a redirect to {following}, which is not http or https")
        problem = _malformed(following)
        if problem:
            return _cannot_tell(result, f"a redirect to {following}, which {problem}")
        if _is_secure(current) and not _is_secure(following):
            unprotected = following
        current = following
        hops += 1
    conditional = any(name in (extra or {}) for name in CONDITIONS)
    _judge(result, answer, conditional, unprotected)
    return result, answer.body


def _judge(result, answer, conditional, unprotected):
    """Put into result the facts about the last answer, and the verdict on it."""
    headers, body = answer.headers, answer.body
    content_type = headers.get("content-type", "")
    kind = kind_of(content_type, body[:SNIFF])
    title = (read_page(body, content_type).title or None) if kind == "html" else None
    cut_short = answer.truncated or bool(answer.broken_off)
    verdict, refused_by = classify(
        answer.status, headers, result["final_url"], kind, body, title, conditional, cut_short
    )
    detail = None
    wait = headers.get("retry-after", "").strip()
    if verdict == "later" and wait:
        unit = f"{wait} seconds" if wait.isdigit() else f"until {wait}"
        detail = f"the site asks to wait {unit}"
    if verdict == "ok":
        detail = why_not_the_page(answer, kind)
        if detail:
            verdict = "could not tell"
        else:
            detail = "; ".join(_doubts(answer, unprotected)) or None
    result.update(
        verdict=verdict,
        refused_by=refused_by,
        content_type=content_type or None,
        kind=kind,
        title=title,
        size=len(body),
        truncated=answer.truncated,
        last_modified=last_modified_of(headers),
        etag=headers.get("etag", "").strip() or None,
        detail=detail,
    )


def _doubts(answer, unprotected):
    """What whoever keeps an ok page should know of how it came."""
    if unprotected:
        yield (
            f"a redirect led from https to http ({unprotected}), "
            "where anybody on the way can change the page"
        )
    if answer.open_ended and not answer.truncated:
        yield "the site did not say how long the page is, so whether all of it came is not known"


def _cannot_tell(result, detail):
    result.update(verdict="could not tell", detail=detail)
    return result, b""


def _warning(result):
    """The plain message on stderr for anything but ok, or None."""
    verdict, status = result["verdict"], result["status"]
    detail = showable(result["detail"] or "")
    if verdict == "refused":
        why = f"HTTP {status}" if result["refused_by"] == "status" else result["refused_by"]
        return (
            f"the site refused ({why}): it gave a bot check or sign-in page, not the page. "
            "Open it in a browser if you need it."
        )
    if verdict == "not changed":
        return f"the site says the page has not changed (HTTP {status})."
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
    """Write body to path, whole or not at all, and never over a file."""
    try:
        write_new(path, body)
    except FileExistsError:
        raise SaveFailed(
            f"could not save to {path}: it already exists now (made while fetching), "
            "and fetch-page never writes over a file"
        ) from None
    except OSError as problem:
        raise SaveFailed(f"could not save to {path}: {problem.strerror}") from None


def _shown(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _report(result, as_json):
    if as_json:
        print_json(result)
    else:
        for field in FIELDS:
            print(f"{field}: {showable(_shown(result[field]))}")
