"""Attach one representative Chinese gloss to each vocab entry.

Usage:
  python scripts/build_zh.py
  python scripts/build_zh.py --dict output/ecdict.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Textbook senses that a general dictionary often misses or ranks poorly.
OVERRIDES = {
    "pe": "体育课",
    "p.e.": "体育课",
    "merry": "愉快的",
    "cent": "美分",
    "heal": "治愈",
    "blood": "血液",
    "bay": "海湾",
    "t-shirt": "T恤",
    "cell phone": "手机",
    "cellphone": "手机",
    "living room": "客厅",
    "father-in-law": "岳父或公公",
    "downtown": "市中心",
    "café": "咖啡馆",
    "cafe": "咖啡馆",
    "carsick": "晕车的",
    "werewolf": "狼人",
    "angel": "天使",
    "ease": "减轻",
    "lips": "嘴唇",
    "pain": "疼痛",
    "sick": "生病的",
    "back": "背部",
    "brain": "大脑",
    "cheek": "脸颊",
    "fat": "胖的",
    "fit": "健康的",
    "heart": "心脏",
    "ill": "生病的",
    "knee": "膝盖",
    "nail": "指甲",
    "shoulder": "肩膀",
    "toe": "脚趾",
    "well": "健康的",
    "coach": "教练",
    "final": "最后的",
    "net": "球网",
    "pool": "泳池",
    "prize": "奖品",
    "race": "赛跑",
    "sled": "雪橇",
    "swing": "秋千",
    "touch": "触摸",
    "field": "场地",
    "goal": "得分",
    "player": "运动员",
    "puzzle": "拼图",
    "hall": "走廊",
    "sink": "水槽",
    "tile": "瓷砖",
    "cleaner": "清洁剂",
    "curtain": "窗帘",
    "live": "居住",
    "seat": "座位",
    "gallery": "画廊",
    "gate": "大门",
    "chop": "切碎",
    "have": "吃喝",
    "marshmallow": "棉花糖",
    "mushroom": "蘑菇",
    "cook": "做饭",
    "full": "饱的",
    "grapefruit": "葡萄柚",
    "hamburger": "汉堡包",
    "around": "四处",
    "card": "银行卡",
    "chain": "连锁店",
    "dress": "连衣裙",
    "mall": "商场",
    "return": "退还",
    "ring": "戒指",
    "tie": "领带",
    "album": "专辑",
    "band": "乐队",
    "channel": "频道",
    "instrument": "乐器",
    "pop": "流行音乐",
    "rap": "说唱",
    "record": "录制",
    "stage": "舞台",
    "cinema": "电影",
    "film": "电影",
    "present": "上演",
    "soul": "灵魂乐",
    "dirt": "灰尘",
    "plane": "飞机",
    "terminal": "航站楼",
    "transit": "公共交通",
    "chili": "辣椒",
    "smell": "闻",
    "taste": "品尝",
    "cream": "奶油",
    "drink": "喝",
    "lime": "青柠",
    "straw": "吸管",
    "takeout": "外卖",
    "blind": "失明的",
    "fitness": "健康",
    "tablet": "药片",
    "cast": "石膏",
    "operation": "手术",
    "recover": "康复",
    "weight": "体重",
    "industry": "产业",
    "stamp": "邮票",
    "marker": "记号笔",
    "junior": "年幼的",
    "line": "线条",
    "tape": "胶带",
    "scary": "吓人的",
    "talent": "天赋",
    "calm": "平静的",
    "feeling": "感觉",
    "couple": "夫妻",
    "engagement": "订婚",
    "gown": "礼服",
    "annual": "每年的",
    "gender": "性别",
    "click": "点击",
    "current": "当前的",
    "laptop": "笔记本电脑",
    "plug": "插头",
    "printer": "打印机",
    "speaker": "扬声器",
    "access": "访问",
    "link": "连接",
    "load": "加载",
    "memory": "内存",
    "screen": "屏幕",
    "automatic": "自动的",
    "disk": "磁盘",
    "function": "功能",
    "volume": "音量",
    "celebrity": "名人",
    "download": "下载",
    "episode": "一集",
    "passage": "段落",
    "performance": "表演",
    "poetry": "诗歌",
    "publish": "出版",
    "release": "发布",
    "rhythm": "节奏",
    "scene": "场景",
    "series": "系列",
    "shot": "镜头",
    "statue": "雕像",
    "commercial": "广告",
    "conduct": "指挥",
    "plot": "情节",
    "pay": "付款",
    "pound": "英镑",
    "save": "节省",
    "spend": "花费",
    "account": "账户",
    "award": "授予",
    "balance": "余额",
    "charge": "收费",
    "deposit": "存入",
    "fair": "车费",
    "facility": "设施",
    "fountain": "喷泉",
    "heat": "暖气",
    "yard": "院子",
    "column": "柱子",
    "concrete": "混凝土",
    "condo": "公寓",
    "counter": "柜台",
    "cell": "细胞",
    "surgery": "手术",
    "depression": "抑郁",
    "disorder": "失调",
    "faint": "晕倒",
    "infection": "感染",
    "joint": "关节",
    "medical": "医学的",
    "starve": "挨饿",
    "survive": "幸存",
    "sweat": "出汗",
    "content": "满足的",
    "judge": "判断",
    "patient": "耐心的",
    "creepy": "令人毛骨悚然的",
    "appearance": "外貌",
    "creature": "生物",
    "extinct": "灭绝的",
    "breed": "繁殖",
    "bloom": "开花",
    "galaxy": "星系",
    "flow": "流动",
    "forecast": "预报",
    "global": "全球的",
    "crash": "撞车",
    "cycle": "骑自行车",
    "eastern": "东方的",
    "entry": "入口",
    "rail": "铁路",
    "reserve": "预订",
    "cruise": "乘船游览",
    "jet": "喷气式飞机",
    "lane": "车道",
    "launch": "发射",
    "southern": "南方的",
    "western": "西方的",
    "apply": "申请",
    "hire": "雇用",
    "import": "进口",
    "issue": "议题",
    "manufacture": "制造",
    "minister": "牧师",
    "officer": "官员",
    "retire": "退休",
    "specialist": "专家",
    "employee": "雇员",
    "promote": "推广",
    "spare": "备用的",
    "survey": "调查",
    "captain": "上尉",
    "tank": "坦克",
    "charity": "慈善机构",
    "independent": "独立的",
    "marine": "海军陆战队员",
    "apply": "申请",
    "council": "委员会",
    "armed": "武装的",
    "commit": "犯（罪）",
    "hold": "扣押",
    "shock": "震惊",
    "suspect": "怀疑",
    "compass": "圆规",
    "divide": "除",
    "division": "除法",
    "dozen": "十二个",
    "equation": "方程",
    "even": "偶数的",
    "formula": "公式",
    "multiply": "乘",
    "degree": "学位",
    "direction": "说明",
    "mark": "分数",
    "master": "掌握",
    "draft": "草稿",
    "midterm": "期中考试",
    "minor": "次要的",
    "progressive": "先进的",
    "negative": "负面的",
    "positive": "正面的",
    "appeal": "吸引",
    "sensible": "明智的",
    "thoughtful": "体贴的",
    "among": "在……之中",
    "gym": "体育馆",
    "vocabulary": "词汇",
    "marry": "结婚",
    "firefighter": "消防员",
    "website": "网站",
    "bagel": "百吉饼",
    "cardigan": "开襟毛衣",
    "stepbrother": "继兄弟",
    "feature": "特征",
    "condo": "公寓",
    "starve": "挨饿",
    "stressed": "紧张的",
    "stressful": "令人紧张的",
    "embarrassed": "尴尬的",
    "disappoint": "使失望",
    "engine": "发动机",
    "skate": "冰鞋",
    "climbing": "攀登",
    "running": "跑步",
    "sailing": "帆船运动",
    "soccer": "足球",
    "cart": "购物车",
    "pick": "挑选",
    "upstairs": "楼上",
    "jeans": "牛仔裤",
    "cotton": "棉布",
    "purse": "手提包",
    "backpack": "背包",
    "boot": "靴子",
    "blouse": "女衬衫",
    "butter": "黄油",
    "stove": "炉灶",
    "orange": "橙子",
    "salad": "沙拉",
    "cheese": "奶酪",
    "recording": "录音",
    "dresser": "五斗柜",
    "cupboard": "橱柜",
    "both": "两者",
    "wonderful": "精彩的",
    "find": "找到",
    "stay": "停留",
    "toward": "朝向",
    "lost": "迷路的",
    "bow": "鞠躬",
    "parking": "停车场",
    "studio": "单间公寓",
    "file": "文件",
    "online": "在线",
    "energy": "能量",
    "information": "信息",
    "innovation": "创新",
    "digital": "数字的",
    "data": "数据",
    "equipment": "设备",
    "procedure": "步骤",
    "virtual": "虚拟的",
    "audience": "观众",
    "capture": "吸引",
    "publicity": "宣传",
    "tone": "语气",
    "locate": "位于",
    "household": "家庭",
    "fence": "篱笆",
    "stream": "小溪",
    "recycle": "回收",
    "wave": "波浪",
    "border": "边界",
    "route": "路线",
    "strike": "罢工",
    "attention": "立正",
    "domestic": "国内的",
    "citizen": "公民",
    "guilty": "有罪的",
    "evidence": "证据",
    "potential": "潜在的",
    "risk": "风险",
    "fear": "恐惧",
    "fraction": "分数",
    "graph": "图表",
    "minus": "减号",
    "plus": "加号",
    "elementary": "初级的",
    "focus": "专注",
    "lecturer": "讲师",
    "academic": "学术的",
    "charm": "魅力",
    "appreciate": "感激",
    "aware": "意识到的",
    "awkward": "尴尬的",
    "full-time": "全职的",
    "producer": "制片人",
    "promotion": "晋升",
    "priest": "神父",
    "yogurt": "酸奶",
    "lettuce": "生菜",
    "plate": "盘子",
    "jelly": "果酱",
    "professional": "专业人士",
    "senior": "资深的",
    "junior": "低年级的",
    "rank": "排名",
    "lecture": "讲座",
    "eraser": "橡皮",
    "kindergarten": "幼儿园",
    "congratulations": "祝贺",
    "fool": "傻瓜",
    "boring": "无聊的",
    "excitement": "兴奋",
    "realize": "意识到",
    "wish": "希望",
    "party": "聚会",
    "companion": "同伴",
    "extraordinary": "非凡的",
    "hug": "拥抱",
    "newborn": "新生儿",
    "reveal": "揭示",
    "twin": "双胞胎",
    "comment": "评论",
    "list": "列表",
    "repeat": "重复",
    "sure": "确信的",
    "show": "展示",
    "context": "语境",
    "director": "导演",
    "benefit": "好处",
    "trade": "交易",
    "agency": "机构",
    "career": "职业",
    "away": "不在",
    "suitcase": "行李箱",
    "user": "用户",
    "off": "关闭",
    "storage": "存储",
    "item": "物品",
    "amuse": "逗乐",
    "craft": "手工艺",
    "horror": "恐怖片",
    "bill": "账单",
    "earn": "赚",
    "cost": "费用",
    "faucet": "水龙头",
    "ladder": "梯子",
    "palace": "宫殿",
    "ruin": "毁坏",
    "hammer": "锤子",
    "ankle": "脚踝",
    "chest": "胸部",
    "skull": "颅骨",
    "throat": "喉咙",
    "wound": "伤口",
    "buttock": "臀部",
    "internal": "内部的",
    "eager": "渴望的",
    "faith": "信念",
    "frank": "坦率的",
    "offence": "冒犯",
    "costume": "服装",
    "gloomy": "阴沉的",
    "haunted": "闹鬼的",
    "worship": "崇拜",
    "beast": "野兽",
    "false": "虚假的",
    "image": "图像",
    "unicorn": "独角兽",
    "turtle": "乌龟",
    "worm": "蠕虫",
    "oxygen": "氧气",
    "impact": "影响",
    "adapt": "适应",
    "ahead": "在前面",
    "aircraft": "飞机",
    "steer": "转向",
    "argue": "争论",
    "chief": "主管",
    "make": "制作",
    "cracker": "薄脆饼干",
    "link": "连接",
    "device": "设备",
    "code": "代码",
    "search": "搜索",
    "chat": "聊天",
    "display": "显示",
    "load": "加载",
    "virtual": "虚拟的",
    "save": "节省",
    "spend": "花费",
    "content": "满意的",
    "steady": "镇定的",
    "desire": "渴望",
    "truly": "真正地",
    "creed": "信条",
    "zookeeper": "动物园管理员",
    "justice": "司法",
    "hold": "扣押",
    "command": "命令",
    "concern": "担忧",
    "extreme": "极端的",
    "officer": "官员",
    "vehicle": "车辆",
    "union": "联盟",
    "term": "术语",
    "minor": "次要的",
    "progressive": "先进的",
    "appeal": "吸引",
    "sensible": "明智的",
    "thoughtful": "体贴的",
}

POS_RE = re.compile(
    r"^(?:n|v|vt|vi|a|ad|adv|adj|prep|conj|pron|art|num|int|aux|pl|abbr)\.\s*",
    re.I,
)
DOMAIN_RE = re.compile(r"^\[[^\]]+\]\s*")
LOOKUP_ALIASES = {
    "t-shirt": ["t-shirt", "t shirt", "tee shirt"],
    "cell phone": ["cell phone", "cellphone", "cellular phone"],
    "father-in-law": ["father-in-law", "father in law"],
    "full-time": ["full-time", "full time"],
    "guest house": ["guest house", "guesthouse"],
    "parking lot": ["parking lot"],
    "comic book": ["comic book"],
    "living room": ["living room"],
}


def load_ecdict(path: Path) -> dict[str, str]:
    table: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            word = (row.get("word") or "").strip().lower()
            trans = (row.get("translation") or "").strip()
            if word and trans and word not in table:
                table[word] = trans
    return table


def lookup(table: dict[str, str], word: str) -> str:
    key = word.strip().lower()
    for cand in LOOKUP_ALIASES.get(key, [key]):
        if cand in table:
            return table[cand]
    compact = key.replace("-", " ").replace("  ", " ")
    if compact in table:
        return table[compact]
    nospace = compact.replace(" ", "")
    if nospace in table:
        return table[nospace]
    return ""


def sense_lines(translation: str) -> list[str]:
    text = (translation or "").replace("\\n", "\n")
    lines = []
    for raw in re.split(r"[\n\r]+", text):
        line = raw.strip()
        if not line:
            continue
        line = DOMAIN_RE.sub("", line).strip()
        if not line:
            continue
        lines.append(line)
    return lines or [text.strip()]


def first_gloss(line: str) -> str:
    text = DOMAIN_RE.sub("", line).strip()
    text = POS_RE.sub("", text).strip()
    text = text.replace("；", ",").replace(";", ",")
    piece = text.split(",")[0].strip(" .;，。")
    piece = re.sub(r"（[^）]*）", "", piece)
    piece = re.sub(r"\([^)]*\)", "", piece)
    piece = re.sub(r"<[^>]*>", "", piece)
    piece = piece.replace("+", "")
    piece = re.sub(r"\s+", "", piece)
    return piece


def prefer_pos(description: str) -> str:
    desc = (description or "").strip().lower()
    if desc.startswith(("to ", "is to ")) or " is to " in desc[:28]:
        return "v"
    if desc.startswith(("a ", "an ", "the ")) and " is " in desc[:48]:
        return "n"
    if desc.startswith("means "):
        return "a"
    if desc.startswith(
        (
            "when someone is ",
            "when something is ",
            "if someone is ",
            "if something is ",
            "someone who is ",
        )
    ):
        return "a"
    return ""


def pick_zh(word: str, description: str, translation: str) -> str:
    key = word.strip().lower()
    if key in OVERRIDES:
        return OVERRIDES[key]
    lines = sense_lines(translation)
    want = prefer_pos(description)
    chosen = lines[0] if lines else ""
    if want:
        for line in lines:
            low = line.lower()
            if want == "v" and re.match(r"^(?:v|vt|vi)\.", low):
                chosen = line
                break
            if want == "n" and low.startswith("n."):
                chosen = line
                break
            if want == "a" and re.match(r"^(?:a|adj|ad)\.", low):
                chosen = line
                break
    gloss = first_gloss(chosen)
    return gloss


def zh_audio_rel(word_id: str) -> str:
    return f"./zh/{word_id}.mp3"


def merge_book(book: int, table: dict[str, str], series: str = "2000") -> dict:
    if series == "4000":
        assets = ROOT / "books" / "eew4000" / f"book{book}" / "assets"
    else:
        assets = ROOT / "books" / f"book{book}" / "assets"
    vocab_path = assets / "vocab.json"
    data = json.loads(vocab_path.read_text(encoding="utf-8"))
    missing = []
    sidecar = {"book": book, "words": []}
    for item in data.get("words") or []:
        word = item.get("word") or ""
        trans = lookup(table, word)
        zh = pick_zh(word, item.get("description") or "", trans) if (trans or word.lower() in OVERRIDES) else ""
        if not zh:
            missing.append(word)
        item["zh"] = zh
        item["zhAudio"] = zh_audio_rel(item["id"])
        sidecar["words"].append({"id": item["id"], "word": word, "zh": zh, "zhAudio": item["zhAudio"]})
    data["withZh"] = sum(1 for w in data["words"] if w.get("zh"))
    vocab_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (assets / "vocab_zh.json").write_text(json.dumps(sidecar, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"book": book, "count": len(data["words"]), "withZh": data["withZh"], "missing": missing}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dict", type=Path, default=ROOT / "output" / "ecdict.csv")
    ap.add_argument("--series", default="2000", choices=["2000", "4000"])
    args = ap.parse_args()
    if not args.dict.exists():
        raise SystemExit(f"missing dictionary: {args.dict}")
    table = load_ecdict(args.dict)
    series = getattr(args, "series", "2000")
    books = (1, 2, 3, 4, 5, 6) if series == "4000" else (1, 2, 3, 4)
    for n in books:
        info = merge_book(n, table, series)
        label = f"4000 book{n}" if series == "4000" else f"book{n}"
        print(f"{label}: {info['withZh']}/{info['count']} with Chinese, missing={len(info['missing'])}")
        if info["missing"]:
            print("  ", ", ".join(info["missing"][:20]))


if __name__ == "__main__":
    main()
