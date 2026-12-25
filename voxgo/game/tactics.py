"""Play-mode only. Match whole short clauses. If any independent clause cannot
be grounded, retain the previous translator for the complete utterance."""

import re

PLACES = {
    "top": "上路",
    "mid": "中路",
    "middle": "中路",
    "bot": "下路",
    "bottom": "下路",
    "jungle": "野区",
    "base": "基地",
    "top lane": "上路",
    "bot lane": "下路",
    "mid lane": "中路",
    "bottom lane": "下路",
}
OBJ = {
    "tower": "塔",
    "turret": "塔",
    "towers": "塔",
    "core": "核心",
    "boss": "首领",
    "dragon": "小龙",
    "baron": "大龙",
    "inhibitor": "高地水晶",
    "nexus": "基地水晶",
    "objective": "地图目标",
    "camp": "野怪营地",
    "ancient": "遗迹",
    "roshan": "肉山",
    "creeps": "小兵",
}
ACT = {
    "push": "推",
    "pushing": "推",
    "go": "去",
    "rotate": "转去",
    "going": "去",
    "go to": "去",
    "going to": "去",
    "defend": "守",
    "protect": "保护",
    "take": "拿下",
    "attack": "进攻",
    "cover": "掩护",
    "watch": "注意",
    "gank": "抓",
    "hit": "打",
    "focus": "集火",
    "do": "打",
    "doing": "打",
    "get": "拿下",
    "destroy": "摧毁",
    "rush": "冲",
    "hold": "守住",
    "ward": "插眼监视",
    "farm": "刷",
    "kill": "击杀",
}
SUB = {
    "we're": "我们",
    "we are": "我们",
    "i'm": "我",
    "i am": "我",
    "they're": "他们",
    "they are": "他们",
    "he's": "他",
    "she's": "她",
    "let's": "我们一起",
    "can we": "我们能不能",
    "we should": "我们应该",
    "we need to": "我们得",
    "we have to": "我们必须",
    "i need to": "我得",
    "i have to": "我得",
    "we can": "我们可以",
    "they might be": "他们可能在",
    "they are probably": "他们可能在",
    "they're probably": "他们可能在",
    "he is": "他",
    "she is": "她",
    "i can": "我可以",
    "can you": "你能不能",
}


