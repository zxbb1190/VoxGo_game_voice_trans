"""Bounded transcript continuation, included in this experiment."""

import re

from . import bridge, scene
from .focus import norm

CONTROL = re.compile(
    "\\b(?:push.to.talk|talk|mute|voice chat|hotkey|keybind|button|keyboard|turn (?:it|that) (?:on|off)|press (?:the )?key|recording)\\b",
    re.I,
)
ENDPOINT = re.compile(
    "(?:(?:to|at|into|through|on|towards|in) )?(?:(?:the|their|our) )?(?:top|mid|bottom|bot|base|jungle|river|tower|inhibitor|pit|baron|dragon|site|spawn|bridge|heaven|stairs|garage|back site|left|right|here|there|them|him|her|a|b|c)(?: main| site| lane| tower)?(?: now| yet| please)?"
)


def restore(old, new, g):
    if not old or not new or CONTROL.search(old + " " + new) or re.search("[!.?]$", old.strip()):
        return ""
    if scene.blocked(old, g) or scene.blocked(new, g):
        return ""
    a = norm(old).rstrip("-")
    b = norm(new)
    a = re.split("(?<=[!.?,])\\s+", a)[-1]
    m = re.fullmatch(
        "((?:(?:i|we|he|she|you|they)(?:'m|'re|'s| am| are| is)? )?(?:not |don't |do not |won't |can't |cannot |never |shouldn't |mustn't )?)(push|pushing|go|going|hit|hitting|peek|shoot|shooting|engage|fight|rotate|rotating|plant|chase|take|hold|rush|attack|move|defuse)",
        a,
    )
    if m and m[1] and b.startswith(m[2] + " "):
        tail = b[len(m[2]) + 1 :]
        if ENDPOINT.fullmatch(tail):
            if re.fullmatch(
                "(?:to |at |on )?[abc](?: site| main)?(?: now| yet| please)?", tail
            ) and g not in ("Valorant", "CS2"):
                return ""
            return m[1] + new
    if re.fullmatch(
        "(?:i am|i'm|they're|they are|we're|we are|he is|she is|he's|she's)(?: not)? (?:behind|above|below|under|underneath)",
        a,
    ):
        if re.fullmatch(a.split()[-1] + " (?:me|you|us|him|her|them)(?: now)?", b):
            return a.rsplit(" ", 1)[0] + " " + new
    return ""


class Safe(bridge.Join):
    def merge(self, text, g, tm, quality, linked):
        prev = self.last
        (out, how) = super().merge(text, g, tm, quality, linked)
        if (
            not quality
            or not prev
            or (not self.last)
            or (not linked)
            or (prev[1] != g)
            or (not 0 < tm - prev[2] <= 3.6)
        ):
            return (text, "")
        old = prev[0]
        if CONTROL.search(old + " " + text):
            return (text, "")
        if how == "deduplicate":
            return (out, how)
        res = restore(old, text, g)
        if res:
            return (res, "narrow")
        if (
            how == "anchor"
            and re.search("\\b(?:until|unless|before|after|if)\\b", norm(text))
            and (not re.search("\\b(?:instead|cancel|actually|rather)\\b", norm(text)))
        ):
            return (out, how)
        return (text, "")
