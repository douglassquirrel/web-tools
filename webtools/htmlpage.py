"""Reading an HTML page: its kind, its character set, its title and its blocks of text.

Shared by fetch-page (the kind and the title) and page-text (everything).
"""

import codecs
import re
from html import unescape
from html.parser import HTMLParser

from webtools.inline import RAISED, set_out, tidy

META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9_.:-]+)", re.IGNORECASE)
TYPE_CHARSET = re.compile(r"charset\s*=\s*[\"']?\s*([A-Za-z0-9_.:-]+)", re.IGNORECASE)
HTML_START = (b"<!doctype html", b"<html", b"<head", b"<body")
SIGNATURES = (
    (b"%PDF", "a PDF"),
    (b"\x89PNG", "an image"),
    (b"\xff\xd8\xff", "an image"),
    (b"GIF8", "an image"),
    (b"PK\x03\x04", "a zip file (an epub, or a Word file, perhaps)"),
    (b"\x1f\x8b", "packed (gzip)"),
)
A_TAG = re.compile(r"<[a-zA-Z!/]")
# In the first 1024 characters: a page may have a few, and UTF-16 taken for UTF-8 has many.
STRAY_NULLS = 3
# As browsers do: a page labelled Latin-1 or ASCII is read as Windows-1252.
BROWSER_NAMES = {"latin_1": "cp1252", "iso8859-1": "cp1252", "ascii": "cp1252"}

# Never reading matter, wherever they are.
SKIPPED = {
    "head",
    "script",
    "style",
    "noscript",
    "template",
    "svg",
    "math",
    "nav",
    "aside",
    "button",
    "iframe",
    "select",
    "datalist",
    "textarea",
    "object",
    "canvas",
    "dialog",
}
# The site's own header and footer: left out, except inside the article (a headline, a byline).
SITE_PARTS = {"header", "footer"}
# Where words were that are left out. What no one reads as words (a script, a drawing) is not counted.
PLACES = ("menus", "asides", "header_and_footer", "controls", "hidden")
PLACE_OF = {
    "nav": "menus",
    "aside": "asides",
    "header": "header_and_footer",
    "footer": "header_and_footer",
    "button": "controls",
    "select": "controls",
    "datalist": "controls",
    "textarea": "controls",
}
NO_WORDS = {"head", "script", "style", "template", "svg", "math", "iframe", "object", "canvas"}
# What may stand in a head, and which of these have insides that do not end it.
HEAD_CONTENT = frozenset({"title", "script", "style", "noscript", "template", "noframes"})
HEAD_TAGS = HEAD_CONTENT | {"html", "head", "base", "basefont", "bgsound", "link", "meta"}
# Blanks, a byte-order mark and what a stray control character became: no reader sees them.
NOT_READING = " \t\r\n\f\ufeff\ufffd"
# As browsers do: a drawing or a formula never closed ends where one of these begins, unless it holds
# an element that may have them.
END_A_DRAWING = {
    "blockquote",
    "body",
    "center",
    "dd",
    "div",
    "dl",
    "dt",
    "hr",
    "li",
    "ol",
    "p",
    "pre",
}
END_A_DRAWING |= {"table", "ul"}
MAY_HOLD_BLOCKS = {"foreignobject", "desc", "title", "annotation-xml"}
MAY_HOLD_BLOCKS |= {"mi", "mo", "mn", "ms", "mtext"}
FOREIGN = {"svg", "math"}
FORMULA = "[formula]"
# Keep a formula distinct from literal text through inline layout, without shifting bold runs.
FORMULA_TOKEN = "[formul\ud806]"
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
BOLD = {"strong", "b"}
HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
# Where one block of text ends and the next begins.
BOUNDARIES = {
    "address",
    "article",
    "aside",
    "blockquote",
    "body",
    "caption",
    "center",
    "dd",
    "details",
    "dialog",
    "div",
    "dl",
    "dt",
    "fieldset",
    "figcaption",
    "figure",
    "footer",
    "form",
    "header",
    "hr",
    "html",
    "li",
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "summary",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "ul",
} | set(HEADINGS)
# The tags that style letters within a word. Any other one may set two things side by side.
INSIDE_A_WORD = {"b", "big", "em", "font", "i", "mark", "s", "small", "strong", "sub", "sup", "u"}
CONTAINERS = ("article", "main", "role-main")
# Python knows these, but no page is written in them: browsers do not know them.
NOT_FOR_PAGES = {"idna", "punycode", "undefined", "raw-unicode-escape", "unicode-escape"}
FEW = 100  # pieces of markup never closed, at the end of a page
HALF_A_PAIR = re.compile("[\ud800-\udfff]")
# Control characters that are not white space, and the two marks that turn letters round whatever they
# are. The other marks of direction are ordinary in Hebrew and Arabic.
CONTROLS = re.compile("[\0-\x08\x0e-\x1b\x7f-\x84\x86-\x9f\u202d\u202e]")
# Later Pythons refuse to read a number this long; none stands for a character.
HUGE_CHARACTER_NUMBER = re.compile(r"&#[0-9]{500,};?")


