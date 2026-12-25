"""Matches entire clauses only. No changes to English ASR or model weights."""

import re


def map_term(x, g):
    if g == "CS2" and re.search("\\bc\\b", x):
        return ""
    if g in ("Valorant", "CS2"):
        loc = {
            "main": "大",
            "site": "点",
            "short": "小道",
            "long": "长道",
            "link": "连接",
            "lobby": "厅",
            "ramp": "坡",
        }
        m = re.fullmatch(
            "(?:(?P<sub>one|two|three|four|five|1|2|3|4|5|many|so many|a lot|(?:foot)?steps|footsteps|no footsteps|no steps|enemy|enemies|someone|they're|he's|she's) (?:at |in |on )?)?([abc])(?: (main|site|short|long|link|lobby|ramp))?",
            x,
        )
        if m and (m[1] or m[3]):
            role = {
                "one": "1人",
                "two": "2人",
                "three": "3人",
                "four": "4人",
                "five": "5人",
                "many": "很多人",
                "so many": "好多人",
                "a lot": "很多人",
                "steps": "有脚步声",
                "footsteps": "有脚步声",
                "enemy": "有敌人",
                "enemies": "有敌人",
                "someone": "有人",
                "no steps": "没脚步声",
                "no footsteps": "没脚步声",
                "they're": "他们在",
                "he's": "他在",
                "she's": "她在",
            }
            where = m[2].upper() + loc.get(m[3], "点")
            who = role.get(m[1], (m[1] or "") + ("人" if m[1] else ""))
            return who + where if who.endswith("在") else where + who
        m = re.fullmatch("([abc]) (?:main |site )?(?:footsteps|steps)", x)
        if m:
            return m[1].upper() + ("大" if "main" in x else "点") + "有脚步声"
    if g in ("Apex", "Fortnite", "Warzone", "PUBG"):
        m = re.fullmatch(
            "(i|we|they|you) (?:actually |really )?(have no|don't have(?: any)?|need|have|got) (heals|meds|med kits?|medkits?|shields|shield cells|shield batteries|ammo|materials|mats)",
            x,
        )
        if m and (m[3] not in ("materials", "mats") or g == "Fortnite"):
            return (
                {"i": "我", "we": "我们", "you": "你", "they": "他们"}[m[1]]
                + ("没有" if m[2].startswith(("don't", "have no")) else "需要" if m[2] == "need" else "有")
                + {
                    "heals": "回血道具",
                    "meds": "药",
                    "shields": "护盾",
                    "shield cells": "小电",
                    "shield batteries": "大电",
                    "ammo": "子弹",
                    "materials": "建造材料",
                    "mats": "建造材料",
                }.get(m[3], "医疗包")
            )
        if g == "Apex" and x in ("scan", "no scan", "don't scan", "do not scan", "scan now"):
            return {"scan": "扫描", "scan now": "现在扫描"}.get(x, "别扫描")
    if g == "Dota2":
        m = re.fullmatch("(i|we|you|they) (can|can't|cannot|need to) buy ?back", x)
        if m:
            return (
                {"i": "我", "we": "我们", "you": "你", "they": "他们"}[m[1]]
                + {"can": "能", "need to": "得"}.get(m[2], "不能")
                + "买活"
            )
    if g in ("Dota2", "Smite", "LoL", "HotS", "MobileLegends", "Strife"):
        m = re.fullmatch(
            "(?:(our|their|enemy|the) )?(left|right|mid|middle|bot|bottom|top) (tower|turret|inhibitor|phoenix)(?:'s| has| is| was)?(?: been)? (destroyed|down|under attack|gone)",
            x,
        )
        if m:
            return (
                {"our": "我方", "their": "敌方", "enemy": "敌方"}.get(m[1], "")
                + {
                    "left": "左路",
                    "right": "右路",
                    "mid": "中路",
                    "middle": "中路",
                    "bot": "下路",
                    "bottom": "下路",
                    "top": "上路",
                }[m[2]]
                + {"phoenix": "凤凰", "inhibitor": "水晶"}.get(m[3], "防御塔")
                + ("正被攻击" if m[4] == "under attack" else "被摧毁了")
            )
        m = re.fullmatch("(?:get |go |fall )?back to (?:the )?base( now| as soon as possible| asap)?", x)
        if m:
            return ("马上" if m[1] == " now" else "尽快" if m[1] else "") + "回基地"
    return ""
