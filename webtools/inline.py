"""The text of one block, its links, and its raised and lowered figures.

What stands raised must not run into what stands before it: 10<sup>6</sup> is 10^6 and never 106,
and a footnote's mark after a year is [4]. The reader hands over a block as tokens:
("text", words, bold), ("open", tag, href) and ("close", tag, None), for the tags a, sup and sub.
"""

import re

RAISED = {"sup": "^", "sub": "_"}
DEEPEST = 4  # figures raised within raised ones; what lies deeper is taken as plain text
# Raised letters that end a word: a link of only these is no footnote's mark.
ENDINGS = {"st", "nd", "rd", "th", "er", "re", "me", "eme", "ème", "lle", "tm", "sm"}
ROMAN = re.compile(r"(?:^|\W)[IVXLCDM]+$")
FRACTION_SLASH = "\u2044"
FRACTION_LINES = ("/", FRACTION_SLASH)
HALF = re.compile(r"[0-9]{1,4}")  # of a fraction
# What may stand between a page's own bracket and a note's mark in it: [1, 2–5 and note
NOTES_IN_BRACKETS = re.compile(
    r"\s*(?:(?:notes?\s+)?(?:[0-9]{1,4}|[a-z])\s*(?:[,;–-]|and\b|&)\s*)*(?:notes?\s+)?"
)
LONGEST_NOTES = 60  # characters of them
SIGNS = "+-−–"
SIGN_INSIDE = re.compile(r"[^\s(\[][-+−–/*×·=<>±][^\s)\]]")  # n+1 and 1/2, not -9 or 2+
WHOLE_NUMBER = re.compile(r"(?<![0-9.,])(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.?$")
# Brackets that are there only where a figure follows directly: log_(2)8. A page's text holds none of
# these characters, since half a character pair is never read from one.
OPENS, OPENS_RAISED, OPENS_LOWERED, OPENS_NOTE, CLOSES, CLOSES_NOTE = (
    "\ud800\ud801\ud802\ud803\ud804\ud805"
)
IF_FIGURE_FOLLOWS = {OPENS: "(", OPENS_RAISED: "^(", OPENS_LOWERED: "_(", OPENS_NOTE: "["}
CLOSING = {CLOSES: ")", CLOSES_NOTE: "]"}
ANY_OF_THEM = re.compile("([\ud800-\ud805])")


def tidy(text):
    return " ".join(text.split())


class _Frame:
    """An open element, or the block itself, and what it has gathered so far."""

    def __init__(self, tag=None, href=None, bracketed=False):
        self.tag = tag
        self.href = href
        self.bracketed = bracketed  # whether it stands in brackets the page has itself
        self.pieces = []  # [(words, bold)], marks and brackets among them
        self.has_own = False  # of a raised one: whether it has words that are in no note
        self.holds_note = False  # of a raised one
        self.has_subscript = False
        self.first = None  # of a link: a raised figure it begins with, (start, end, as marked)
        self.said = ""  # of a link: its words that stand before this frame
        self.before = None  # what _before gives for its place, once it was asked for


def _words(pieces):
    return ANY_OF_THEM.sub("", "".join(words for words, _ in pieces))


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
    """The word before this place ("" if none), and whether white space follows it."""
    spaced = False
    suffix = []
    for frame in reversed(frames):
        for piece in reversed(frame.pieces):
            words = _words([piece])
            if not words:
                continue
            if suffix and words[-1].isspace():
                return "".join(reversed(suffix)), spaced
            if not suffix:
                spaced = spaced or words[-1].isspace()
            stripped = words.rstrip()
            tail = stripped.rsplit(None, 1)
            if not tail:
                continue
            if not suffix and tail[-1].endswith(","):
                return tail[-1], spaced
            suffix.append(tail[-1])
            # A number can span several pieces when some of its characters are styled.
            if tail[-1] != stripped or not all(ch.isdecimal() or ch in ".," for ch in stripped):
                return "".join(reversed(suffix)), spaced
    return "".join(reversed(suffix)), spaced


def _has_figure_or_letter(text):
    return any(ch.isalnum() for ch in text)


def _can_be_note(text):
    """Whether the words of a raised link are a note's mark: 4, a, ii, note 3; not TM, th, * or [4]."""
    if text[:1] == "[" or not _has_figure_or_letter(text) or text[0] in SIGNS or text[-1] in SIGNS:
        return False
    return text.lower().rstrip(".") not in ENDINGS


