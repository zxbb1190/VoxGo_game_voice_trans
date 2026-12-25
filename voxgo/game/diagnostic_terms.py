"""Previously isolated guard, promoted before freeze."""

import re


def guard(text, g):
    x = " ".join(text.casefold().strip(" ,.!").split())
    if g in {"Valorant", "CS2"}:
        m = re.fullmatch("([1-9][0-9]{1,2}) (?:on|at) ([abc])(?: site)?", x)
        if m and int(m[1]) <= 200 and (m[2] != "c" or g == "Valorant"):
            return m[2].upper() + "点，" + m[1]
    if g == "Valorant":
        m = re.fullmatch(
            "(kill ?joy|sage|neon|jett|raze|phoenix|cypher|omen|viper|reyna|sova|breach)(?:'s| is)? (not |still )?(?:on |at )(?:the )?([abc] )?site",
            x,
        )
        if m:
            name = {
                "killjoy": "奇乐",
                "sage": "贤者",
                "neon": "霓虹",
                "jett": "捷风",
                "raze": "雷兹",
                "phoenix": "不死鸟",
                "cypher": "零",
                "omen": "幽影",
                "viper": "蝰蛇",
                "reyna": "芮娜",
                "sova": "猎枭",
                "breach": "铁臂",
            }[m[1].replace(" ", "")]
            return (
                name
                + {"not ": "不在", "still ": "还在", None: "在"}[m[2]]
                + (m[3] or "").strip().upper()
                + "包点"
            )
    if g in {"LoL", "Dota2", "Smite", "MobileLegends", "HotS", "Strife"}:
        m = re.fullmatch(
            "(someone|somebody|they|he|she)(?:'s|'re| is| are)? (not )?(?:stealing|taking) (our|their|my|your)(?: \\3)? (red |blue )?buff",
            x,
        )
        if m:
            return (
                {"someone": "有人", "somebody": "有人", "he": "他", "she": "她", "they": "他们"}[m[1]]
                + ("没有" if m[2] else "正在")
                + "抢"
                + {"our": "我方", "their": "对方", "your": "你的", "my": "我的"}[m[3]]
                + {None: "增益", "red ": "红 Buff", "blue ": "蓝 Buff"}[m[4]]
            )
    return ""
