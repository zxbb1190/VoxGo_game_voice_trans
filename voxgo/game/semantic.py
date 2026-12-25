"""Single OPUS call for the unhandled remainder, with typed clauses and explicit signs."""

import re

from . import contextual, extra, focus, scene, tactics
from .evidence import AVOID
from .focus import ZNEG, norm, signed

ACK = {
    "yes": "是",
    "yeah": "对",
    "yep": "对",
    "no": "不",
    "nope": "不",
    "okay": "好的",
    "ok": "好",
    "okey": "好",
    "alright": "好",
    "all right": "好",
    "wait": "等等",
    "sorry": "抱歉",
    "thanks": "谢谢",
    "thank you": "谢谢",
    "nice": "漂亮",
    "nice one": "漂亮",
    "watch out": "小心",
    "hold on": "等一下",
    "never mind": "算了，取消",
    "nevermind": "算了，取消",
    "forget it": "算了",
    "no worries": "别担心",
    "no problem": "没问题",
    "don't worry": "别担心",
    "i don't know": "我不知道",
    "i have no idea": "我也不清楚",
    "i got it": "我搞定了",
    "got it": "明白",
    "on my way": "我在路上",
    "not yet": "还没有",
    "not now": "现在不行",
    "run": "快跑",
    "go": "走",
    "help": "救命",
    "quick": "快",
    "back": "退",
    "stop": "停",
    "go back": "回去",
    "go in": "上",
    "get out": "撤出来",
    "careful": "小心",
    "behind you": "在你身后",
    "on me": "在我这里",
    "one hp": "只剩一滴血",
    "low hp": "残血",
    "to your left": "在你左边",
    "to your right": "在你右边",
    "left": "左边",
    "right side": "右侧",
    "left side": "左侧",
    "right there": "就在那里",
    "right here": "就在这里",
    "my bad": "我的错",
    "well played": "打得好",
    "good job": "干得好",
}
WHO = {
    "i": "我",
    "he": "他",
    "she": "她",
    "we": "我们",
    "they": "他们",
    "you": "你",
    "someone": "有人",
    "somebody": "有人",
    "enemy": "敌人",
    "enemies": "敌人",
    "one": "一个人",
    "two": "两个人",
    "three": "三个人",
    "four": "四个人",
    "five": "五个人",
}
states = {
    "dead": "死了",
    "alive": "还活着",
    "low": "残血了",
    "one": "一滴血",
    "one shot": "一枪就死",
    "half": "半血",
    "coming": "来了",
    "coming in": "进来了",
    "pushing": "在推进",
    "rotating": "在转点",
    "running": "在跑",
    "running away": "在逃跑",
    "on me": "贴我脸了",
    "on you": "在你身边",
    "on us": "在我们这里",
    "behind you": "在你身后",
    "behind me": "在我身后",
    "above you": "在你上方",
    "above me": "在我上面",
    "below me": "在我下边",
    "down": "倒了",
    "safe": "安全了",
    "here": "在这里",
    "there": "在那里",
    "right here": "就在这里",
    "right there": "就在那里",
    "out": "出来了",
    "going back": "在往回走",
    "going in": "要进了",
    "back": "回来了",
    "ready": "准备好了",
    "coming back": "回来了",
    "in trouble": "有麻烦了",
    "fighting": "在打架",
    "reloading": "在换弹",
    "stunned": "被晕了",
    "healing": "在回血",
    "fine": "没事",
    "good": "没问题",
    "out of ammo": "没子弹了",
}
gear = {
    "ult": "大招",
    "ultimate": "大招",
    "flash": "闪现",
    "mana": "蓝",
    "smoke": "烟",
    "smokes": "烟",
    "vision": "视野",
    "ammo": "子弹",
    "health": "血",
    "hp": "血",
    "armor": "护甲",
    "shield": "盾",
    "heals": "治疗",
    "money": "钱",
    "bkb": "BKB",
    "teleport": "传送",
    "cooldown": "冷却",
    "gun": "枪",
    "a gun": "枪",
    "an awp": "大狙",
    "spike": "爆能器",
    "the spike": "爆能器",
    "the bomb": "包",
    "the point": "占领点",
}
locations = {
    "left": "左侧",
    "right": "右侧",
    "behind": "后面",
    "above": "上方",
    "below": "下方",
    "underneath": "下方",
    "the roof": "屋顶",
    "roof": "屋顶",
    "stairs": "楼梯",
    "the stairs": "楼梯",
    "upstairs": "楼上",
    "downstairs": "楼下",
    "bridge": "桥上",
    "the bridge": "桥上",
    "high ground": "高台",
    "the high ground": "高台",
    "the building": "楼里",
    "the house": "房子",
    "the smoke": "烟里",
    "the corner": "拐角",
    "spawn": "出生点",
    "the door": "门口",
    "base": "基地",
}
actions = {
    "push": "推进",
    "go": "去",
    "rotate": "转点",
    "hit": "打",
    "take": "拿下",
    "fight": "打",
    "chase": "追",
    "engage": "开团",
    "jump": "跳",
    "leave": "走",
    "run": "跑",
    "stop": "停",
    "peek": "探头",
    "die": "死",
    "shoot": "开枪",
    "wait": "等",
    "help": "帮忙",
    "back": "回城",
    "move": "动",
    "rush": "冲",
    "hold": "守",
    "defend": "守",
    "plant": "下包",
    "defuse": "拆包",
    "attack": "攻击",
    "fall back": "撤退",
    "come": "过来",
    "get out": "撤出来",
    "go in": "进",
    "buy": "买",
    "ward": "插眼",
    "kill": "击杀",
    "use": "用",
}
from .intent import tactical_unit
from .lex import tactical
from .terms import map_term