def kind_of(content_type, first_bytes):
    """'pdf', 'html' or 'other', told by the content type or by the first bytes."""
    content_type = (content_type or "").lower()
    start = first_bytes.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    a_page = start.startswith(b"<") and b"%pdf" not in start  # an error page called a PDF, perhaps
    if start.startswith(b"%pdf") or ("pdf" in content_type and not a_page):
        return "pdf"
    if "html" in content_type or "pdf" in content_type or start.startswith(HTML_START):
        return "html"
    return "other"


def what_it_seems(body, content_type="", *, charset=None):
    """None for HTML; otherwise what the body seems to be, in words."""
    for signature, words in SIGNATURES:
        if body.startswith(signature):
            return words
    text = decode(body, content_type, charset=charset).lstrip()
    if not text:
        return "empty"
    nulls = text[:1024].count("\0")
    if nulls > STRAY_NULLS or (nulls and not text.startswith("<")):
        return "binary data"
    if not A_TAG.search(text[:4096]):
        return "plain text"
    return None


def page_codec(label):
    """The codec for an HTML character set, or None for an unknown or unsuitable name."""
    # Python's lookup ignores stray punctuation, even at the end of a name.
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", label):
        return None
    try:
        name = codecs.lookup(label).name
        b" ".decode(name, errors="replace")  # refuses a codec that is not one for text
    except (LookupError, UnicodeError):
        return None
    return None if name in NOT_FOR_PAGES else BROWSER_NAMES.get(name, name)


def decode(body, content_type="", *, charset=None):
    """Decode with a codec from page_codec if given, else use the byte-order mark,
    content type, meta tag or UTF-8, in that order.

    What cannot be read becomes U+FFFD, so text always comes out, and it can be written again.
    """
    if charset is None:
        text = _decoded(body, content_type)
    else:
        text = body.decode(charset, errors="replace").removeprefix("\ufeff")
    return HALF_A_PAIR.sub("\ufffd", text)


def _decoded(body, content_type):
    if body.startswith(codecs.BOM_UTF8):
        return body[len(codecs.BOM_UTF8) :].decode("utf-8", errors="replace")
    if body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return body.decode("utf-16", errors="replace")
    label = None
    found = TYPE_CHARSET.search(content_type or "")
    if found:
        label = page_codec(found.group(1))
    if label is None:
        found = META_CHARSET.search(body[:4096])
        if found:
            label = page_codec(found.group(1).decode("ascii"))
            if label and label.startswith(("utf-16", "utf-32")):
                label = "utf-8"  # as browsers do: in those the tag could not have been found
    return body.decode(label or "utf-8", errors="replace")


def is_text(argument):
    """Whether an argument was whole UTF-8: Python makes half a pair of a byte that was not."""
    return not HALF_A_PAIR.search(argument)


def _without_controls(text):
    return CONTROLS.sub("\ufffd", text)


