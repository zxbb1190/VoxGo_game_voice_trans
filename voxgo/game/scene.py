"""Standalone runtime rules; caller supplies the selected game and the current ASR result."""

import re

from . import contextual as ctx
from . import extra

ORDINARY = re.compile(
    "\\b(?:rent|dishes|news|flashlight|photograph|prices?|shopping|shop|drive|receipt|battery|kitchen|cake|clothes|jacket|bank|store|taxi|bus|video|books?|go to bed|latency|server|mouse|mic|microphone|salary|traffic|download|concert|hospital|building|holiday|orders?|tickets?|tour|food|birthday|grocery|coffee|birthday|pizza|meal|television|umbrella|split the bill|fake|memory|chess|movie|music|report|meeting|call back|boss|concert|gardens?|ward room|camera|family|plastic|airport|station|picture|home|website|laundry|robot|computer|dinner|bill)\\b",
    re.I,
)


def blocked(t, g):
    return ctx.blocked(t, g) or bool(ORDINARY.search(t))


def short(x, game):
    if blocked(x, game) or len(x) > 85:
        return x
    if game in ("CS2", "Valorant"):
        x = re.sub("\\b(back|on|at|push|rush|holding|take|enter|clear) sight\\b", "\\1 site", x, flags=re.I)
        x = re.sub(
            "\\b(plant(?:ed|ing)? (?:the )?|drop(?:ped)? (?:the )?)spyke\\b", "\\1spike", x, flags=re.I
        )
    if game == "Apex":
        x = re.sub("\\bcaus(?:ic|tic) slow(?=[.!?, ]|$)", "Caustic's low", x, flags=re.I)
    if ctx.mode(game) == "moba":
        x = re.sub(
            "\\b(no|low on|out of|need more|spend|spent|restore|don't have any|regain|regen) (?:manner|manna)\\b",
            "\\1 mana",
            x,
            flags=re.I,
        )
        x = re.sub(
            "\\b(push|pushing|rotate to|gank|ganking|defend|defending) both lane\\b",
            "\\1 bot lane",
            x,
            flags=re.I,
        )
    if game == "Overwatch":
        x = re.sub(
            "\\b(switch(?:ing)? to|swap(?:ping)? to|pick(?:ing)?|enemy) (?:may|mai)\\b",
            "\\1 Mei",
            x,
            flags=re.I,
        )
    if ctx.mode(game) == "fps":
        x = re.sub("\\b(need|needs|give me) (some |more )?heels\\b", "\\1 \\2heals", x, flags=re.I)
    return x


def clean_text(t):
    return re.sub("\\s+", " ", t.lower().replace("’", "'").strip(" \n.,!?-"))


D = {
    "i": "我",
    "i'm": "我",
    "we": "我们",
    "we're": "我们",
    "you": "你",
    "he": "他",
    "he's": "他",
    "she": "她",
    "she's": "她",
    "they": "他们",
    "they're": "他们",
    "me": "我",
    "us": "我们",
    "him": "他",
    "her": "她",
    "them": "他们",
}
locs = {
    "top": "上路",
    "mid": "中路",
    "middle": "中路",
    "bottom": "下路",
    "bot": "下路",
    "jungle": "野区",
    "river": "河道",
}
base = {
    "fall back": "撤退",
    "back up": "往后撤",
    "get back": "快撤",
    "come back": "回来",
    "i need heals": "我需要治疗",
    "nice heal": "奶得好",
    "one left": "还剩一个",
    "all dead": "全死了",
    "i need help": "我需要帮忙",
    "wait wait wait": "等等",
    "run away": "快跑",
    "careful": "小心",
    "be careful": "小心",
    "go go go": "快上",
    "come with me": "跟我来",
    "group up": "集合",
    "where are you": "你在哪",
    "i see you": "我看到你了",
    "i see you guys": "我看到你们了",
    "are you coming": "你来吗",
    "you coming": "你来吗",
    "we can win": "我们能赢",
    "we got this": "我们能行",
    "i have no ult": "我没大",
    "no ult": "没大招",
    "on my way": "我在路上",
    "i need healing": "我需要治疗",
    "one more": "还有一个",
    "over here": "这边",
    "behind": "后面",
    "i got you": "我来帮你",
    "go back": "先回去",
    "get out": "快撤",
    "watch out": "小心",
    "i am coming": "我来了",
    "i'm down": "我倒了",
    "i'm here": "我在这",
}