def phrase(x, g):
    y = tactical_unit(x, g) or tactical(x, g) or map_term(x, g)
    if y:
        return y
    if x in ACK:
        return ACK[x]
    fps = contextual.mode(g) == "fps"
    p = locations.copy()
    if not fps:
        p.update(
            focus.words["moba"],
            **{
                "the tower": "塔",
                "turret": "防御塔",
                "the jungle": "野区",
                "the river": "河道",
                "their base": "对面基地",
                "our base": "我方基地",
                "bottom": "下路",
                "middle": "中路",
            },
        )
    if g in ("Valorant", "CS2"):
        p.update(focus.words["fps"])
        p.update(
            {
                "ct": "CT",
                "t spawn": "匪家",
                "ct spawn": "警家",
                "jungle": "Jungle位",
                "cat": "小道",
                "palace": "宫殿",
                "a main": "A大",
                "b main": "B大",
                "top mid": "中路远端",
                "back site": "包点后侧",
                "on site": "包点内",
            }
        )
        if x in ("flashbang", "flash bang"):
            return "闪光弹"
        if x in ("smoke out", "smoke's out", "smokes out"):
            return "烟扔出去了"
    m = re.fullmatch(
        "(?:there's |there are )?(one|two|three|four|five|enemy|enemies|someone|somebody)(?: still)? (?:at |in |on |by )?(.+?)(?: still| now)?",
        x,
    )
    if m and m[2] in p:
        return WHO[m[1]] + ("还" if "still" in x else "") + "在" + p[m[2]]
    if re.fullmatch("(?:above|below|behind|underneath|next to) (?:me|you|us)", x):
        (a, b) = x.rsplit(" ", 1)
        return (
            "在"
            + {"me": "我", "you": "你", "us": "我们"}[b]
            + {"above": "上面", "below": "下面", "behind": "身后", "underneath": "正下方", "next to": "旁边"}[
                a
            ]
        )
    m = re.fullmatch(
        "(i|he|she|they|we|you|someone|somebody|enemy)(?:'s|'re|'m| is| are| am| was| were|s)( not)? (.+)", x
    )
    if m:
        (a, neg, act) = m.groups()
        who = WHO[a]
        if act in states and (not neg):
            return who + states[act]
        place = re.sub("^(?:at|on|in|by) ", "", act)
        if place in p:
            return who + ("不" if neg else "") + "在" + p[place]
        a0 = act.split()[0]
        if a0 in ("going", "hitting", "pushing", "holding", "taking", "rotating"):
            dest = re.sub("^\\w+ (?:to )?", "", act)
            if dest in p:
                return (
                    who
                    + ("不" if neg else "")
                    + dict(
                        going="去", hitting="打", pushing="推", holding="守", taking="拿下", rotating="转去"
                    )[a0]
                    + p[dest]
                )
    m = re.fullmatch(
        "(i|we|you|he|she|they) (?:have|has|got|have got|has got|don't have|doesn't have) (?:no |any )?(.+)",
        x,
    )
    if m and m[2] in gear:
        obj = gear[m[2]] if not fps or m[2] != "flash" else "闪光弹"
        return WHO[m[1]] + ("没有" if signed(x) else "有") + obj
    m = re.fullmatch(
        "(?:(i|we|you|he|she|they) )?(don't|do not|never|can't|cannot|won't|shouldn't|can|let's|we should|we need to|we have to|i need to|i have to|can we|can you) (.+)",
        x,
    )
    (person, verb, act) = m.groups() if m else ("", "", x)
    prefix = (
        WHO.get(person, "")
        + {
            "": "",
            "don't": "不" if person else "别",
            "do not": "不" if person else "别",
            "never": "绝不" if person else "千万别",
            "can't": "不能",
            "cannot": "不能",
            "won't": "不会",
            "shouldn't": "不该",
            "can": "能",
            "let's": "我们一起",
            "we should": "我们应该",
            "we need to": "我们得",
            "we have to": "我们必须",
            "i need to": "我得",
            "i have to": "我得",
            "can we": "我们能不能",
            "can you": "你能不能",
        }[verb]
    )
    if act in actions and verb:
        return prefix + actions[act]
    for word in (
        "go",
        "rotate",
        "rush",
        "hold",
        "push",
        "take",
        "hit",
        "defend",
        "attack",
        "ward",
        "gank",
        "run",
        "retake",
    ):
        if act.startswith(word + " "):
            dest = re.sub("^(?:(?:over )?to |the )", "", act[len(word) + 1 :])
            if dest in p:
                return (
                    prefix
                    + {"gank": "抓", "retake": "回防", "rotate": "转去", "run": "跑去"}.get(
                        word, actions.get(word, "")
                    )
                    + p[dest]
                )
    return ""