def _tidy_with_bold(parts):
    """The tidied text of [(text, is_bold)] pieces, as tidy() gives it, and its bold runs.

    The runs are [(text, start)], each a stretch of bold characters trimmed of space at its
    ends, start being where it begins in the tidied text. A run of space takes the boldness of
    its first character.
    """
    chars, flags = [], []
    space, space_bold = False, False
    for piece, is_bold in parts:
        for ch in piece:
            if ch.isspace():
                space_bold = space_bold if space else is_bold  # the first space's boldness
                space = True
                continue
            if space and chars:
                chars.append(" ")
                flags.append(space_bold)
            space = False
            chars.append(ch)
            flags.append(is_bold)
    text = "".join(chars)
    runs = []
    start = None
    for i, flag in enumerate(flags + [False]):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            run = text[start:i]
            lead = len(run) - len(run.lstrip(" "))
            runs.append((run.strip(" "), start + lead))
            start = None
    return text, runs


class Block:
    def __init__(self, kind, level, text, links, inside):
        self.kind = kind  # "heading", "paragraph", "list item" or "quote"
        self.level = level  # 1 to 6 for a heading, else None
        self.text = text.replace(FORMULA_TOKEN, FORMULA)
        self.links = links  # [{"text": ..., "href": ...}]
        self.inside = inside  # the open containers, outermost first: (("main", 0), ("article", 2))
        self.in_article = False
        self.in_form = False
        self.form = None
        self.words_without_formulas = len(text.replace(FORMULA_TOKEN, "").split())
        self.h1 = None  # for the text of an <h1>, which one it is, counted from 1
        self.styles = []


class Page:
    def __init__(self):
        self.title = ""
        self.og_title = ""
        self.author = ""
        self.canonical = ""
        self.og_url = ""
        self.base_href = None  # An empty href still counts as the first one.
        self.blocks = []
        self.has_article = False
        self.left_out = dict.fromkeys(PLACES, 0)  # words not given, by where they stood


def _is_hidden(attrs):
    return "hidden" in attrs or attrs.get("aria-hidden", "").lower() == "true"


class _Open:
    """An element still open: its tag, whether it starts a skipped stretch, what it contains."""

    def __init__(self, tag, skips, container):
        self.tag = tag
        self.skips = skips
        self.container = container  # "article", "main", "role-main" or None
        self.number = None
        self.form = None


