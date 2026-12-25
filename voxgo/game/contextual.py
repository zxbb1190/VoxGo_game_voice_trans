"""Experimental only. Source-dependent semantic guards. No transcript lookup or second decode."""

import re

from . import profiles


def mode(game):
    return profiles.kind(game)


ORD = re.compile(
    "\\b(?:meal|meeting|picture|books?|song|says?|said|phone|laptop|school|lesson|language|tickets?|movie|camera|news|trip|planes?|flight|hotel|train|report|assignment|website|internet|email|parents?|deadline|quote|work|office|manager|my boss|traffic|download|photos?|shop|bill|file|breakfast|lunch|dinner|water|coffee|card|kitchen|windows|homework|alarm|vacation|battery|dog|shirt|bike|airplane|shopping|garden|car|trees?|letter|toys?)\\b",
    re.I,
)
PUA = re.compile("[\ue000-\uf8ff]")


def recover(z):
    if not PUA.search(z):
        return z
    try:
        b = z.encode("gb18030")
        fixed = b.decode("big5")
        if (
            fixed.encode("big5") != b
            or PUA.search(fixed)
            or (not re.search("[，。！？；：、]", fixed))
            or (not re.search("[一-\u9fff]", fixed))
        ):
            return ""
        if sum(
            (c.isascii() or "㐀" <= c <= "\u9fff" or c in "，。！？；：「」、（）" for c in fixed)
        ) < 0.97 * len(fixed):
            return ""
        return fixed
    except UnicodeError:
        return ""


def blocked(s, g):
    return mode(g) == "general" or bool(ORD.search(s)) or len(s) > 155


COMMON = {
    "i'm dead": "我死了",
    "i am dead": "我死了",
    "i died": "我死了",
    "he's dead": "他死了",
    "she's dead": "她死了",
    "they're dead": "他们死了",
    "i'm alive": "我还活着",
    "i'm going in": "我上了",
    "go in": "上",
    "get out": "撤出来",
    "get out of there": "快离开那儿",
    "back off": "撤退",
    "wait for me": "等等我",
    "i'm coming": "我来了",
    "i'm on my way": "我在路上",
    "help me": "帮帮我",
    "help": "救命",
    "heal me": "奶我",
    "need healing": "需要治疗",
    "i need healing": "我需要治疗",
    "group up": "集合",
    "regroup": "重新集合",
    "i got him": "我干掉他了",
    "got him": "干掉他了",
    "i got her": "我干掉她了",
    "i got one": "我干掉了一个",
    "watch out": "小心",
    "wait": "等等",
    "nice": "漂亮",
    "my bad": "我的错",
    "good job": "打得好",
    "nice job": "干得好",
    "good game": "打得好",
    "good try": "尽力了",
    "come here": "过来",
    "don't go in": "先别上",
    "don't push": "别压上去",
    "don't die": "别死",
    "don't fight": "别打",
    "hold on": "等一下",
    "let's go": "走",
    "i have my ult": "我有大招",
    "i don't have my ult": "我没大招",
}
ITEM = {
    "LoL": {
        "drake": "小龙",
        "baron": "大龙",
        "dragon": "小龙",
        "herald": "先锋",
        "blue": "蓝BUFF",
        "red": "红BUFF",
        "wave": "兵线",
        "minions": "小兵",
        "inhib": "高地水晶",
        "nexus": "基地水晶",
    },
    "Dota2": {
        "creeps": "小兵",
        "ancient": "遗迹",
        "roshan": "肉山",
        "rosh": "肉山",
        "rune": "符",
        "barracks": "兵营",
    },
    "HotS": {"camp": "野怪营地", "boss": "首领", "core": "核心"},
    "Overwatch": {
        "cart": "运载目标",
        "payload": "运载目标",
        "point": "点",
        "shield": "盾",
        "barrier": "屏障",
    },
    "Apex": {"ring": "安全区", "zone": "安全区", "high ground": "高点", "shield": "护盾"},
    "Valorant": {"spike": "包", "bomb": "包", "site": "包点"},
    "CS2": {"bomb": "包", "site": "包点"},
}
FPS = {
    "cover me": "掩护我",
    "reloading": "换弹中",
    "i'm reloading": "我在换弹",
    "one shot": "一枪就死",
    "one down": "倒了一个",
    "two down": "倒了两个",
    "he's down": "他倒了",
    "she's down": "她倒了",
    "pick me up": "拉我一把",
    "revive me": "救我一下",
    "out of ammo": "没弹药了",
    "watch the flank": "小心绕后",
    "push in": "压进去",
}
SUB = {
    "i": "我",
    "i'm": "我",
    "he's": "他",
    "she's": "她",
    "they're": "他们",
    "we're": "我们",
    "we": "我们",
    "they": "他们",
    "he": "他",
    "she": "她",
    "you": "你",
}


