"""Bounded local agreement over successively longer views of one utterance."""
import re
from difflib import SequenceMatcher


_WORD = re.compile(r"[+-]?\d+(?:[.,]\d+)*%?|\w+(?:['’.-]\w+)*")


def _words(text):
    return [m.group().casefold().replace("’", "'") for m in _WORD.finditer(text)]


def stable_prefix(earlier, later):
    """Keep only whole words confirmed with additional right-hand context."""
    first = _words(earlier)
    words = _words(later)
    count = 0
    for left, right in zip(first, words):
        if left != right:
            break
        count += 1
    # Do not publish a one-word coincidence or the current live edge.
    count = min(count, len(words) - 1)
    if count < 3 or len(set(words[:count])) < 2:
        return ""
    boundary = list(_WORD.finditer(later))[count - 1].end()
    while boundary < len(later) and later[boundary] in ",.!?;:":
        boundary += 1
    return later[:boundary]


def uncommitted_tail(prefix, final):
    """Consume a committed prefix once. Never strip repetitions elsewhere."""
    if not prefix:
        return final
    sent, words = _words(prefix), _words(final)
    if not sent or not words:
        return final
    n = len(sent)
    if words[:n] == sent:
        end = n
    else:
        # The longer decode may fix a word or add/drop a leading filler.
        # Accept a shifted boundary only with an anchored matching suffix.
        end = 0
        for a, b, size in SequenceMatcher(None, sent, words[:n+2], autojunk=False).get_matching_blocks():
            if not size:
                continue
            if a == b == 0:
                end = size
            if a + size == n and size >= 2 and abs(a-b) <= 1:
                end = b + size
        if not end:
            # A different hypothesis may contain corrections. Don't discard
            # unrelated words just because they occupy the same positions.
            return final
    if end >= len(words):
        return ""
    boundary = list(_WORD.finditer(final))[end - 1].end()
    return final[boundary:].lstrip(",.!?;: \t\r\n")


class IncrementalTranscript:
    """Only the speech worker writes hypotheses. A reset invalidates the window."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.window = None
        self.revision = None
        self.draft = ""
        self.committed = ""

    def observe(self, window, revision, text):
        if window is None:
            return ""
        if window is not self.window or revision != self.revision:
            self.clear()
            # The confirmation cannot grow the common prefix beyond this
            # draft. Avoid a second decode when agreement is impossible.
            words = _words(text)
            if len(words) < 3 or len(set(words)) < 2:
                return ""
            self.window, self.revision = window, revision
            self.draft = text
            return ""
        if self.committed:
            return ""
        return stable_prefix(self.draft, text)

    def finish(self, window, revision, text):
        if window is not self.window or revision != self.revision:
            return text
        tail = uncommitted_tail(self.committed, text)
        self.clear()
        return tail