def atom(x, g):
    x = re.sub("^(?:(?:oh|hey|yeah|uh|well|alright|okay|yo|just|guys|please|dude|so) )+", "", x)
    if x in base:
        return base[x]
    if z := re.fullmatch(
        "(?:they're |enemy |one |he's |she's )?(behind|under|above|in front of|next to) (me|you|us|him|her|them)",
        x,
    ):
        head = (
            "他们在"
            if x.startswith("they're")
            else "他在"
            if x.startswith("he's")
            else "她在"
            if x.startswith("she's")
            else "敌人在"
            if x.startswith("enemy")
            else "有一个在"
            if x.startswith("one")
            else "在"
        )
        return (
            head
            + D[z[2]]
            + {"behind": "身后", "under": "下面", "above": "上面", "in front of": "前面", "next to": "旁边"}[
                z[1]
            ]
        )
    if ctx.mode(g) == "fps":
        if x in ("on me", "on us"):
            return "在我这" if x == "on me" else "在我们这"
        if z := re.fullmatch(
            "(one|two|three|four|another|one more) (?:on |to )?(?:the |your )?(left|right)(?: side)?", x
        ):
            return ("左边" if z[2] == "left" else "右边") + {
                "one": "一个",
                "two": "两个",
                "three": "三个",
                "four": "四个",
                "another": "还有一个",
                "one more": "还有一个",
            }[z[1]]
        if g in ("CS2", "Valorant") and x in ("back site", "on site", "last one", "spike down"):
            return {
                "back site": "包点后方",
                "on site": "在包点",
                "last one": "最后一个",
                "spike down": "包掉了",
            }[x]
        if g == "Apex":
            if x in ("another team", "other team", "a different team"):
                return "另一队"
            if x in ("one cracked", "one's cracked", "cracked one"):
                return "打破一个盾"
    if ctx.mode(g) == "moba":
        if x in (
            "no mana",
            "no flash",
            "i have no mana",
            "we have no mana",
            "i have no flash",
            "out of mana",
            "no vision",
        ):
            return {
                "no mana": "没蓝了",
                "no flash": "没闪现",
                "i have no mana": "我没蓝了",
                "we have no mana": "我们没蓝了",
                "i have no flash": "我没闪现",
                "out of mana": "没蓝了",
                "no vision": "没视野",
            }[x]
        m = re.fullmatch(
            "(?:(i|i'm|he|he's|we|we're|they|they're|you|she|she's) )?(?:(need to|should|have to|can|gonna|will|can't|don't|don't need to|shouldn't|not) )?(go|push|rotate|defend|hold|gank|attack|going|pushing|coming|come|rotating|defending|take|clear|farm|at|in|on)(?: to)? (?:the )?(top|mid|middle|bottom|bot|jungle|river)(?: lane)?( tower| turret)?",
            x,
        )
        if m:
            (a, b, c, d, e) = m.groups()
            return (
                D.get(a, "")
                + {
                    "need to": "得",
                    "should": "应该",
                    "have to": "必须",
                    "can": "能",
                    "gonna": "要",
                    "will": "会",
                    "can't": "不能",
                    "don't": "别",
                    "don't need to": "不用",
                    "shouldn't": "不该",
                    "not": "不",
                }.get(b, "")
                + dict(
                    zip(
                        "go push rotate defend hold gank attack going pushing coming come rotating defending take clear farm at in on".split(),
                        "去 推 转去 防守 守住 抓 进攻 正去 在推 来 来 在转去 在守 拿下 清 发育 在 在 在".split(),
                    )
                )[c]
                + locs[d]
                + ("塔" if e else "")
            )
    return ctx.phrase(x, g, extra.fuller)


def translate(t, g):
    if blocked(t, g):
        return ""
    if not (s := re.split("(?<=[.!?])\\s+|,\\s+", t)) or len(s) > 7:
        return ""
    out = []
    for clause in s:
        x = clean_text(clause)
        if len(s) > 1 and x in ("okay", "yeah", "hey", "well", "oh", "uh", "all right"):
            continue
        a = atom(x, g)
        if not a:
            return ""
        if clause.endswith("?"):
            a = a.rstrip("？") + "？"
        if out[-1:] != [a]:
            out.append(a)
    return "，".join(out)


def post(t, z, g):
    if blocked(t, g):
        return z
    if ctx.mode(g) == "moba":
        for en, cn, rep in [
            ("push(?:ing)? top", "(?:推上顶端|顶上|推到顶部|推上去|推顶)", "推上路"),
            ("mana", "(?:玛纳|马纳|玛娜|法力值)", "蓝量"),
            ("ult(?:imate)?", "(?:终极目标|终极技能|终极能力)", "大招"),
            ("jungler", "(?:丛林杀手|丛林人)", "打野"),
            ("crowd control", "人群控制", "控制技能"),
            ("top laner", "(?:顶衣架|顶大衣|上路选手)", "上单"),
        ]:
            if re.search("\\b" + en + "\\b", t, re.I):
                z = re.sub(cn, rep, z)
        if g == "LoL" and re.search(
            "\\b(fight|fighting|steal|doing|take|taking|kill|killing) (the )?drake\\b", t, re.I
        ):
            z = z.replace("德雷克", "小龙")
    if g == "Overwatch" and re.search("\\b(?:switch(?:ing)?|swap(?:ping)?) to mei\\b", t, re.I):
        z = re.sub("小妹|梅花|梅", "小美", z)
    return z
