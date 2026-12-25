"""Complete clause patterns selected on historical game errors. No fuzzy match and no extra translation calls."""

import re

from . import contextual
from .shadow import clause

subject = {"i": "我", "we": "我们", "he": "他", "she": "她", "you": "你", "they": "他们"}


def tactical_unit(text, g):
    scene = contextual.mode(g)
    if scene == "general" or contextual.ORD.search(text):
        return ""
    x = " ".join(text.casefold().replace("’", "'").strip(" .,!?").split())
    if not x or len(x.split()) > 15:
        return ""
    z = clause(x, g)
    if z:
        return z
    if x in ("yup", "yep", "yeah"):
        return "对"
    if x in ("nah", "nope"):
        return "不"
    if scene == "moba":
        if g == "LoL" and x in ("flash", "no flash", "flash down", "flash is down"):
            return {"flash": "闪现"}.get(x, "没闪现")
        m = re.fullmatch(
            "(?:now )?(i|we|you|they)(?:'m|'re| am| are) (not )?(?:gonna|going to) ward (it|there|here|mid|top|bot|river|the river)(?: because (?:i'm|i am) a good support)?",
            x,
        )
        if m and (" because " not in x or m[1] == "i"):
            return (
                subject[m[1]]
                + ("不打算" if m[2] else "要")
                + {
                    "it": "去",
                    "here": "在这里",
                    "there": "在那里",
                    "mid": "在中路",
                    "top": "在上路",
                    "bot": "在下路",
                }.get(m[3], "在河道")
                + "插眼"
                + ("，因为我是个好辅助" if " because " in x and m[1] == "i" else "")
            )
        m = re.fullmatch(
            "(i|we|they|you|he|she)(?:'ve|'s| have| has) got (no |an? )?(ult|ultimate|flash|smite|teleport)",
            x,
        )
        if m and (m[3] not in ("flash", "smite") or g == "LoL"):
            return (
                subject[m[1]]
                + ("没有" if m[2] == "no " else "有")
                + dict(ult="大招", ultimate="大招", flash="闪现", smite="惩戒", teleport="传送")[m[3]]
            )
        m = re.fullmatch(
            "(i|we|they|you|he|she)(?:'m|'re|'s| am| are| is) (not )?(?:getting |got )?rooted", x
        )
        if m:
            return subject[m[1]] + ("没" if m[2] else "") + "被定身了"
        m = re.fullmatch("(i|we|they|you|he|she) (?:got|was|were) rooted", x)
        if m:
            return subject[m[1]] + "被定身了"
        m = re.fullmatch(
            "(?:i don't like (?:that |how ))?(we|they|you|i) (have no|don't have|have) (?:any )?vision( now)?",
            x,
        )
        if m:
            return (
                ("我不喜欢" if x.startswith("i don't like") else "")
                + subject[m[1]]
                + ("现在" if m[3] else "")
                + ("没有" if m[2] != "have" else "有")
                + "视野"
            )
    if scene == "fps":
        if g in ("Fortnite", "Warzone", "PUBG", "Apex", "Overwatch"):
            m = re.fullmatch(
                "(i|we|you|they) (do need|need|don't need|got|want) (?:a )?(?:rez|res|revive)", x
            )
            if m:
                return (
                    subject[m[1]]
                    + {
                        "do need": "确实需要",
                        "need": "需要",
                        "don't need": "不需要",
                        "got": "得到了",
                        "want": "想要",
                    }[m[2]]
                    + "救援"
                )
            m = re.fullmatch("(i|we|they|you|he|she)(?:'m|'re|'s| am| are| is) (not )?down( too| again)?", x)
            if m and m[3]:
                return (
                    subject[m[1]]
                    + {" too": "也", " again": "又", None: ""}[m[3]]
                    + ("没" if m[2] else "")
                    + "倒地"
                    + ("" if m[2] else "了")
                )
            m = re.fullmatch("(?:i |we )?(?:got |knocked )(?:the )?(one|two|three|1|2|3|him|her) down", x)
            if m:
                return (
                    ("我" if x.startswith("i ") else "我们" if x.startswith("we ") else "")
                    + "击倒了"
                    + {"one": "一个", "two": "两个", "three": "三个", "him": "他", "her": "她"}.get(
                        m[1], m[1] + "人"
                    )
                )
        m = re.fullmatch(
            "(they|we|you) (?:have |got |have got )(?:the |a )?high ground(?: on (us|them|you))?", x
        )
        if m:
            return (
                subject[m[1]]
                + "占了高地"
                + ("，能压制" + subject[m[2].replace("us", "we").replace("them", "they")] if m[2] else "")
            )
        if x in ("they're fighting it out", "they are fighting it out"):
            return "他们正在交火"
    return ""
