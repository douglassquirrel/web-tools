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
FRACTION_LINES = ("/", "\u2044")
HALF = re.compile(r"[0-9]{1,4}")  # of a fraction
# What may stand between a page's own bracket and a note's mark in it: [1, 2–5 and note
NOTES_IN_BRACKETS = re.compile(
    r"\s*(?:(?:notes?\s+)?(?:[0-9]{1,4}|[a-z])\s*(?:[,;–-]|and\b|&)\s*)*(?:notes?\s+)?"
)
LONGEST_NOTES = 60  # characters of them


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
        self.first = None  # of a link: a raised figure it begins with, (start, end, as marked)
        self.said = ""  # of a link: its words that stand before this frame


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
    """The word before this place ("" if none), and whether white space follows it."""
    spaced = False
    for frame in reversed(frames):
        for words, _ in reversed(frame.pieces):
            if words.strip():
                return words.split()[-1], spaced or words[-1].isspace()
            spaced = spaced or bool(words)
    return "", spaced


def _has_figure_or_letter(text):
    return any(ch.isalnum() for ch in text)


def _can_be_note(text):
    """Whether the words of a raised link are a note's mark: 4, a, ii, note 3; not TM, th, * or [4]."""
    if text[:1] == "[" or not _has_figure_or_letter(text):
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
    return letters in "aeoªº" and (word.rstrip(".")[-1:].isdigit() or bool(ROMAN.search(word)))


def _is_whole_number_before(word, upper, lower):
    """Whether 2 stands before a fraction in 2<sup>1</sup>/<sub>2</sub>: it may be a power, 10^6/10."""
    return word.isdecimal() and word != "10" and int(upper) < int(lower)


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

    def _close_raised(self, frame, ended=True):
        parent = self.frames[-1]
        plain, text = frame.pieces, tidy(_words(frame.pieces))
        start = len(parent.pieces)
        if not text or (frame.tag == "sub" and self._is_lower_half(parent, text)):
            parent.pieces += plain
            return
        word, spaced = _before(self.frames)
        spaced = spaced or _words(plain)[0].isspace()
        only_notes = frame.holds_note and not frame.has_own
        mark = RAISED[frame.tag]
        if only_notes or _needs_no_mark(mark, text, word, spaced):
            marked = plain
        elif " " in text and ended and not (text[0] == "(" and text[-1] == ")"):
            marked = _wrapped(plain, mark + "(", ")")
        else:
            marked = _wrapped(plain, mark)
        if frame.tag == "sup" and parent.href and not _before([parent])[0]:
            # Whether it is a note is known when the link ends.
            parent.first = (start, start + len(plain), marked)
            marked = plain
        parent.pieces += marked
        if frame.tag == "sup" and HALF.fullmatch(text):
            joined = not spaced and (word[-1:].isalnum() or word[-1:] == ")")
            self.over = (parent, start, len(parent.pieces), plain, word if joined else "")

    def _is_lower_half(self, parent, text):
        """Whether a lowered number is the lower half of a fraction, whose upper half is mended."""
        if not self.over or not HALF.fullmatch(text):
            return False
        holder, start, end, plain, whole = self.over
        self.over = None
        between = parent.pieces[end : end + 3]
        near = holder is parent and len(parent.pieces) <= end + 2
        if not near or _words(between).strip() not in FRACTION_LINES:
            return False
        if whole and not _is_whole_number_before(whole, tidy(_words(plain)), text):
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
        said = frame.said + _words(frame.pieces)
        if ended and tidy(said):
            self.links.append({"text": tidy(said), "href": frame.href})
        if raised and in_sup and note:
            raised.holds_note = True
        elif raised:
            raised.has_own = raised.has_own or _has_figure_or_letter(text)
        # What stands before is looked for only for a note: a block may have thousands of links.
        in_brackets = (
            note
            and not frame.bracketed
            and ((raised is not None and raised.has_own) or _before(self.frames[:at])[0])
        )
        self.frames[-1].pieces += _wrapped(frame.pieces, "[", "]") if in_brackets else frame.pieces
        return said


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
    return block.frames[0].pieces, block.links