def part(text, g):
    x = norm(text)
    if not x or scene.blocked(text, g) or AVOID.search(text):
        return ""
    for _ in range(3):
        y = phrase(x, g)
        if y:
            break
        if not re.match("^(?:oh|yo|okay|ok|yeah|alright|hey|well|bro|just|and|so|but|uh|um|guys)[, ]+", x):
            break
        x = re.sub("^[a-z]+[, ]+", "", x)
    if not y:
        y = focus.precise(text, g)
    if not y:
        y = tactics.clause(x, contextual.mode(g)) or ""
    if signed(text) and (not ZNEG.search(y)) and (x not in ("never mind", "nevermind", "no worries")):
        return ""
    if text.endswith("?") and y and (not y.endswith("？")):
        y += "？"
    return y


def translate(req, g, base, gate, clock, pilot, prior):
    text = req.text
    if scene.blocked(text, g) or AVOID.search(text) or len(text) > 128:
        return (base(req.text), "")
    clauses = [
        q.strip()
        for q in re.split("(?<=[.!?,])\\s+|\\s+(?=but (?:not|don't|i |they |he |she |we ))", text)
        if q.strip()
    ]
    mapped = [part(x, g) for x in clauses]
    if any(mapped) and len(clauses) <= 7:
        if len(clauses) > 1 and any(
            (
                not s
                and (
                    len(norm(x).split()) == 1
                    or norm(x).endswith((" not", " to", " at", " in", " on", " the", " and", " or"))
                )
                for (s, x) in zip(mapped, clauses)
            )
        ):
            mapped = []
        if mapped and sum((not x for x in mapped)) <= 1:
            out = []
            for k, v in zip(clauses, mapped):
                z = v or base(k)
                if not z:
                    continue
                if not out or out[-1] != z:
                    out.append(z)
            if out:
                pilot.last = None
                return ("，".join(out), "all" if all(mapped) else "partial")
    s = focus.direct(text, g, gate.translate(text, g, clock))
    if s:
        pilot.last = None
        return (s, "prior")
    out = pilot.call(req, base)
    first = out
    out = contextual.clean(text, out, g, extra.touch) or text
    out = scene.post(text, out, g)
    out = focus.after(text, out, g)
    if signed(text) and (not ZNEG.search(out)):
        out = first
    return (out, "")