class _Reader(HTMLParser):
    # In a text box only its closing tag is markup. Older HTMLParser needs to be told this.
    textarea_as_cdata = "textarea" not in getattr(HTMLParser, "RCDATA_CONTENT_ELEMENTS", ())
    if textarea_as_cdata:  # pragma: no branch (which way it goes depends on the Python)
        CDATA_CONTENT_ELEMENTS = (*HTMLParser.CDATA_CONTENT_ELEMENTS, "textarea")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self.open = []
        self.skipping = 0
        self.place = None  # where the words now skipped stand
        self.wordless = 0
        self.left_out_in_word = False
        self.counts = dict.fromkeys((*CONTAINERS, "form"), 0)
        self.parts = []  # the tokens of the block being read, for set_out
        self.begun = False  # whether any text of it has come
        self.link = None  # the address of the open link
        self.title_parts = None
        self.title_done = False
        self.title_alone = False  # whether only the words of an open title came since its tag
        self.title_from = None  # where those words start in parts, while nothing else has come
        self.head_cut = False  # whether words or an element ended the head, not a <body>
        self.h1s = 0  # how many <h1> have begun
        self.h1 = None  # the number of the last one, until the end tag of any
        self.whole_h1s = set()  # the numbers of those whose end tag has come

    # -- what is open ---------------------------------------------------------------------------

    def _is_open(self, tag):
        return any(element.tag == tag for element in self.open)

    def _in_svg(self):
        return self._is_open("svg")

    def _in_container(self):
        return any(element.container for element in self.open)

    def _push(self, tag, attrs):
        hidden = _is_hidden(attrs)
        site_part = tag in SITE_PARTS and not self._in_container()
        skips = tag in SKIPPED or hidden or site_part
        container = None
        if tag in ("article", "main"):
            container = tag
        elif attrs.get("role", "").lower() == "main":
            container = "role-main"
        element = _Open(tag, skips, container)
        if container:
            element.number = self.counts[container]
            self.counts[container] += 1
        if tag == "form":
            element.form = self.counts[tag]
            self.counts[tag] += 1
        self.open.append(element)
        if skips:
            if not self.skipping:
                self.place = "hidden" if hidden else PLACE_OF.get(tag, "hidden")
                self.left_out_in_word = False
            self.skipping += 1
            self.wordless += tag in NO_WORDS

    def _pop_to(self, tag):
        """Close everything up to and including the last open `tag` (which must be open)."""
        while True:
            element = self.open.pop()
            if element.skips:
                self.skipping -= 1
                self.wordless -= element.tag in NO_WORDS
            elif element.tag in RAISED and not self.skipping:
                self.parts.append(("close", element.tag, None))
            if element.tag == tag:
                return

    def _close_head(self, tag=None):
        """End the head when reading matter begins or a body tag arrives."""
        if not self.wordless or tag in HEAD_TAGS:
            return
        for element in reversed(self.open):
            if element.tag == "head":
                self._pop_to("head")
                self.head_cut = tag != "body"
                return
            if tag != "body" and element.tag in HEAD_CONTENT:
                return

    def _close_forgotten(self, tag):
        """A new element (tag) ends a drawing or a formula that was never closed."""
        while tag in END_A_DRAWING or tag in HEADINGS:
            tags = [element.tag for element in self.open]
            at = next((n for n in range(len(tags) - 1, -1, -1) if tags[n] in FOREIGN), None)
            if at is None or MAY_HOLD_BLOCKS.intersection(tags[at:]):
                return
            self._pop_to(tags[at])

    def _close_implied(self, tag):
        """A new block (tag) closes an open <p>; a new <li> closes the open <li> of its list."""
        for element in reversed(self.open):
            if element.tag == "p":
                self._flush()
                self._pop_to("p")
                break
            if element.tag in BOUNDARIES:
                break
        if tag == "li":
            for element in reversed(self.open):
                if element.tag == "li":
                    self._flush()
                    self._pop_to("li")
                    break
                if element.tag in ("ul", "ol"):
                    break

    # -- blocks -----------------------------------------------------------------------------------

    def _kind(self):
        level = None
        for element in self.open:
            if element.tag in HEADINGS:
                level = HEADINGS[element.tag]
        if level:
            return "heading", level
        if self._is_open("blockquote"):
            return "quote", None
        if self._is_open("li"):
            return "list item", None
        return "paragraph", None

    def _inside(self):
        return tuple((e.container, e.number) for e in self.open if e.container)

    def _flush(self):
        pieces, links = set_out(self.parts)
        text, bold_runs = _tidy_with_bold(pieces)
        if text:
            kind, level = self.kind_at_start
            if FORMULA_TOKEN in text:
                for link in links:
                    link["text"] = link["text"].replace(FORMULA_TOKEN, FORMULA)
            block = Block(kind, level, text, links, self.inside_at_start)
            block.styles = [
                {"style": "bold", "text": t.replace(FORMULA_TOKEN, FORMULA), "start": s}
                for t, s in bold_runs
            ]
            block.form, block.h1 = self.form_at_start, self.h1_at_start
            block.in_form = block.form is not None
            self.page.blocks.append(block)
        self._begin_block()

    def _begin_block(self):
        # A link still open goes on in the next block; a raised figure does not.
        self.parts = [] if self.link is None else [("open", "a", self.link)]
        self.begun = False

    # -- the parser's calls -------------------------------------------------------------------

    def handle_starttag(self, tag, attrs):
        attrs = {k.lower(): _without_controls(v or "") for k, v in attrs}
        self.title_alone, self.title_from = False, None
        self._read_head(tag, attrs)
        if tag == "title" and self.title_parts == []:
            text_before = "".join(value for what, value, _ in self.parts if what == "text").strip()
            inside = {element.tag for element in self.open} - {"html", "body"}
            self.title_alone = not text_before and not inside
        self._close_head(tag)
        self._close_forgotten(tag)
        if self.skipping and not self.wordless and tag not in INSIDE_A_WORD:
            self.left_out_in_word = False
        if tag in BOUNDARIES:
            self._close_implied(tag)
            self._flush()
        if tag == "br" and not self.skipping:
            self._text(" ")
        if tag == "a" and not self.skipping:
            self.link = attrs.get("href", "")
            self.parts.append(("open", "a", self.link))
        if tag == "math" and not self.skipping and not _is_hidden(attrs):
            self._text(FORMULA_TOKEN)
        if tag in VOID:
            return
        self._push(tag, attrs)
        if tag in RAISED and not self.skipping:
            self.parts.append(("open", tag, None))
        if tag == "h1" and not self.skipping:
            self.h1s += 1
            self.h1 = self.h1s

    def handle_endtag(self, tag):
        if tag == "title" and self.title_parts is not None:
            if self.title_alone:
                self._begin_block()  # nothing but the title came since: it is not text as well
            elif self.head_cut and self.title_from is not None:
                del self.parts[self.title_from :]  # the head it stood in was cut short
            self.page.title = tidy("".join(self.title_parts))
            self.title_parts = None
            self.title_done = True
        if tag == "h1" and self.h1:
            self._flush()  # its text ends here, also where its element is no longer open
            self.whole_h1s.add(self.h1)
            self.h1 = None
        if tag == "a" and self.link is not None:
            self.parts.append(("close", "a", None))
            self.link = None
        if not self._is_open(tag):
            return
        if self.skipping and not self.wordless and tag not in INSIDE_A_WORD:
            self.left_out_in_word = False
        if tag in BOUNDARIES:
            self._flush()
        self._pop_to(tag)

    def _other_markup(self, _):
        """A title with any in it may be one whose end tag was taken for part of the markup."""
        self.title_alone, self.title_from = False, None

    handle_comment = handle_decl = handle_pi = unknown_decl = _other_markup

    def handle_data(self, data):
        if self.textarea_as_cdata and self.cdata_elem == "textarea":
            data = unescape(data)
        data = _without_controls(data)
        if self.title_parts is not None:
            self.title_parts.append(data)
        if self.wordless and data.strip(NOT_READING):
            self._close_head()
        if self.skipping:
            if data and not self.wordless:
                joined = self.left_out_in_word and not data[0].isspace()
                self.page.left_out[self.place] += len(data.split()) - joined
                self.left_out_in_word = not data[-1].isspace()
            return
        self._text(data)

    def _text(self, data):
        if not self.begun:
            self.begun = True
            self.kind_at_start = self._kind()
            self.inside_at_start = self._inside()
            self.form_at_start = next(
                (e.form for e in reversed(self.open) if e.tag == "form"), None
            )
            self.h1_at_start = self.h1
        self.parts.append(("text", data, any(e.tag in BOLD for e in self.open)))

    def _read_head(self, tag, attrs):
        """The title, the author and the address, wherever their tags are."""
        if tag == "title" and not self.title_done and not self._in_svg():
            self.title_parts, self.title_from = [], len(self.parts)
        elif tag == "meta":
            name = attrs.get("name", "").lower()
            prop = attrs.get("property", "").lower()
            content = tidy(attrs.get("content", ""))
            if prop == "og:title" and not self.page.og_title:
                self.page.og_title = content
            elif prop == "og:url" and not self.page.og_url:
                self.page.og_url = content
            elif name == "author" and not self.page.author:
                self.page.author = content
        elif tag == "link" and "canonical" in attrs.get("rel", "").lower().split():
            self.page.canonical = self.page.canonical or attrs.get("href", "").strip()
        elif (
            tag == "base"
            and "href" in attrs
            and self.page.base_href is None
            # A browser passes over one inside these.
            and not any(self._is_open(outer) for outer in ("svg", "math", "template"))
        ):
            self.page.base_href = attrs["href"].strip()

    def parse_marked_section(self, i, report=1):
        """<![CDATA[ as Python reads it; any other <![ is passed over to its '>', as browsers do.

        Older Pythons look for the end of <![endif]--> far past it, losing the text between, and
        give up on a section they do not know.
        """
        if self.rawdata[i : i + 9].upper() == "<![CDATA[":
            return super().parse_marked_section(i, report)
        return self.parse_bogus_comment(i, report)

    def close(self):
        if self.cdata_elem == "textarea":
            # A text box never closed would take the page with it: read what follows as markup.
            # This has to be said before close(), where a newer Python hands it all over as text.
            self.CDATA_CONTENT_ELEMENTS = HTMLParser.CDATA_CONTENT_ELEMENTS
            self.RCDATA_CONTENT_ELEMENTS = ("title",)
            self.clear_cdata_mode()
        super().close()
        self._flush()