def _ends_a_word(text, word):
    """Whether raised letters are the end of the word or number before them: 19th, 1er, XIXe, no."""
    letters = text.rstrip(".,;:")
    if not letters.isalpha():
        return False
    if len(letters) > 1:
        return True
    if letters in "oº" and word.strip(".,;:([{«“\"'") in ("n", "N"):
        return True
    return letters in "aeoªº" and bool(WHOLE_NUMBER.search(word) or ROMAN.search(word))


def _is_whole_number_before(word, upper, lower, slash):
    """Whether 2 stands before a fraction in 2<sup>1</sup>/<sub>2</sub>: it may be a power, 10^6/10."""
    return (
        word.isdecimal() and (word != "10" or slash == FRACTION_SLASH) and int(upper) < int(lower)
    )


def _fraction_line(pieces, start):
    """The slash between two halves, where nothing else but space stands between them."""
    slash = None
    for at in range(start, len(pieces)):
        text = _words([pieces[at]]).strip()
        if text:
            if slash or text not in FRACTION_LINES:
                return None
            slash = text
    return slash


def _needs_no_mark(mark, text, word, spaced):
    """Whether raised or lowered words cannot be misread as they are."""
    if not word or word[-1] == "[" or not _has_figure_or_letter(text):
        return True
    if text[0] == "[" and text[-1] == "]":
        return True
    if spaced and " " in text:  # small print, not a figure
        return True
    return mark == "^" and _ends_a_word(text, word)


