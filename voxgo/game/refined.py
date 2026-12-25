"""Single session/route. Model input and output only, independent of test data."""

import re
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    kind: str = ""
    direct: str = ""
    source: str = ""
    anchor: str = ""


ORD = re.compile(
    "梯子|后门|院子|快递|邮[包件]|物流|包[裹装]|拆包装|行李|开箱|网购|签收|寄来|拍照|照片|礼物|包子|外卖|手提包|背包|拆包[工费]|工厂|农[田药作民]|菜[地园]|果[园树]|花[园盆]|除虫|消毒|医院|医生|护士|药房|疫苗|针头|吊瓶|宠物|小狗|猫咪|孩子|家长|婴儿|亲戚|电影|拍戏|剧本|演员|观众|导演|直播间|团购|拼团|购物|付款|产品|商品|群[聊里]|进群|微信群|好友|聚会|车站|学校|老板|公司|招生|面试|老师|电梯|大招牌|没倒[水酒茶垃圾]|手机|广告|拐杖|书包|旅行|旅游|快[件照]|(?:\\b(?:delivery|post|parcel|mail|shopping|postage|package|box|suitcase|bag|order|gifts?|groceries|kitchen|dinner|chef|fish|meat|beef|pork|chicken|cigarettes?|tobacco|cigar|smoker|alarm|detector|campfire|fireplace|cooking|pizza|coffee|tea|bottle|table|sofa|shopping|party|birthday|wedding|parade|director|film|movie|camera|photo\\w*|lens|tripod|flashlight|flash drive|printer|laptop|battery|cartridge|website|site visit|screen|browser|page|file|spreadsheet|code|software|invoice|ticket|flight|terminal|gate number|train|bus|subway|driving|road trip|hotel|vitamin|school|class|grade|child|kids?|baby|doctor|hospital|nurse|medicine|vaccine|bill|interview|workshop|meeting|customers?|store|prices?|sales|stock|insurance|charges? against|court|spike in (?!attacker|defender|our spawn|their spawn|mid)|volleyball|dog|cat|book|pen|paint|design|garden|floor plan|plan [abc]|music|song|album|test|recipe|elevators?|weather|website|network|download|shoes?|shoestrings?|leads?|cards?|language|title|word|translate|means?|said|quote)\\b)",
    re.I,
)
HIGH = re.compile(
    "队友|交火|枪[声线]|击[倒杀]|残血|护甲|安全区|倒地|换弹|手雷|雷包|炸弹|冲点|[abc]点|技能|复活|爆头|开团.*大招|大招.*开团|坦克.*集火|集火.*坦克|\\b(?:enemy|enemies|teammates?|sniper|ammo|grenades?|defuse|flashbang|respawn|revive|flank|headshot|medic|healer|armor|rifle|shield|ultimate ability|ults?|[abc] site|attacker spawn|defender spawn)\\b|\\d+\\s*hp\\b|\\bspike (?:spotted|down|planted|dropped|carrier)\\b",
    re.I,
)
QUOTE = re.compile('[“”"‘「」?？]|这句话|这个词|说的是|怎么翻译|怎么说')
NUM = "(?:[0-9]{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|a hundred)"
DIG = {
    t: str(i + 1)
    for (i, t) in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
DIG.update(
    zip(
        "twenty thirty forty fifty sixty seventy eighty ninety a_hundred".split(),
        map(str, range(20, 101, 10)),
    )
)


def num(n):
    return DIG.get(n.replace(" ", "_"), n)


PLACES = {
    "a": "A点",
    "b": "B点",
    "c": "C点",
    "mid": "中路",
    "middle": "中路",
    "attacker spawn": "进攻方出生点",
    "defender spawn": "防守方出生点",
    "our spawn": "我方出生点",
    "their spawn": "对方出生点",
}
PLACES.update({n + "'s spawn": v for (n, v) in [("attacker", "进攻方出生点"), ("defender", "防守方出生点")]})
PLACES.update({n + "s spawn": v for (n, v) in [("attacker", "进攻方出生点"), ("defender", "防守方出生点")]})
FIX = {"see": "c", "sea": "c", "bee": "b", "be": "b", "ay": "a", "eh": "a", "mitt": "mid"}


def place(s, fix=False):
    s = re.sub("^(?:(?:at|on|in|to|towards?|from) )?(?:the )?(?:site )?", "", s).removesuffix(" site")
    if fix:
        s = FIX.get(s, s)
        if s in ("a tucker spawn", "attackers spawn", "attack or spawn"):
            s = "attacker spawn"
    return PLACES.get(s, "")


LOC = {
    "doorway": "门口",
    "door": "门",
    "entrance": "入口",
    "bridge": "桥",
    "window": "窗口",
    "stairs": "楼梯",
    "ramp": "坡道",
    "tunnel": "隧道",
    "tower": "塔",
    "hall": "大厅",
    "van": "面包车",
    "truck": "卡车",
    "roof": "屋顶",
    "wall": "墙",
    "garage": "车库",
    "kitchen": "厨房",
    "corner": "拐角",
    "car": "车",
    "box": "箱子",
    "lane": "路线",
    "exit": "出口",
    "balcony": "阳台",
    "tree": "树",
    "gate": "大门",
    "river": "河",
    "house": "房子",
    "building": "楼",
    "room": "房间",
    "left": "左边",
    "right": "右边",
    "east": "东边",
    "west": "西边",
    "north": "北边",
    "south": "南边",
    "front": "正面",
    "back": "背后",
    "above us": "我们上方",
    "below us": "我们下方",
    "behind us": "我们身后",
    "in front of us": "我们前方",
    "upstairs": "楼上",
    "downstairs": "楼下",
    "inside": "里面",
    "outside": "外面",
    "here": "这里",
    "there": "那里",
    "top": "上面",
}


def loc(s):
    s = s.strip()
    if place(s):
        return place(s)
    m = re.fullmatch(
        "(?:(on|in|at|by|near|under|below|above|behind|inside|outside|from|next to|around|through|across|beside) )?(?:the )?(?:(east|west|north|south|left|right|upper|lower) )?(.+)",
        s,
    )
    if not m:
        return ""
    (prep, d, x) = m.groups()
    p = LOC.get(x) or place(x)
    if not p:
        return LOC.get(s, "")
    if d:
        p = (
            dict(
                east="东侧",
                west="西侧",
                north="北侧",
                south="南侧",
                left="左侧",
                right="右侧",
                upper="上层",
                lower="下层",
            )[d]
            + p
        )
    return p + {
        "behind": "后方",
        "at": "",
        "under": "下方",
        "below": "下方",
        "above": "上方",
        "inside": "里面",
        "outside": "外面",
        "on": "上",
        "in": "里",
        "by": "旁",
        "near": "附近",
        "next to": "旁",
        "beside": "旁",
        "around": "周围",
        "across": "对面",
    }.get(prep, "")


def D(out, a="", k="phrase"):
    return Decision(k, direct=out, anchor=a)


def key(s):
    return re.sub("[\\s,.!;:，。！]+", " ", s.lower().replace("’", "'")).strip()


def cross(k, prev):
    if prev in ("hp", "count", "time"):
        if m := re.fullmatch("(?:no )?(?:not|not at|rather than) (" + NUM + ")", k):
            return D("不是" + num(m[1]) + {"hp": "点血", "time": "秒", "count": "人"}[prev], k="history")
    if prev in ("point", "count", "sound", "smoke"):
        if m := re.fullmatch("(?:no )?not (.+)", k):
            p = loc(m[1])
            if p:
                return D(("别封" if prev == "smoke" else "不在") + p, k="history")
    if prev == "ult":
        if m := re.fullmatch(
            "(ours|our's|theirs|theirs'|mine|his|hers|r is) (doesn't|does not|isn't|is not|does|is)", k
        ):
            who = {
                "ours": "我方",
                "our's": "我方",
                "r is": "我方",
                "theirs": "对方",
                "mine": "我",
                "his": "他",
                "hers": "她",
            }.get(m[1], "对方")
            return D(who + ("有" if m[2] in ("does", "is") else "没有") + "大招", k="history")
    return None


def tactical(k, fix):
    if m := re.fullmatch(
        "(the |our |their |enemy |your )?spike(?:'s|s| is| has been)? (planted|down|dropped|defused|located|spotted|here|lost|retrieved|acquired|recovered|secured|carrier down|carrier killed)(?: (.+))?",
        k,
    ):
        (team, state, site) = m.groups()
        p = place(site, fix) if site else ""
        if not site or p:
            who = {"our ": "我方", "enemy ": "敌方", "their ": "敌方", "your ": "你方"}.get(team, "")
            return D(
                (p + "，" if p else "")
                + who
                + "爆能器"
                + {
                    "planted": "已安放",
                    "down": "掉落",
                    "dropped": "掉落",
                    "defused": "已拆除",
                    "located": "已发现",
                    "spotted": "已发现",
                    "here": "在这里",
                    "lost": "掉了",
                    "retrieved": "已捡回",
                    "acquired": "已拿到",
                    "recovered": "已捡回",
                    "secured": "已拿到",
                    "carrier down": "携带者倒了",
                    "carrier killed": "携带者已阵亡",
                }[state],
                "point",
            )
    if m := re.fullmatch(
        "(we|you|they|i) (need|have to get|need to find|need to grab) (?:the |our )?spike( for (?:our|the) mission| now)?",
        k,
    ):
        return D(
            {"we": "我们", "i": "我", "you": "你", "they": "他们"}[m[1]]
            + ("执行任务" if m[3] and "mission" in m[3] else "现在" if m[3] else "")
            + "需要"
            + {"need": "", "have to get": "拿到", "need to find": "找到", "need to grab": "拿到"}[m[2]]
            + "爆能器",
            "point",
        )
    if m := re.fullmatch(
        "(i'll |i will |let me |i can |you |we'll |we will )?(take point|go first|cover the flank|watch the flank|lead the way|cover mid|watch mid|guard mid|rotate|push out|hold here|hold this angle|cover you)",
        k,
    ):
        who = {
            "i will ": "我来",
            "i'll ": "我来",
            "i can ": "我可以",
            "let me ": "让我",
            "you ": "你来",
            "we'll ": "我们来",
            "we will ": "我们来",
        }.get(m[1], "")
        return D(
            who
            + {
                "take point": "打头阵",
                "go first": "先上",
                "cover the flank": "掩护侧翼",
                "watch the flank": "看住侧翼",
                "lead the way": "带路",
                "cover mid": "掩护中路",
                "watch mid": "盯着中路",
                "guard mid": "守中路",
                "rotate": "转点",
                "push out": "向外压",
                "hold here": "守在这里",
                "hold this angle": "架住这个角度",
                "cover you": "掩护你",
            }[m[2]]
        )
    if m := re.fullmatch(
        "(?:don't|do not) (peek|push|rush|shoot|move) until (i|we|he|she|they|you) (?:finish )?(?:reload|reloading|reloads)(?: (my|our|his|her|their|your|the) (rifle|pistol|weapon|gun|shotgun|sniper rifle))?",
        k,
    ):
        who = {
            "i": ("我", "my"),
            "we": ("我们", "our"),
            "he": ("他", "his"),
            "she": ("她", "her"),
            "they": ("他们", "their"),
            "you": ("你", "your"),
        }[m[2]]
        if not m[3] or m[3] in ("the", who[1]):
            return D(
                "等"
                + who[0]
                + "给"
                + {
                    None: "武器",
                    "weapon": "武器",
                    "rifle": "步枪",
                    "sniper rifle": "狙击枪",
                    "gun": "枪",
                    "shotgun": "霰弹枪",
                    "pistol": "手枪",
                }[m[4]]
                + "换完弹再"
                + {"peek": "露头", "push": "推进", "rush": "冲", "shoot": "射击", "move": "移动"}[m[1]]
            )
    if m := re.fullmatch("(?:let's |we should )?(?:play|go) for (?:picks|a pick|pics)", k):
        if not k.endswith("pics") or fix:
            return D("找机会先拿人头")
    if m := re.fullmatch(
        "(?:we need|need|i need|give me|requesting|can i get) (?:a |some |an )?(heals?|medic|healing|weapon|gun|equipment|help|backup|support|cover|assistance|ammo|armor|drop|smokes?|flash|flashes)",
        k,
    ):
        return D(
            ("我们" if k.startswith("we ") else "我")
            + "需要"
            + {
                "heal": "治疗",
                "heals": "治疗",
                "medic": "医疗兵",
                "healing": "治疗",
                "weapon": "武器",
                "gun": "枪",
                "equipment": "装备",
                "help": "帮助",
                "backup": "增援",
                "support": "支援",
                "cover": "掩护",
                "assistance": "帮助",
                "ammo": "弹药",
                "armor": "护甲",
                "drop": "队友发枪",
                "smoke": "烟雾弹",
                "smokes": "烟雾弹",
                "flash": "闪光弹",
                "flashes": "闪光弹",
            }[m[1]]
        )
    if m := re.fullmatch(
        "(my |our |their |your )?(?:ult|ultimate|ability|ultimate ability)(?:'s| is)? (?:not ready yet|not ready|still charging|on cooldown|charging|almost charged|almost ready|ready|ready to go)",
        k,
    ):
        subj = {"my ": "我", "our ": "我方", "their ": "对方", "your ": "你"}.get(m[1], "")
        return D(
            (subj + "的" if subj else "")
            + ("技能" if "ability" in k and "ult" not in k else "大招")
            + (
                "快好了"
                if "almost" in k
                else "还没好"
                if "not ready" in k
                else "冷却中"
                if "cooldown" in k
                else "充能中"
                if "charging" in k
                else "好了"
            ),
            "ult",
        )
    m = re.fullmatch(
        "(?:(i see|i spotted|i saw|i found|there are|there is) )?(?:(multiple|several|many|a lot of|a few|"
        + NUM
        + ") )?(?:an |the )?(enemy|enemies|hostiles?|opponents?|spike|spikes|spike\\'s)(?: (spotted|seen|detected|down|dropped|is|are|here|found|located))?(?: (.+))?",
        k,
    )
    if m:
        (start, n, entity, state, where) = m.groups()
        sp = entity.startswith("spike")
        dest = place(where, fix) if where else ""
        if where and (not dest):
            return None
        if sp and n:
            return None
        if sp and (not (dest or state or start)):
            return None
        desc = (
            ("多名" if n in ("multiple", "a lot of", "several", "many", "a few") else num(n) + "名")
            if n
            else "多名"
            if entity in ("enemies", "hostiles", "opponents")
            else ""
        )
        what = "爆能器" if sp else desc + "敌人"
        if state in ("down", "dropped"):
            return D(what + ("掉在" if sp else "倒在") + (dest or "地上"), "point")
        if state == "here":
            dest = "这里" + dest
        if start or state in ("spotted", "seen", "detected", "found", "located"):
            return D(dest + "发现" + what, "point" if sp else "count")
        if not dest:
            return D(what, "count")
        return D(what + "在" + dest, "point" if sp else "count")
    if m := re.fullmatch(
        "(let's |let us |we're |i'm |i am |we are |someone |somebody |we should |we can |i'll |can someone )?(go|going|rotate|rotating|sneak|stack|rush|push|pushing|fake|faking|attack|defend|hold|watch|watching|heading|head|move|moving|meet|gather|regroup|group up|sneaking|stacking|rushing|plant|planting)(?: up)? (.+?)( now)?",
        k,
    ):
        (who, verb, dest, now) = m.groups()
        p = place(
            dest,
            fix
            and (
                verb == "go"
                and who in ("someone ", "somebody ")
                and (dest in ("be", "bee"))
                or verb
                in (
                    "rotate",
                    "rotating",
                    "sneak",
                    "stack",
                    "rush",
                    "push",
                    "pushing",
                    "faking",
                    "fake",
                    "plant",
                    "planting",
                    "stacking",
                    "rushing",
                )
            ),
        )
        if dest in ("to see", "to be", "to sea") and verb not in ("rotate", "rotating"):
            p = ""
        if p and (not dest.startswith("from ")):
            actor = {
                "someone ": "来个人",
                "somebody ": "来个人",
                "i'm ": "我在",
                "i am ": "我在",
                "i'll ": "我来",
                "we're ": "我们在",
                "we are ": "我们在",
                "we can ": "我们可以",
                "we should ": "我们应该",
                "let's ": "一起",
                "let us ": "一起",
            }.get(who, "")
            act = next(
                (
                    w
                    for (v, w) in [
                        ("go going head heading move moving", "去@"),
                        ("rotate rotating", "转@"),
                        ("sneak sneaking", "悄悄去@"),
                        ("stack stacking", "集中防守@"),
                        ("rush rushing", "快冲@"),
                        ("push pushing attack", "进攻@"),
                        ("fake faking", "佯攻@"),
                        ("defend hold", "守住@"),
                        ("watch watching", "盯住@"),
                        ("meet gather regroup group_up", "在@集合"),
                        ("plant planting", "在@下包"),
                    ]
                    if verb.replace(" ", "_") in v.split()
                )
            )
            return D(actor + ("现在" if now else "") + act.replace("@", p), "point")
    if m := re.fullmatch(
        "(we can |let's |we should )?(rotate|move) to (\\w+) if (they|the enemies|the enemy) (push|attack) from (\\w+)",
        k,
    ):
        (a, b) = (place(m[3], fix), place(m[6], fix))
        if a and b:
            return D(
                "如果他们从"
                + b
                + "进攻，我们"
                + {"we can ": "可以", "we should ": "应该"}.get(m[1], "就")
                + "转"
                + a,
                "point",
            )
    if m := re.fullmatch(
        "(i|we|you|he|she|they|the enemy|our medic|their medic)(?:'s|'m|'re| (?:has|have|is|are|got|only has|only have|has only|have only|has got|have got))(?: at| only)? ("
        + NUM
        + ") (?:hp|h p|health|health points|hit points)(?: left)?(?: not ("
        + NUM
        + "))?",
        k,
    ):
        who = {
            "i": "我",
            "we": "我们",
            "you": "你",
            "he": "他",
            "she": "她",
            "they": "他们",
            "the enemy": "敌人",
            "our medic": "我方医疗兵",
            "their medic": "对方医疗兵",
        }[m[1]]
        return D(who + "剩" + num(m[2]) + "点血" + ("，不是" + num(m[3]) + "点" if m[3] else ""), "hp")
    if m := re.fullmatch(
        "(i|we|he|she|they) (?:knock|knocked|downed)(?: down)? ("
        + NUM
        + ")(?: enemies| players| opponents)?(?: (.+))?",
        k,
    ):
        p = loc(m[3]) if m[3] else ""
        if (p or not m[3]) and (p or "down" in k or "enemies" in k):
            return D(
                {"i": "我", "we": "我们", "he": "他", "she": "她", "they": "他们"}[m[1]]
                + ("在" + p if p else "")
                + "击倒了"
                + num(m[2])
                + "人",
                "count",
            )
    if m := re.fullmatch(
        "(?:please )?(don't |do not )?(?:smoke|smoke off) (?:the )?(\\w+)( before we cross| now)?(?: not (?:the )?(\\w+))?",
        k,
    ):
        (p, q) = (loc(m[2]), loc(m[4]) if m[4] else "")
        if p and (q or not m[4]) and (not (m[1] and q)):
            return D(
                {None: "", " before we cross": "我们过去前，", " now": "现在"}[m[3]]
                + ("别" if m[1] else "")
                + "给"
                + p
                + "封烟"
                + ("，别封" + q if q else ""),
                "smoke",
            )
    if m := re.fullmatch(
        "(?:wait for my signal )?(don't |do not )?(?:throw|toss) (?:the |a )?(flash|flashbang|smoke|grenade)( yet| now)?",
        k,
    ):
        return D(
            ("等我信号，" if k.startswith("wait") else "")
            + ("现在" if m[3] == " now" else "")
            + ("先别" if m[1] else "")
            + "扔"
            + {"flash": "闪光弹", "flashbang": "闪光弹", "smoke": "烟雾弹", "grenade": "手雷"}[m[2]]
        )
    if m := re.fullmatch(
        "(?:my|our|your|their|his|her) (?:ult|ultimate|ultimate ability)(?:'s| is)? (almost |not |nearly |already )?(ready|up|charged|available|down|online)( yet| now)?",
        k,
    ):
        who = {"my": "我", "our": "我方", "your": "你", "their": "对方", "his": "他", "her": "她"}[
            k.split()[0]
        ]
        if m[2] == "not " and m[3] == "down":
            return None
        return D(
            who
            + "的大招"
            + (
                "还没好"
                if m[2] == "not " or m[3] == "down"
                else "快好了"
                if m[2] in ("almost ", "nearly ")
                else "好了"
            ),
            "ult",
        )
    if m := re.fullmatch(
        "(?:the )?spike (planted|dropped|down|defused|spotted|here|lost|retrieved|acquired|recovered|is here|is down|carrier down)",
        k,
    ):
        return D(
            "爆能器"
            + dict(
                planted="已安放",
                dropped="掉了",
                down="掉了",
                defused="已拆除",
                spotted="已发现",
                here="在这里",
                lost="掉了",
                retrieved="已捡回",
                acquired="已拿到",
                recovered="已捡回",
                **{"is here": "在这里", "is down": "掉了", "carrier down": "携带者倒了"},
            )[m[1]],
            "point",
        )
    if m := re.fullmatch(
        "(i've got|we've got|i have|i got|i've picked up|i'm planting|i'm defusing|got|grab|take|plant|planting|defuse|defusing|grabbed|dropped|i dropped|i lost|i see|pick up|i picked up|we have|watch|protect|don't plant|don't defuse) (?:the )?spike( here| now)?",
        k,
    ):
        action = m[1]
        v = {
            "plant": "安放",
            "planting": "正在安放",
            "i'm planting": "我在安放",
            "defuse": "拆除",
            "defusing": "正在拆除",
            "i'm defusing": "我在拆除",
            "grab": "拿上",
            "take": "拿上",
            "pick up": "捡起",
            "dropped": "掉了",
            "i dropped": "我丢下了",
            "i lost": "我弄丢了",
            "i see": "发现",
            "watch": "看好",
            "protect": "守住",
            "don't plant": "别安放",
            "don't defuse": "别拆除",
        }
        return D(
            {" here": "在这里", " now": "现在"}.get(m[2], "")
            + v.get(action, ("我们" if action.startswith("we") else "我") + "拿到了")
            + "爆能器",
            "point",
        )
    if m := re.fullmatch(
        "(?:i'm |i am |let's |we're |we are )?(faking|lurking|rotating|rotate|stack up|stack|push out|pushing out|push forward|rush them|rush|play slow|play for picks|take point|taking point|holding position|hold positions|hold position|holding here|watching here|spread out|stick together|regroup|fall back|block vision here|scout here|on my mark|gun here|enemy utility here|out of charges|no charges left|i need healing|heal me|need healing|need a medic|healing|need a heal|need equipment|reloading|cover me|watch my back|on my way|clear this area|one enemy left)",
        k,
    ):
        actions = {
            "faking": "佯攻",
            "lurking": "在潜伏",
            "rotating": "正在转点",
            "rotate": "转点",
            "stack up": "集中防守",
            "stack": "集中防守",
            "push out": "往外压",
            "pushing out": "正在往外压",
            "push forward": "向前推进",
            "rush them": "冲他们",
            "rush": "快冲",
            "play slow": "打慢一点",
            "play for picks": "找机会先拿人头",
            "take point": "打头阵",
            "taking point": "我来打头阵",
            "holding position": "守着这里",
            "hold positions": "守住阵地",
            "hold position": "守住阵地",
            "holding here": "守在这里",
            "watching here": "盯着这里",
            "spread out": "散开",
            "stick together": "一起行动",
            "regroup": "重新集合",
            "fall back": "撤退",
            "block vision here": "封住这里的视野",
            "scout here": "侦察这里",
            "on my mark": "听我信号",
            "gun here": "这里有枪",
            "enemy utility here": "这里有敌方道具",
            "out of charges": "技能次数用完了",
            "no charges left": "技能次数用完了",
            "i need healing": "我需要治疗",
            "heal me": "给我治疗",
            "need healing": "需要治疗",
            "need a medic": "需要医疗兵",
            "healing": "正在治疗",
            "need a heal": "需要治疗",
            "need equipment": "需要装备",
            "reloading": "在换弹",
            "cover me": "掩护我",
            "watch my back": "帮我看后面",
            "on my way": "我在路上",
            "clear this area": "清理这片区域",
            "one enemy left": "还剩一个敌人",
        }
        return (
            "我"
            if k.startswith(("i'm ", "i am "))
            else "我们"
            if k.startswith(("we ", "we're ", "let's "))
            else ""
        ) + actions[m[1]]
    return None


def chinese(k, mode, high):
    k = k.replace(" ", "")
    if mode != "moba":
        if m := re.fullmatch(
            "(我|你|他|她|队友|对面|敌人|他们|我们)?(正在|在|别|不要|先别|赶紧|快|先)?([abc]点)?(拆包|下包)(?:了)?(?:还?剩(?:下)?([0-9一二两三四五六七八九十]+)秒)?",
            k,
        ):
            (who, mod, site, what, sec) = m.groups()
            if (site or (sec and (who or mod))) and (not (mod in ["别", "不要", "先别"] and who)):
                v = "defuse" if what == "拆包" else "plant"
                n = " the bomb" + (" at " + site[0].upper() if site else "")
                subj = {
                    "我": "I",
                    "你": "You",
                    "他": "He",
                    "她": "She",
                    "敌人": "The enemy",
                    "队友": "Our teammate",
                    "对面": "They",
                    "他们": "They",
                    "我们": "We",
                }.get(who, "")
                if mod in ("正在", "在") or (who and (not mod)):
                    aux = {"我": "am", "我们": "are", "你": "are", "他们": "are", "对面": "are"}.get(
                        who, "is"
                    )
                    start = (subj + " " + aux + " " if who else "") + v.rstrip("e") + "ing"
                elif not who:
                    start = ("Don't " if mod in ("别", "不要", "先别") else "") + v
                else:
                    return None
                return (
                    D(
                        start
                        + n
                        + (
                            " first"
                            if mod == "先"
                            else " yet"
                            if mod == "先别"
                            else " now"
                            if mod in ("快", "赶紧")
                            else ""
                        )
                        + "."
                        + (
                            " "
                            + sec.translate(str.maketrans("一二两三四五六七八九十", "1223456789X")).replace(
                                "X", "10"
                            )
                            + " seconds left!"
                            if sec and (sec.isdigit() or len(sec) == 1)
                            else ""
                        ),
                        "time",
                    )
                    if not sec or sec.isdigit() or len(sec) == 1
                    else None
                )
        if m := re.fullmatch(
            "我(?:在)?(打药|换弹)(?:的时候|时)?(?:帮我|请)?(架住|守住|看住)(楼梯|门口|左边|右边|后面|[abc]点|窗口)",
            k,
        ):
            p = {
                "楼梯": "the stairs",
                "门口": "the doorway",
                "左边": "the left",
                "右边": "the right",
                "后面": "our backs",
                "窗口": "the window",
            }.get(m[3], m[3][0].upper() + " site")
            return D("Cover " + p + " while I " + ("heal." if m[1] == "打药" else "reload."))
        if m := re.fullmatch("(我|你|他|她|我们|他们)没甲别让(我|你|他|她|我们|他们)先冲点", k):
            if m[1] == m[2]:
                (a, b) = {
                    "我": ("I", "me"),
                    "他": ("He", "him"),
                    "她": ("She", "her"),
                    "他们": ("They", "them"),
                    "我们": ("We", "us"),
                    "你": ("You", "you"),
                }[m[1]]
                return D(
                    a
                    + (" has" if a in ("He", "She") else " have")
                    + " no armor. Don't make "
                    + b
                    + " rush the site first."
                )
    if m := re.fullmatch("(?:我有大招)?等我开团再(上|冲|进场|打)", k):
        return D(
            ("My ultimate is ready. " if k.startswith("我有") else "")
            + "Wait for me to engage before you go in."
        )
    if m := re.fullmatch("([0-9一二两三四五六七八九十]+)秒后再开团我的大招还没好", k):
        if m[1].isdigit() or len(m[1]) == 1:
            return D(
                "Engage in "
                + m[1].translate(str.maketrans("一二两三四五六七八九十", "1223456789X")).replace("X", "10")
                + " seconds. My ultimate isn't ready yet."
            )
    return None


class Pilot:
    def __init__(self, mode="general", stage=3):
        assert mode in ("general", "auto", "fps", "moba") and stage in (1, 2, 3)
        self.mode = mode
        self.stage = stage
        self.last = None
        self.plan = Decision()

    def decide(self, r, now):
        text = r.text
        mode = self.mode
        en = r.source_lang == "en"
        prev = ""
        if self.stage >= 3 and self.last:
            (t, s, a) = self.last
            if s == r.source_lang and 0 <= now - t < 2.35:
                prev = a
        self.last = None
        if mode == "general" or QUOTE.search(text) or ORD.search(text) or (len(text) > 145):
            return Decision()
        k = key(text)
        high = bool(HIGH.search(k))
        if en and prev:
            d = cross(k, prev)
            if d:
                return d
        if mode == "auto" and (not high):
            return Decision()
        if mode == "fps" and k in ("going see", "going sea", "going be", "going bee") and (self.stage >= 2):
            return D("去" + place(k.split()[1], True), "point", "asr")
        if (
            mode == "fps"
            and re.fullmatch("(?:let's |we should )wash (?:[abc]|mid)( now)?", k)
            and (self.stage >= 2)
        ):
            return D(
                ("现在" if k.endswith(" now") else "")
                + "一起快冲"
                + place(k.removesuffix(" now").split()[-1]),
                "point",
                "asr",
            )
        if not en and re.search("倒地|没倒|拉我|打药|架住|绕后|奶妈|开团|拆包|下包", k):
            if not re.search(
                "手雷|敌人|交火|复活|队友|[abc]点|护甲|没甲|残血|枪声|救我|换弹|大招|包点|冲点|坦克|集火|狙击|安全区|技能|掩体|封烟|(?:打药.*(?:守住|架住)(?:楼梯|门口|窗口))|没倒.*(?:楼梯|掩体|墙|车库).*打药|(?:左|右)边绕后(?:了| |$)|(?:拆包|下包) *还?剩(?:下)?[0-9一二三四五六七八九十]+秒",
                k,
            ):
                return Decision()
        if en and re.search(
            "\\b(?:film|painting|sleep|task|work|exam|bike|packaging|tablets?|traffic|graph|charts?|rates?|water|electricity|shipping|data|assets?|account|files?|keys?|directions?|english|picture|wallpaper|website|cameras?)\\b",
            k,
        ):
            return Decision()
        if (
            en
            and (not high)
            and re.fullmatch(
                "(?:let's |we're |i'm |we are |i am )?(?:go first|lead the way|regroup|stick together|spread out|on my way|on my mark|fall back|cover me)",
                k,
            )
        ):
            return Decision()
        if mode == "moba" and re.search(
            "架住|打药|下包|拆包|扔雷|绕后|封烟|冲点|\\b(?:ammo|spike|peek|reload|gun|smoke|grenades?|sniper)\\b",
            k,
        ):
            return Decision()
        if not en:
            d = chinese(k, mode, high)
            if d:
                return d
            s = text
            if high or re.search(
                "扔雷|(?:左|右)边绕后(?:了|，|。|,|$)|架住楼梯|没倒.*(?:楼梯|掩体|墙|车库).*打药|封烟|复活点|大招.*波|奶妈.*坦克",
                k,
            ):
                pairs = {
                    "封烟": "投掷烟雾弹",
                    "扔雷": "投掷手榴弹",
                    "大招": "终极技能",
                    "开团": "发起团战",
                    "集火": "集中火力攻击",
                    "绕后": "绕到敌人背后",
                    "架住": "守住",
                    "没甲": "没有护甲",
                    "残血": "生命值很低",
                    "奶妈": "治疗师",
                    "复活点": "重生地点",
                    "拉我": "救我",
                    "打药": "使用治疗物品",
                    "没倒地": "没有被击倒",
                    "没倒": "没有被击倒",
                    "倒地了": "被击倒了",
                }
                s = re.sub("|".join(pairs), lambda m: pairs[m[0]], s)
            return Decision("terms", source=s) if s != text else Decision()
        fix = self.stage >= 2
        corrected = k
        if fix and (
            high
            or re.search(
                "^(?:my|your|our|their|his|her) (?:alt|u lt|ult|ultra)(?:'s| is) (?:not |almost |nearly )?(?:ready|charged|up|available)",
                k,
            )
        ):
            corrected = re.sub(
                "\\b(?:(?:new lt|u lt|u l t|a lt|alt)\\b(?= ours doesn't|$)|(?:alt|ultra)\\b(?=(?:'s| is) (?:not |almost |nearly )?(?:ready|charged|available|up)))",
                "ult",
                k,
            )
            if not re.search("\\b(?:my|your|our|their|his|her|has|have|an|a|save|use|medic|healer)\\b", k):
                corrected = k
        if mode != "moba":
            result = tactical(corrected, fix)
            if result:
                if isinstance(result, str):
                    result = D(result)
                if corrected != k or (fix and (not tactical(k, False))):
                    return D(result.direct, result.anchor, "asr")
                return result
        a = (
            "sound"
            if "footstep" in k
            else "ult"
            if re.search("\\bult\\b", corrected)
            else "hp"
            if re.search("\\d+ hp\\b", k)
            else "time"
            if re.search("\\d+ seconds?\\b", k) and high
            else "count"
            if re.search("\\benem(?:y|ies)\\b", k)
            else ""
        )
        s = text
        if corrected != k:
            s = corrected
        if (
            high
            or a
            or re.search(
                "\\b(?:peek.*reload|reload.*peek|reload behind|pushing from the (?:east|west|north|south)|disarm (?:both|the) charges)\\b",
                k,
            )
        ):
            for rx, to in [
                ("\\bults?\\b", "ultimate ability"),
                ("\\bdisarm (both|the) charges\\b", "disarm \\1 explosive bombs"),
                ("\\bholding back\\b", "staying in place"),
                ("\\bpeek\\b", "expose yourself"),
                ("\\breload\\b(?! (?:my|your|his|her|their|the|our) )", "reload the gun"),
                ("\\bpushing from\\b", "attacking from"),
                ("\\brespawn\\b", "come back to life"),
                ("\\bmedic\\b", "medic"),
                ("\\bflank them\\b", "attack them from the side"),
            ]:
                s = re.sub(rx, to, s, flags=re.I)
        return Decision(
            "asr" if corrected != k else "terms" if s != text else "", source=s if s != text else "", anchor=a
        )

    def call(self, r, translate, now=None):
        now = time.monotonic() if now is None else now
        d = self.plan = self.decide(r, now)
        out = d.direct or translate(d.source or r.text)
        if d.source and "ultimate ability" in d.source:
            out = re.sub("终极的?能力|终极技能", "大招", out)
        if d.anchor and out:
            self.last = (now, r.source_lang, d.anchor)
        return out