def phrase(x, g, fuller):
    m = mode(g)
    if m == "general":
        return ""
    if x in COMMON:
        return COMMON[x]
    if m == "fps" and x in FPS:
        return FPS[x]
    if re.fullmatch("(?:(?:just|please|guys|okay|yeah|oh|hey|yo|uh|well|all right|alright) )+.+", x):
        x = re.sub("^(?:(?:just|please|guys|okay|yeah|oh|hey|yo|uh|well|all right|alright) )+", "", x)
        if x in COMMON:
            return COMMON[x]
    if z := re.fullmatch(
        "(i'm|he's|she's|they're|we're) (almost dead|low|really low|one|one shot|one hit|at (?:one|1) hp|out of mana|out of ammo|full hp)",
        x,
    ):
        return SUB[z[1]] + {
            "almost dead": "快死了",
            "out of mana": "没蓝了",
            "out of ammo": "没子弹了",
            "full hp": "满血",
        }.get(z[2], "残血了")
    if z := re.fullmatch(
        "(i|he|she|they|we|you) (?:have|has|got) (?:only )?(\\d+) (hp|health|mana|kills?|deaths?|assists?)", x
    ):
        return (
            SUB[z[1]]
            + "有"
            + z[2]
            + {
                "hp": "点血",
                "health": "点血",
                "mana": "点蓝",
                "kill": "个击杀",
                "death": "次死亡",
                "assist": "次助攻",
            }[z[3].rstrip("s")]
        )
    if z := re.fullmatch(
        "(?:we need to |let's |can we |we should |i'm gonna )?(take|kill|steal|start|push|defend|attack|contest|secure|focus|hit|clear|drop|plant|defuse|pick up|doing|do|stop|move|hold|capture|protect) (?:the )?([a-z ]+)",
        x,
    ):
        item = ITEM.get(g, {}).get(z[2])
        if not item:
            return (
                fuller(x, m)
                if m == "moba"
                and z[2] in ("turret", "towers", "tower", "objective")
                or (g in ("CS2", "Valorant") and re.fullmatch("[abc](?: site| long)?", z[2]))
                else ""
            )
        subj = next(
            (
                b
                for (a, b) in [
                    ("we need to ", "我们得"),
                    ("let's ", "一起"),
                    ("can we ", "能不能"),
                    ("we should ", "我们应该"),
                    ("i'm gonna ", "我要"),
                ]
                if x.startswith(a)
            ),
            "",
        )
        return (
            subj
            + dict(
                zip(
                    "take kill steal start push defend attack contest secure focus hit clear drop plant defuse pickup doing do stop move hold capture protect".split(),
                    "拿下 击杀 抢 开打 推 守 进攻 争夺 拿稳 集火 打 清 丢 下 拆 捡起 在打 打 拦住 移动 守住 占领 保护".split(),
                )
            )[z[1].replace(" ", "")]
            + item
        )
    if g not in ("CS2", "Valorant") and re.search("\\b(?:[abc] site|[abc] long|bomb|spike|[abc])$", x):
        return ""
    if g != "Overwatch" and re.search("\\b(?:on (?:the )?point|on the objective)\\b", x):
        return ""
    if m == "moba":
        for v in ("boss", "baron", "roshan", "dragon", "nexus", "ancient", "inhibitor"):
            if re.search("\\b" + v + "\\b", x) and v not in ITEM.get(g, {}):
                return ""
    if x in (
        "on me",
        "back up",
        "on point",
        "boss",
        "fall back",
        "cover me",
        "push a",
        "going to",
        "hold",
        "get him",
        "get her",
        "take a",
        "plant it",
    ):
        return ""
    if x.startswith(("no ", "not ", "never ")) and x != "no mana":
        return ""
    return fuller(x, m)


def tactical(s, g, fuller):
    if blocked(s, g):
        return ""
    q = [x for x in re.split("(?<=[.!?])\\s+|,\\s*", s.lower().replace("’", "'").strip()) if x.strip()]
    if not 1 <= len(q) <= 6:
        return ""
    chunks = []
    for v in q:
        x = v.strip(" .!?-")
        if len(q) > 1 and x in ("uh", "hey", "oh", "okay", "yeah", "ok", "alright", "well", "yo"):
            continue
        c = phrase(x, g, fuller)
        if not c:
            return ""
        c = c.rstrip("？") + ("？" if v.endswith("?") else "")
        if not chunks or c != chunks[-1]:
            chunks.append(c)
    return "，".join(chunks)


def clean(s, z, g, touch):
    if not z:
        return ""
    z = recover(z)
    if not z or blocked(s, g):
        return z
    z = touch(s, z, mode(g))
    for word, a, b in [
        ("ult", "终极能力|终极技能", "大招"),
        ("mana", "玛那|马那|马纳|法力值", "蓝量"),
        ("respawn", "重生", "复活"),
    ]:
        if re.search("\\b" + word + "\\b", s, re.I):
            z = re.sub(a, b, z)
    if mode(g) == "moba":
        if re.search("\\b(?:creeps|minions)\\b", s, re.I):
            z = re.sub("小黄人|爪牙|小喽啰|小兵们|仆从", "小兵", z)
        if re.search("\\b(?:bot lane|bottom lane)\\b", s, re.I):
            z = re.sub("底线|底道|下车道", "下路", z)
    if g == "Overwatch" and re.search("\\bpayload\\b", s, re.I):
        z = z.replace("有效载荷", "运载目标")
    return z
