"""Previous round development rules. The clause function is enabled before this round."""

import re

MOBA = {"LoL", "Dota2", "Smite", "HotS", "MobileLegends"}
FPS = {"CS2", "Valorant", "Fortnite", "PUBG", "Apex", "Overwatch", "Warzone"}


def clause(s, g):
    if g not in MOBA | FPS or "?" in s:
        return ""
    x = s.lower().strip().rstrip("!.").replace("’", "'")
    if g == "LoL":
        m = re.fullmatch("((?:i guess |i think )?)(it|that)(?:'s| is| was) (not )?flash", x)
        if m:
            return (
                {"": "", "i guess ": "我猜", "i think ": "我觉得"}[m[1]] + ("不是" if m[3] else "是") + "闪现"
            )
        m = re.fullmatch("(double|triple) (jungle|support|adc)", x)
        if m:
            return {"double": "双", "triple": "三"}[m[1]] + {
                "jungle": "打野",
                "support": "辅助",
                "adc": "射手",
            }[m[2]]
    if g in FPS:
        m = re.fullmatch(
            "(they|we|he|she|you|i)(?:'re|'s|'m| is| are| am) (definitely |probably |still )?(not )?(up|down) (here|there)",
            x,
        )
        if m:
            return (
                {"they": "他们", "we": "我们", "he": "他", "she": "她", "i": "我", "you": "你"}[m[1]]
                + {None: "", "probably ": "可能", "definitely ": "肯定", "still ": "还"}[m[2]]
                + ("不在" if m[3] else "在")
                + ("这边" if m[5] == "here" else "那边")
                + ("上面" if m[4] == "up" else "下面")
            )
        m = re.fullmatch("(?:just |right )?(up|down) (here|there)", x)
        if m:
            return "就在" + ("这边" if m[2] == "here" else "那边") + ("上面" if m[1] == "up" else "下面")
    if g in ("Valorant", "CS2"):
        m = re.fullmatch("(?:the )?last(?: one| guy| enemy)?(?: is|'s)? (not |very )?low", x)
        if m:
            return "最后一人" + {None: "残血", "not ": "血量不低", "very ": "血量极低"}[m[1]]
    return ""
