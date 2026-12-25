"""The text of one block, its links, and its raised and lowered figures.

What stands raised must not run into what stands before it: 10<sup>6</sup> is 10^6 and never 106,
and a footnote's mark after a year is [4]. The reader hands over a block as tokens:
("text", words, bold), ("open", tag, href) and ("close", tag, None), for the tags a, sup and sub.
"""

RAISED = {"sup": "^", "sub": "_"}
DEEPEST = 4  # figures raised within raised ones; what lies deeper is taken as plain text
ORDINALS = set("aeoªº")  # after a figure, the ending of a number in words: la 2e fois


def tidy(text):
    return " ".join(text.split())


class _Frame:
    """An open element, or the block itself, and what it has gathered so far."""

    def __init__(self, tag=None, href=None):
        self.tag = tag
        self.href = href
        self.pieces = []  # [(words, bold)], marks and brackets among them
        self.own = ""  # of a raised one: its words that are in no link
        self.holds_note = False  # of a raised one: whether it holds a link
        self.first = (
            None  # of a link: a raised figure it begins with, (its place, the pieces marked)
        )


def _last_character(pieces):
    """The last character that is not white space, or ""."""
    return next((words.rstrip()[-1] for words, _ in reversed(pieces) if words.strip()), "")


def _words(pieces):
    return "".join(words for words, _ in pieces)


def _wrapped(pieces, opening, closing=""):
    """The pieces, which hold some words, with a mark before the first and one after the last."""
    pieces = list(pieces)
    with_words = [at for at, (words, _) in enumerate(pieces) if words.strip()]
    words, bold = pieces[with_words[-1]]
    end = len(words.rstrip())
    pieces[with_words[-1]] = (words[:end] + closing + words[end:], bold)
    words, bold = pieces[with_words[0]]
    space = len(words) - len(words.lstrip())
    pieces[with_words[0]] = (words[:space] + opening + words[space:], bold)
    return pieces


def _before(frames):
    """The last character before this place that is not white space ("" if none), and whether
    white space follows it."""
    spaced = False
    for frame in reversed(frames):
        for words, _ in reversed(frame.pieces):
            if words.strip():
                return words.rstrip()[-1], spaced or words[-1].isspace()
            spaced = spaced or bool(words)
    return "", spaced


def _needs_no_mark(mark, text, last, spaced):
    """Whether raised or lowered words cannot be misread as they are."""
    if not last or not any(ch.isalnum() for ch in text):  # nothing before them; a *, a +, an (R)
        return True
    if text[0] == "[" and text[-1] == "]":
        return True
    if spaced and " " in text:  # small print, not a figure
        return True
    letters = text.rstrip(".")
    if mark == "^" and letters.isalpha():  # 19th, 1er, TM; but x^n and 10^n
        return len(letters) > 1 or (last.isdigit() and letters in ORDINALS)
    return False


class _Block:
    def __init__(self):
        self.frames = [_Frame()]
        self.links = []

    def is_open(self, tag):
        return any(frame.tag == tag for frame in self.frames)

    def add(self, words, bold):
        self.frames[-1].pieces.append((words, bold))
        if self.frames[-1].tag in RAISED:
            self.frames[-1].own += words

    def open(self, tag, href):
        if tag == "a":
            self.close("a")
        elif sum(frame.tag in RAISED for frame in self.frames) >= DEEPEST:
            return
        self.frames.append(_Frame(tag, href))

    def close(self, tag):
        """Close the last open `tag` and what is open in it; nothing, if none is open."""
        if not self.is_open(tag):
            return
        while True:
            closed = self.frames[-1].tag
            self.close_last()
            if closed == tag:
                return

    def close_last(self, ended=True):
        """Close the innermost element. ended: whether the page itself ended it, in this block."""
        frame = self.frames.pop()
        if frame.tag == "a":
            self._close_link(frame)
        else:
            self._close_raised(frame, ended)

    def _close_raised(self, frame, ended):
        parent = self.frames[-1]
        plain, text = frame.pieces, tidy(_words(frame.pieces))
        if not text:
            parent.pieces += plain
            return
        last, spaced = _before(self.frames)
        spaced = spaced or _words(plain)[:1].isspace()
        only_notes = frame.holds_note and not any(ch.isalnum() for ch in frame.own)
        mark = RAISED[frame.tag]
        if only_notes or _needs_no_mark(mark, text, last, spaced):
            marked = plain
        elif " " in text and ended:
            marked = _wrapped(plain, mark + "(", ")")
        else:
            marked = _wrapped(plain, mark)
        if parent.tag == "a" and parent.href and not _last_character(parent.pieces):
            parent.first = (len(parent.pieces), len(parent.pieces) + len(plain), marked)
            marked = plain  # until it is known whether the link holds anything else
        parent.pieces += marked

    def _close_link(self, frame):
        note = False
        if frame.first:
            start, end, marked = frame.first
            note = tidy(_words(frame.pieces)) == tidy(_words(frame.pieces[start:end]))
            note = note and marked != frame.pieces[start:end]
            if not note:
                frame.pieces[start:end] = marked
        text = tidy(_words(frame.pieces))
        if text:
            self.links.append({"text": text, "href": frame.href})
        raised = next((f for f in reversed(self.frames) if f.tag in RAISED), None)
        pieces = frame.pieces
        if raised and frame.href and text:
            raised.holds_note = True
            in_brackets = text[0] == "[" or _last_character(raised.pieces) == "["
            note = not in_brackets
        elif raised:
            raised.own += text
        self.frames[-1].pieces += _wrapped(pieces, "[", "]") if note else pieces


def set_out(tokens):
    """One block's tokens as pieces of text, [(words, bold)], and its links."""
    block = _Block()
    for what, value, more in tokens:
        if what == "text":
            block.add(value, more)
        elif what == "open":
            block.open(value, more)
        else:
            block.close(value)
    while len(block.frames) > 1:
        block.close_last(ended=False)
    return block.frames[0].pieces, block.links
