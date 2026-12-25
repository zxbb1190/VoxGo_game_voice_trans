"""Anchored game vocabulary. No free form spelling replacement, no inference of signs."""

import re

from . import contextual, scene
from .diagnostic_terms import guard


def repair(text, g, ok):
    if not ok or not text or scene.blocked(text, g) or contextual.ORD.search(text):
        return text
    t = text.strip().rstrip(".,!?")
    rules = []
    if contextual.mode(g) == "moba":
        rules = [
            (
                "(?:don't |do not |let's |we can |we can't )?(?:push|defend|gank|ward|rotate to) (mad)(?: lane| tower)?",
                "mid",
            ),
            ("(?:don't |do not |let's |we can |we can't )?(gang) (?:top|bot|mid)(?: lane)?", "gank"),
            ("(?:enemy|our|their) (?:top|mid|bot) (town) is (?:down|under attack)", "tower"),
        ]
    if g in ("CS2", "Valorant"):
        rules = [
            ("(?:one|two|three|four|five|no steps|footsteps) (?:at |in )?[ab] (men|man)", "main"),
            ("(?:plant|defuse|enemy|one|two|three) (?:at |on )?[ab] (sight)", "site"),
        ]
    if g in ("Overwatch", "Apex", "Fortnite", "Warzone", "PUBG"):
        rules = [("(?:i|we) (?:need|have|have no|don't have) (heels) and (?:ammo|shields|armor)", "heals")]
    for pat, word in rules:
        m = re.fullmatch(pat, t, re.I)
        if m:
            return t[: m.start(1)] + word + t[m.end(1) :] + text.strip()[len(t) :]
    return text


def tactical(x, g):
    z = guard(x, g)
    if z:
        return z
    if contextual.mode(g) == "general":
        return ""
    m = re.fullmatch(
        "(don't |do not |never )?(rotate|push|hold|flank|rush) (?:to )?(left|right|mid|middle|top|bot)(?: lane)?",
        x,
    )
    if m and (
        m[3] in ("left", "right")
        or contextual.mode(g) == "moba"
        or (g in ("CS2", "Valorant") and m[3] in ("mid", "middle"))
    ):
        return (
            ("别" if m[1] else "")
            + dict(rotate="转去", push="推", hold="守", flank="绕到", rush="冲")[m[2]]
            + dict(left="左侧", right="右侧", mid="中路", middle="中路", top="上路", bot="下路")[m[3]]
        )
    m = re.fullmatch(
        "(i|we|they|he|she|you) (can|can't|cannot|need to|don't need to) (push|retreat|engage|rotate|revive|defuse|plant|heal|reload)",
        x,
    )
    if m and (m[3] not in ("defuse", "plant") or g in ("CS2", "Valorant")):
        return (
            dict(i="我", we="我们", they="他们", he="他", she="她", you="你")[m[1]]
            + {"can": "能", "can't": "不能", "cannot": "不能", "need to": "需要", "don't need to": "不需要"}[
                m[2]
            ]
            + dict(
                push="推进",
                retreat="撤退",
                engage="开团",
                rotate="转点",
                revive="救人",
                plant="下包",
                defuse="拆包",
                heal="治疗",
                reload="换弹",
            )[m[3]]
        )
    return ""