class _Block:
    def __init__(self):
        self.frames = [_Frame()]
        self.links = []
        self.since_bracket = None  # what the page has after its last "[", while that is only notes
        self.over = None  # the last raised number, which may be the upper half of a fraction
        self.sign = None  # a raised sign, which belongs to a raised figure that follows it directly

    def add(self, words, bold):
        self.frames[-1].pieces.append((words, bold))
        if self.frames[-1].tag in RAISED:
            self.frames[-1].has_own = self.frames[-1].has_own or _has_figure_or_letter(words)
        _, bracket, after = words.rpartition("[")
        if not bracket:
            after = None if self.since_bracket is None else self.since_bracket + words
        if after is not None:
            after = re.sub(r"\s+", " ", after)
        self.since_bracket = after if after is None or len(after) <= LONGEST_NOTES else None

    def open(self, tag, href):
        if tag == "a":
            self.close("a")
        elif sum(frame.tag in RAISED for frame in self.frames) >= DEEPEST:
            return
        since = self.since_bracket
        bracketed = since is not None and bool(NOTES_IN_BRACKETS.fullmatch(since))
        self.frames.append(_Frame(tag, href, bracketed))

    def close(self, tag):
        """Close the last open `tag` and what is open in it; nothing, if none is open."""
        if not any(frame.tag == tag for frame in self.frames):
            return
        goes_on = None  # a link that a raised figure's end tag stands in goes on after it
        while True:
            frame = self.frames.pop()
            if frame.tag != "a":
                self._close_raised(frame)
            elif tag == "a":
                self._close_link(frame)
            else:
                goes_on = _Frame("a", frame.href, frame.bracketed)
                goes_on.said = self._close_link(frame, ended=False)
            if frame.tag == tag:
                break
        if goes_on:
            self.frames.append(goes_on)

    def finish(self):
        """Close what the page left open in this block."""
        while len(self.frames) > 1:
            frame = self.frames.pop()
            if frame.tag == "a":
                self._close_link(frame)
            else:
                self._close_raised(frame, ended=False)

    def _before_frame(self, at, frame):
        """What stands before a frame, whose place is AT; it does not change while the frame is open."""
        if frame.before is None:
            frame.before = _before(self.frames[:at])
        return frame.before

    def _close_raised(self, frame, ended=True):
        parent = self.frames[-1]
        plain, text = frame.pieces, tidy(_words(frame.pieces))
        start = len(parent.pieces)
        if not text or (frame.tag == "sub" and self._is_lower_half(parent, text)):
            parent.pieces += plain
            return
        word, spaced = self._before_frame(len(self.frames), frame)
        spaced = spaced or _words(plain)[0].isspace()
        if self.sign and self.sign[:3] == (parent, start, frame.tag):
            _, _, _, start, sign_pieces, word, spaced = self.sign
            plain = sign_pieces + plain
            text = tidy(_words(plain))
            del parent.pieces[start:]
        self.sign = None
        marked = self._marked(frame, plain, text, word, spaced, ended)
        if frame.tag == "sup" and parent.href and not _before([parent])[0]:
            # Whether it is a note is known when the link ends.
            parent.first = (start, start + len(plain), marked)
            marked = plain
        parent.pieces += marked
        end = len(parent.pieces)
        if plain is frame.pieces and all(
            ch in SIGNS for ch in text
        ):  # one sign, not several joined
            self.sign = (parent, end, frame.tag, start, plain, word, spaced)
        if frame.tag == "sup" and HALF.fullmatch(text):
            joined = not spaced and (word[-1:].isalnum() or word[-1:] == ")")
            self.over = (parent, start, end, plain, word if joined else "")

    def _marked(self, frame, plain, text, word, spaced, ended):
        """The pieces of a raised or lowered figure with the mark and the brackets it needs."""
        mark = RAISED[frame.tag]
        if frame.holds_note and not frame.has_own:
            return plain
        if _needs_no_mark(mark, text, word, spaced):
            if not text[-1].isdigit():
                return plain
            return _wrapped(plain, OPENS_RAISED if mark == "^" else OPENS_LOWERED, CLOSES)
        if frame.tag == "sub":
            outer = next((f for f in reversed(self.frames) if f.tag in RAISED), None)
            if outer is not None and outer.tag == "sup":
                outer.has_subscript = True
        if text[0] == "(" and text[-1] == ")":
            return _wrapped(plain, mark)
        if ended and (" " in text or frame.has_subscript or SIGN_INSIDE.search(text)):
            return _wrapped(plain, mark + "(", ")")
        return _wrapped(plain, mark + OPENS, CLOSES)

    def _is_lower_half(self, parent, text):
        """Whether a lowered number is the lower half of a fraction, whose upper half is mended."""
        if not self.over or not HALF.fullmatch(text):
            return False
        holder, start, end, plain, whole = self.over
        self.over = None
        slash = _fraction_line(parent.pieces, end) if holder is parent else None
        if not slash:
            return False
        if whole and not _is_whole_number_before(whole, tidy(_words(plain)), text, slash):
            return False
        parent.pieces[start:end] = [(" " if whole else "", plain[0][1]), *plain]  # 2 1/2, not 21/2
        if parent.first and parent.first[0] == start:
            parent.first = None
        return True

    def _close_link(self, frame, ended=True):
        """Put a link's pieces where it stood. Gives its words; ended: whether to list it as well."""
        at = next((n for n, f in enumerate(self.frames) if f.tag in RAISED), None)
        raised = None if at is None else self.frames[at]
        in_sup = raised is not None and raised.tag == "sup" and bool(frame.href)
        text = tidy(_words(frame.pieces))
        note = in_sup and _can_be_note(text)
        if frame.first:
            start, end, marked = frame.first
            note = tidy(_words(frame.pieces[start:end])) == text and _can_be_note(text)
            if not note:
                frame.pieces[start:end] = marked
        said = frame.said + _words(_settled(frame.pieces))
        if ended and tidy(said):
            self.links.append({"text": tidy(said), "href": frame.href})
        if raised and in_sup and note:
            raised.holds_note = True
        elif raised:
            raised.has_own = raised.has_own or _has_figure_or_letter(text)
        # What stands before is looked for only for a note: a block may have thousands of links.
        if note and not frame.bracketed:
            follows = (
                raised.has_own or self._before_frame(at, raised)[0]
                if raised is not None
                else _before(self.frames)[0]
            )
            opening, closing = ("[", "]") if follows else (OPENS_NOTE, CLOSES_NOTE)
            frame.pieces = _wrapped(frame.pieces, opening, closing)
        self.frames[-1].pieces += frame.pieces
        return said


def _settled(pieces):
    """The pieces, each bracket that waits for a figure after it put in or taken out."""
    settled = []
    opened = []  # where the opening ones stand in settled
    closed = None  # the last pair that was closed with nothing after it yet: (its two places)
    for words, bold in pieces:
        for part in ANY_OF_THEM.split(words):
            if part in IF_FIGURE_FOLLOWS:
                opened.append((len(settled), part))
                settled.append(("", bold))
            elif part in CLOSING:
                closed = (opened.pop(), len(settled), part)
                settled.append(("", bold))
            elif part:
                if closed and part[0].isdigit():
                    (first, opening), last, closing = closed
                    settled[first] = (IF_FIGURE_FOLLOWS[opening], settled[first][1])
                    settled[last] = (CLOSING[closing], settled[last][1])
                closed = None
                settled.append((part, bold))
    return settled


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
    block.finish()
    return _settled(block.frames[0].pieces), block.links
