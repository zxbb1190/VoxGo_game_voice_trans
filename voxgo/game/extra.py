"""Follow-up after M. No source keys, marks, times or reference text as runtime inputs."""

import re

from . import tactics

lex = tactics.direct


def fuller(s, scene):
    if scene != "moba":
        return lex(s, scene)
    z = lex(s, scene)
    if z:
        return z
    if len(s) > 145 or re.search(
        "\\b(?:work|boss at work|office|clock|movie|movie theater|old friend|phone|med school|coffee|website|shower gel|homes?|dinner|camera|boss at|lunch|mail|letter|news|shirt|shoes|shop online|trip)\\b",
        s,
        re.I,
    ):
        return ""
    q = [x.strip().lower().strip(" .?!-") for x in re.split("(?<=[.!?])\\s+|,\\s*", s.replace("’", "'"))]
    q = [
        i
        for i in q
        if i
        not in ("", "well", "yeah", "ok", "alright", "okay", "oh", "hey", "to be honest", "actually", "so")
    ]
    if not 1 <= len(q) <= 5:
        return ""
    d = []
    for x in q:
        x = re.sub("^(?:(?:and|but|yeah|no|okay|ok|now|oh|please|actually|just|wait) )+", "", x)
        x = re.sub("^(?:we |i )(?=we |i )", "", x)
        if x in ("no", "yes", "wait"):
            d.append({"no": "不", "yes": "是", "wait": "等等"}[x])
            continue
        if x in ("i'm low mana", "i'm low on mana", "i have low mana", "my mana is low"):
            d.append("我快没蓝了")
            continue
        if x in ("i need mana", "get mana", "get some mana", "need mana", "restore mana"):
            d.append("需要回蓝")
            continue
        if x in ("i need to heal", "i'm low", "i'm low health"):
            d.append("我残血了")
            continue
        if x in ("boss", "baron", "dragon", "roshan"):
            d.append(tactics.OBJ[x])
            continue
        if m := re.fullmatch(
            "(auto|attack|focus|stun|hook|heal|shield|save|kill|chase) (him|her|them|me)", x
        ):
            d.append(
                {
                    "auto": "普攻",
                    "attack": "打",
                    "focus": "集火",
                    "stun": "晕住",
                    "hook": "钩",
                    "heal": "治疗",
                    "shield": "给盾保护",
                    "save": "救",
                    "kill": "击杀",
                    "chase": "追",
                }[m[1]]
                + {"him": "他", "her": "她", "them": "他们", "me": "我"}[m[2]]
            )
            continue
        if m := re.fullmatch(
            "(?:wait for|hold for) (my|your|our|his|her) (skill|cooldown|ult|ultimate|flash|abilities|ability)",
            x,
        ):
            d.append(
                "等"
                + {"my": "我", "your": "你", "our": "我们", "his": "他", "her": "她"}[m[1]]
                + "的"
                + {"ult": "大招", "ultimate": "大招", "flash": "闪现"}.get(m[2], "技能")
            )
            continue
        if m := re.fullmatch(
            "(do you have|i don't have|i have|he has|she has|he doesn't have|she doesn't have) (?:my |your |his |her )?(r|ult|ultimate|q|w|e|skill|mana|tp|flash|shield)( yet)?",
            x,
        ):
            term = {
                "ult": "大招",
                "ultimate": "大招",
                "r": "大招",
                "tp": "传送",
                "skill": "技能",
                "mana": "蓝",
                "flash": "闪现",
                "shield": "护盾",
            }.get(m[2], m[2].upper() + "技能")
            head = {
                "do you have": "你有",
                "i have": "我有",
                "i don't have": "我还没有",
                "he has": "他有",
                "she has": "她有",
                "he doesn't have": "他没有",
                "she doesn't have": "她没有",
            }[m[1]]
            d.append(head + term + ("吗" if m[1] == "do you have" else ""))
            continue
        if m := re.fullmatch(
            "(?:they're|they are|they might be|he's|she's) (?:probably )?(?:(?:getting|taking|doing|at) (?:the )?)?(top|bottom|bot|middle|mid|boss|baron|dragon|roshan)",
            x,
        ):
            who = "他" if x.startswith("he") else "她" if x.startswith("she") else "他们"
            d.append(
                who
                + ("可能" if "might" in x or "probably" in x else "")
                + ("在打" if re.search("getting|taking|doing", x) else "在")
                + (tactics.OBJ.get(m[1]) or tactics.PLACES[m[1]])
            )
            continue
        if x in ("i gotta wait", "i need to wait", "i have to wait"):
            d.append("我得等一下")
            continue
        if x in ("you're fine", "you are fine"):
            d.append("你没事")
            continue
        if x in ("watch out", "careful", "be careful"):
            d.append("小心")
            continue
        a = tactics.clause(x, scene)
        if not a:
            return ""
        d.append(a)
    return "，".join(d)


def touch(text, zh, scene):
    if scene != "moba":
        return zh
    if re.search("\\bmana\\b", text, re.I):
        zh = re.sub("马纳|玛娜|马娜|玛纳", "法力值", zh)
    if re.search("\\b(?:wait for|have|use|using|save|cast)\\b.{0,16}\\bskills?\\b", text, re.I):
        zh = re.sub("技巧|本事", "技能", zh)
    if re.search("\\b(?:i |we |you )?(?:have|need|got) (?:a |my |the )?shield\\b", text, re.I):
        zh = zh.replace("屏蔽罩", "护盾")
    if re.search("\\bauto (him|her|them)\\b", text, re.I):
        zh = re.sub("让(他们|他|她)自动驾驶", "普攻\\1", zh)
    if re.search("\\b(?:attack|hit) (?:the|their) (?:tower|turret)\\b", text, re.I):
        zh = zh.replace("撞上塔", "打塔").replace("撞到塔了", "打塔")
    return zh