def clause(s, scene):
    s = s.lower().strip(" ,.?!-").replace("’", "'")
    s = re.sub("^(?:(?:okay|ok|yeah|yes|alright|well|hey|oh|yo|bro|actually)[ ,]+)+", "", s)
    if not s:
        return ""
    if scene not in ("fps", "moba"):
        return ""
    places = (
        {
            "a": "A点",
            "b": "B点",
            "c": "C点",
            "a site": "A点",
            "b site": "B点",
            "c site": "C点",
            "mid": "中路",
            "middle": "中路",
            "a long": "A大",
            "b long": "B大",
            "c long": "C大",
        }
        if scene == "fps"
        else PLACES
    )
    if scene == "fps":
        if s in ["i'm down", "i am down", "i got knocked", "i got knocked down"]:
            return "我倒了"
        if s in ("on me", "on me now"):
            return "我这有人"
        if s in ("drop bomb", "drop the bomb", "drop the spike"):
            return "把包丢下来"
        if s in ("keep your shield up", "keep that shield up", "keep the shield up"):
            return "举好盾"
        if m := re.fullmatch("(?:get|go|move|stand|stay) on (?:the )?(point|objective)", s):
            return "去占点"
        if m := re.fullmatch("(i'm|i am|we're|they're|he's|she's) (back )?on the (?:point|objective)", s):
            return SUB[m[1]] + ("回到据点了" if m[2] else "在点上")
        if m := re.fullmatch(
            "(?:just |please |someone |somebody )?(?:go|move|rotate)(?: to)? ([abc](?: site)?)( again| now)?",
            s,
        ):
            return ("再" if m[2] == " again" else "") + "去" + places[m[1]]
        if m := re.fullmatch(
            "(?:just |please )?plant(?: it| the bomb| the spike)? (?:at |on )?([abc](?: site)?)", s
        ):
            return "在" + places[m[1]] + "下包"
    if s in (
        "behind us",
        "behind you",
        "behind me",
        "above us",
        "below us",
        "on the left",
        "on the right",
        "to your left",
        "to your right",
    ):
        return dict(
            zip(
                (
                    "behind us",
                    "behind you",
                    "behind me",
                    "above us",
                    "below us",
                    "on the left",
                    "on the right",
                    "to your left",
                    "to your right",
                ),
                (
                    "我们身后",
                    "你身后",
                    "我身后",
                    "我们上面",
                    "我们下面",
                    "在左边",
                    "在右边",
                    "你左边",
                    "你右边",
                ),
            )
        )[s]
    if s in ("i'm ulting", "i am ulting", "i'm using my ult"):
        return "我在开大"
    if m := re.fullmatch(
        "(i|we|he|she|they) (don't have|have|has|doesn't have|have no|has no) (?:my |a |the |his |her |their )?(ult|ultimate|flash|mana|shield|ammo)",
        s,
    ):
        return (
            {"i": "我", "we": "我们", "he": "他", "she": "她", "they": "他们"}[m[1]]
            + ("有" if m[2] in ("have", "has") else "没有")
            + {
                "ult": "大招",
                "ultimate": "大招",
                "flash": "闪现",
                "mana": "蓝",
                "shield": "护盾",
                "ammo": "弹药",
            }[m[3]]
        )
    if s in ("back up", "fall back", "retreat", "get back", "run away", "just run"):
        return "快撤"
    if s in ("get him", "kill him", "get her", "kill her", "get them", "kill them"):
        return "干掉" + {"him": "他", "her": "她", "them": "他们"}[s.split()[-1]]
    if s in ("don't chase", "don't chase him", "don't chase her", "don't chase them"):
        return "别追了"
    if scene == "moba":
        if s in ("i'm out of mana", "i have no mana", "out of mana", "no mana"):
            return "没蓝了"
        if m := re.fullmatch(
            "(?:the |their |our )?(tower|core|nexus|boss|dragon|turret)(?:'s| is) (almost dead|low|down|dead|gone|up)",
            s,
        ):
            return (
                ("我方" if s.startswith("our") else "敌方" if s.startswith("their") else "")
                + OBJ[m[1]]
                + ("快没血了" if m[2] in ("almost dead", "low") else "刷新了" if m[2] == "up" else "没了")
            )
        if m := re.fullmatch("(we|they|i) (?:got|took|killed|destroyed) (?:the )?(\\w+)", s):
            if m[2] in OBJ:
                return {"we": "我们", "they": "他们", "i": "我"}[m[1]] + "拿下了" + OBJ[m[2]]
    if m := re.fullmatch("(.*?) (?:all |at |in |on |in the )?([\\w ]+)", s):
        for subject, label in SUB.items():
            if s.startswith(subject + " "):
                tail = re.sub("^(?:(?:at|on|in|the|all|probably) )+", "", s[len(subject) + 1 :])
                if tail in places and subject not in (
                    "i can",
                    "we should",
                    "we can",
                    "let's",
                    "can we",
                    "can you",
                    "i need to",
                    "we need to",
                    "i have to",
                    "we have to",
                ):
                    return (
                        label
                        + ("都" if " all " in s else "")
                        + ("在" if "在" not in label else "")
                        + places[tail]
                    )
    lead = ""
    for sub in sorted(SUB, key=len, reverse=True):
        if s.startswith(sub + " "):
            lead = SUB[sub]
            s = s[len(sub) + 1 :]
            break
    for action in sorted(ACT, key=len, reverse=True):
        if not s.startswith(action + " "):
            continue
        dst = re.sub("^(?:the |a )", "", s[len(action) + 1 :])
        dst = re.sub(" (?:right now|now|please)$", "", dst)
        if dst in places:
            return lead + ACT[action] + places[dst]
        if scene == "moba" and dst in OBJ:
            return lead + ACT[action] + OBJ[dst]
    return ""


def direct(s, scene):
    if len(s) > 135 or scene == "general":
        return ""
    if re.search(
        "\\b(?:work|coffee|movie|game title|party|friend|photo|camera|phone|school|office|plan|website|book|meeting|quote|means|said|letter|alarm|garden|shop online|flight|dinner|hotel|story)\\b",
        s,
        re.I,
    ):
        return ""
    q = [
        x
        for x in re.split("(?<=[.!?])\\s+|,\\s*", s.strip())
        if x
        and x.lower().strip(" ,.?!")
        not in ("yes", "yeah", "okay", "well", "oh", "ok", "yo", "alright", "hey", "bro", "actually")
    ]
    if not 1 <= len(q) <= 5:
        return ""
    zh = [clause(x, scene) for x in q]
    if not all(zh):
        return ""
    return "，".join((z + ("？" if x.endswith("?") else "") for (z, x) in zip(zh, q)))
