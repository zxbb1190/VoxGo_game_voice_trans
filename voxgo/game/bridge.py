import re

from . import scene
from .focus import norm, signed


class Join:
    def __init__(self):
        self.last = None

    def merge(self, text, g, tm, quality, linked):
        prev = self.last
        self.last = None
        if not text or not quality or scene.blocked(text, g):
            return (text, "")
        self.last = (text, g, tm)
        if not prev or not linked or prev[1] != g or (not 0 < tm - prev[2] <= 3.6):
            return (text, "")
        left = prev[0]
        a = norm(left).rstrip("-").split()
        b = norm(text).split()
        if not a or not b:
            return (text, "")
        for n in range(min(6, len(a) - 1, len(b) - 1), 0, -1):
            if a[-n:] != b[:n] or len(b) != len(text.split()) or len(a) != len(left.split()):
                continue
            if (
                re.search("[.!?]$", left.strip())
                and n >= 2
                and re.search("[.!?]$", text.split()[n - 1])
                and (not signed(" ".join(b[:n])))
            ):
                return (" ".join(text.split()[n:]), "deduplicate")
            h = " ".join(a[:-n])
            if re.search("[.!?]$", left.strip()) or re.search("[,!?.]", " ".join(text.split()[:n])):
                continue
            if n == 1 and a[-1] not in {
                "until",
                "unless",
                "before",
                "after",
                "push",
                "go",
                "peek",
                "fight",
                "engage",
                "move",
                "rotate",
                "take",
                "plant",
                "attack",
                "rush",
                "chase",
                "hold",
                "behind",
                "above",
                "under",
                "defuse",
                "shoot",
            }:
                continue
            if signed(text) and signed(h):
                continue
            if re.match("(?:i|we|they|he|you|she|but|no|not|don't|never)\\b", " ".join(b[n:])) and a[
                -1
            ] not in ("until", "unless", "before", "after"):
                continue
            head = " ".join(left.split()[:-n])
            head = re.split("(?<=[?!.,])\\s+", head)[-1]
            if not 1 <= len(head.split()) <= 8:
                continue
            if signed(head) or re.search(
                "\\b(?:until|unless|before|after|behind|above|under|on|at|going to|need to|going|rotate|push|coming|can't|don't|can we|can i|let's)\\b",
                " ".join(a[-4:]),
            ):
                return (head + " " + text, "anchor")
        return (text, "")