def _never_closed_as_text(text, opening, closing):
    """The text, with each `opening` after the last `closing` made plain text, where there are many.

    Python's reader looks through the rest of the page for the end of each, which for a large page
    of them takes minutes. A few are left to it.
    """
    end = text.rfind(closing) + 1
    if text.count(opening, end) <= FEW:
        return text
    return text[:end] + text[end:].replace(opening, opening.replace("<", "&lt;"))


def read_page(body, content_type="", *, charset=None):
    """Read an HTML body (bytes) into a Page."""
    text = HUGE_CHARACTER_NUMBER.sub("&#xFFFD;", decode(body, content_type, charset=charset))
    text = _never_closed_as_text(text, "<![CDATA[", "]]>")
    text = _never_closed_as_text(text, "<!--", "-->")
    text = _never_closed_as_text(text, "<", ">")
    reader = _Reader()
    reader.feed(text)
    reader.close()
    page = reader.page
    page.title = page.title or page.og_title or _first_h1(page.blocks, reader.whole_h1s)
    return page


def _that_decide(blocks):
    """The blocks that show what the page is about: not a form's, unless most of its words are in one.

    Where nothing stands outside the forms, all the blocks decide: leaving some out would take
    the headline from a page whose every word is in a form.
    """
    words = {}
    for block in blocks:
        words[block.form] = words.get(block.form, 0) + len(block.text.split())
    if not words.get(None):
        return list(blocks)
    total = sum(words.values())
    majority = next((form for form, count in words.items() if 2 * count > total), None)
    return [block for block in blocks if block.form is None or block.form == majority]


