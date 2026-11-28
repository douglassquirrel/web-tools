"""Reading an HTML page: its kind, its character set, its title (shared by the commands)."""

import codecs
import re
from html.parser import HTMLParser

META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9_.:-]+)", re.IGNORECASE)
TYPE_CHARSET = re.compile(r"charset\s*=\s*[\"']?\s*([A-Za-z0-9_.:-]+)", re.IGNORECASE)
HTML_START = (b"<!doctype html", b"<html", b"<head", b"<body")
# As browsers do: a page labelled Latin-1 or ASCII is read as Windows-1252.
BROWSER_NAMES = {"latin_1": "cp1252", "iso8859-1": "cp1252", "ascii": "cp1252"}


def kind_of(content_type, first_bytes):
    """'pdf', 'html' or 'other', told by the content type or by the first bytes."""
    content_type = (content_type or "").lower()
    start = first_bytes.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if "pdf" in content_type or start.startswith(b"%pdf"):
        return "pdf"
    if "html" in content_type or start.startswith(HTML_START):
        return "html"
    return "other"


def _codec(label):
    try:
        name = codecs.lookup(label).name
    except LookupError:
        return None
    return BROWSER_NAMES.get(name, name)


def decode(body, content_type=""):
    """The page's text: by its byte-order mark, its content type, its meta tag, or UTF-8.

    Bytes that cannot be read become U+FFFD, so text always comes out.
    """
    if body.startswith(codecs.BOM_UTF8):
        return body[len(codecs.BOM_UTF8):].decode("utf-8", errors="replace")
    if body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return body.decode("utf-16", errors="replace")
    label = None
    found = TYPE_CHARSET.search(content_type or "")
    if found:
        label = _codec(found.group(1))
    if label is None:
        found = META_CHARSET.search(body[:4096])
        if found:
            label = _codec(found.group(1).decode("ascii"))
    return body.decode(label or "utf-8", errors="replace")


def tidy(text):
    return " ".join(text.split())


class Page:
    def __init__(self):
        self.title = ""
        self.og_title = ""
        self.first_h1 = ""


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self.svg_depth = 0
        self.title_parts = None
        self.title_done = False
        self.h1_parts = None
        self.h1_done = False

    def handle_starttag(self, tag, attrs):
        attrs = {k: (v or "") for k, v in attrs}
        if tag == "svg":
            self.svg_depth += 1
        elif self.svg_depth:
            return
        elif tag == "title" and not self.title_done:
            self.title_parts = []
        elif tag == "h1" and not self.h1_done:
            self.h1_parts = []
        elif tag == "meta" and attrs.get("property", "").lower() == "og:title":
            self.page.og_title = self.page.og_title or tidy(attrs.get("content", ""))

    def handle_endtag(self, tag):
        if tag == "svg" and self.svg_depth:
            self.svg_depth -= 1
        elif tag == "title" and self.title_parts is not None:
            self.page.title = tidy("".join(self.title_parts))
            self.title_parts = None
            self.title_done = True
        elif tag == "h1" and self.h1_parts is not None:
            self.page.first_h1 = tidy("".join(self.h1_parts))
            self.h1_parts = None
            self.h1_done = True

    def handle_data(self, data):
        if self.title_parts is not None:
            self.title_parts.append(data)
        if self.h1_parts is not None:
            self.h1_parts.append(data)


def read_page(body, content_type=""):
    """Read an HTML body (bytes) into a Page."""
    reader = _Reader()
    reader.feed(decode(body, content_type))
    reader.close()
    page = reader.page
    page.title = page.title or page.og_title or page.first_h1
    return page
