"""Guard rails for English short utterances. No history-based fabrication of negation or positions."""

import re

from . import contextual, scene

NEG = re.compile(
    "\\b(?:no|nope|not|never|none|nothing|nobody|neither|without|cannot|can't|won't|ain't|[a-z]+n't)\\b", re.I
)
ZNEG = re.compile("不|没|无|别|莫|未|禁止|甭|勿|免|拒|非|休想|还差")


def norm(t):
    return re.sub("\\s+", " ", t.lower().replace("’", "'").strip(" .!?,;:"))


def signed(t):
    return bool(NEG.search(norm(t)))


words = {
    "ack": {
        "okay": "好的",
        "ok": "好的",
        "yep": "对",
        "yes": "对",
        "nope": "不",
        "no": "不",
        "got it": "明白",
        "wait": "等一下",
        "stop": "停",
        "run": "快跑",
        "help": "救命",
        "dead": "死了",
        "nice": "漂亮",
        "run away": "快跑",
        "come here": "过来",
        "keep running": "继续跑",
        "fall back": "撤退",
        "watch out": "小心",
        "good job": "干得好",
        "not yet": "还没有",
        "never mind": "算了",
        "underneath": "下方",
        "im down": "我倒了",
    },
    "actions": {
        "go": "去",
        "push": "推",
        "retreat": "撤",
        "shoot": "开枪",
        "peek": "探头",
        "rush": "冲",
        "jump": "跳",
        "move": "动",
        "fight": "打",
        "run": "跑",
        "rotate": "转点",
        "attack": "进攻",
        "engage": "开团",
        "chase": "追",
        "farm": "发育",
        "heal": "治疗",
        "plant": "下包",
        "defuse": "拆包",
        "reload": "换弹",
        "take it": "拿",
        "kill him": "杀他",
        "go in": "进去",
        "die": "死",
        "do it": "这么做",
        "stop": "停",
        "back": "回城",
    },
    "objects": {
        "hp": "血了",
        "mana": "蓝了",
        "ult": "大招",
        "ultimate": "大招",
        "flash": "闪现",
        "meds": "药",
        "armor": "甲",
        "ammo": "子弹",
        "shields": "护盾",
        "shield": "护盾",
        "vision": "视野",
        "heals": "治疗",
        "smoke": "烟",
        "crowd control": "控制技能",
    },
    "fps": {
        "a": "A点",
        "b": "B点",
        "c": "C点",
        "a site": "A点",
        "b site": "B点",
        "c site": "C点",
        "connector": "连接",
        "garage": "车库",
        "heaven": "高台",
        "mid": "中路",
        "spawn": "出生点",
        "long": "长道",
        "short": "短道",
        "stairs": "楼梯",
        "ramp": "斜坡",
        "window": "窗口",
        "back site": "包点后方",
        "site": "包点",
        "flank": "侧翼",
        "tunnel": "隧道",
    },
    "moba": {
        "mid": "中路",
        "top": "上路",
        "bot": "下路",
        "mid lane": "中路",
        "top lane": "上路",
        "bot lane": "下路",
        "jungle": "野区",
        "river": "河道",
        "dragon": "小龙",
        "baron": "大龙",
        "base": "基地",
        "tower": "防御塔",
    },
}
pron = {"i": "我", "he": "他", "she": "她", "you": "你", "we": "我们", "they": "他们"}


def atomic(x, g):
    kind = contextual.mode(g)
    fps = kind == "fps"
    p = words[kind]
    if x in words["ack"]:
        return words["ack"][x]
    x = re.sub("\\b(\\w+)(?: \\1){1,5}\\b", "\\1", x)
    if x in words["ack"]:
        return words["ack"][x]
    m = re.fullmatch(
        "(?:(i|he|she|we|you|they) )?(don't|do not|never|can't|cannot|can't really|shouldn't|won't) (.+)", x
    )
    if m and m[3] in words["actions"]:
        a = words["actions"][m[3]]
        if m[2] in ("don't", "do not", "never") and (not m[1]):
            return "别" + a
        return (
            pron.get(m[1], "")
            + {
                "shouldn't": "不该",
                "can't": "不能",
                "cannot": "不能",
                "can't really": "不太能",
                "won't": "不会",
                "never": "从不",
            }.get(m[2], "不")
            + a
        )
    m = re.fullmatch("(?:(?:i|we|they) (?:have |got |don't have (?:any )?)?)?(?:no |out of )?(.+)", x)
    if m and m[1] in words["objects"] and (signed(x) or "out of" in x):
        return pron.get(x.split()[0], "") + "没" + words["objects"][m[1]]
    m = re.fullmatch(
        "(?:(one|two|three|four|enemy|enemies|someone|he's|she's|they're) )?(?:in |on |at )?(?:the )?(?:(close|back|left|right|close left|close right) )?(.+)",
        x,
    )
    if m and m[3] in p and (m[1] or m[2]) and (g in ("CS2", "Valorant") or not fps):
        what = {
            "one": "一个",
            "two": "两个",
            "three": "三个",
            "four": "四个",
            "enemy": "敌人",
            "enemies": "敌人",
            "someone": "有人",
            "he's": "他",
            "she's": "她",
            "they're": "他们",
        }.get(m[1], "")
        return (
            what
            + ("在" if what else "")
            + p[m[3]]
            + {
                "close": "近点",
                "back": "后方",
                "left": "左边",
                "right": "右边",
                "close left": "左侧近点",
                "close right": "右侧近点",
            }.get(m[2], "")
        )
    return ""


def precise(t, g):
    if g == "general" or scene.blocked(t, g):
        return ""
    clauses = re.split("(?<=[,.!?])\\s+", t.strip())
    if len(clauses) > 6:
        return ""
    out = []
    for clause in clauses:
        x = norm(clause)
        if not x:
            return ""
        if clause.endswith("?") and x in words["ack"]:
            return ""
        y = atomic(x, g)
        if not y:
            return ""
        if signed(x) and (not ZNEG.search(y)):
            return ""
        if clause.endswith("?"):
            y += "？"
        if not out or out[-1] != y:
            out.append(y)
    return "，".join(out)


def direct(t, g, prev):
    s = precise(t, g)
    if s:
        return s
    if signed(t) and (not ZNEG.search(prev)):
        return ""
    return prev


def after(en, zh, game):
    if scene.blocked(en, game) or (signed(en) and (not ZNEG.search(zh))):
        return zh
    if contextual.mode(game) == "moba" and re.search("\\bminions?\\b", en, re.I):
        zh = zh.replace("仆人", "小兵").replace("奴才", "小兵")
        if "fire minion" in en.lower():
            zh = zh.replace("消防员", "火焰兵")
    return zh