def _first_h1(blocks, whole):
    """The text of the first <h1> that has any and is whole (its number is in whole), or ""."""
    blocks = _that_decide(blocks)
    first = next((block.h1 for block in blocks if block.h1 in whole), None)
    return " ".join(block.text for block in blocks if first and block.h1 == first)


def _own_article(blocks):
    """The container that is the page's own article, as (kind, number), or None.

    The headline (the first h1 that is reading matter) decides: the innermost container holding
    it. Without one: the first <main> with text, else the first role="main", else the
    <article> with the most words (the first, on a tie).
    """
    for block in blocks:
        if block.kind == "heading" and block.level == 1:
            if block.inside:
                return block.inside[-1]
            break
    for kind in ("main", "role-main"):
        numbers = [n for b in blocks for k, n in b.inside if k == kind]
        if numbers:
            return (kind, min(numbers))
    words = {}  # by now no block is inside a main, so every container left is an <article>
    for block in blocks:
        for _, n in block.inside:
            words[n] = words.get(n, 0) + len(block.text.split())
    if words:
        most = max(words.values())
        return ("article", min(n for n, count in words.items() if count == most))
    return None


def choose(page, whole=False):
    """('article', 'main' or 'whole page', the blocks), marking each block's in_article.

    The part taken is the page's own article (see _own_article); with none, or with whole=True,
    the whole page.
    """
    own = _own_article(_that_decide(page.blocks))
    for block in page.blocks:
        block.in_article = own is not None and own in block.inside
    if own is None or whole:
        return "whole page", list(page.blocks)
    scope = "article" if own[0] == "article" else "main"
    return scope, [b for b in page.blocks if b.in_article]


def _count(blocks):
    return sum(block.words_without_formulas for block in blocks)


def words_left_out(page, taken):
    """How many words of the page are not in the blocks taken, by where they stood."""
    return {"outside": _count(page.blocks) - _count(taken), **page.left_out}


SAID_OF_PLACES = (
    ("menus", "in menus"),
    ("asides", "in asides"),
    ("header_and_footer", "in the site's header and footer"),
    ("controls", "in buttons and boxes"),
    ("hidden", "hidden"),
)


def said_of(left_out, scope):
    """The same in words, or "" where nothing was left out."""
    outside = "outside the article" if scope == "article" else "outside the main part"
    said = [
        f"{left_out[place]} {words}"
        for place, words in (("outside", outside), *SAID_OF_PLACES)
        if left_out[place]
    ]
    if not said:
        return ""
    number, _, rest = said[0].partition(" ")
    said[0] = f"{number} {'word' if number == '1' else 'words'} {rest}"
    return ", ".join(said)
