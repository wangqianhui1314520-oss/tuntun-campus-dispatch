"""由 Tuntun-SAIG11/language.py 与智能匹配终版/engine.py 合并的离线草稿解析器。

仅输出菜单/事项、虚构公共交接点、时间、积分等结构化字段，不回传原文。
不调用外部模型，不读取账号或宿舍信息，不表示任何形式的主人授权。
"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone

SHANGHAI = timezone(timedelta(hours=8))

# #15 虚构校园，坐标单位是米；补充 #11 的公共交接点和豚豚 Plus 场景。
MAP = {
    "一食堂": (0, 0), "图书馆": (300, 150), "菜鸟驿站": (600, 0),
    "三号宿舍": (300, -300), "二食堂": (750, 300), "教学楼": (150, 450),
    "打印店": (375, 225), "操场": (-300, 225), "校门": (900, -225),
    "一号宿舍": (0, -375), "二号宿舍": (150, -375), "超市": (525, -300),
    "图书馆东门": (340, 150), "图书馆西门": (260, 150), "实验楼大厅": (590, 245),
    "体育馆南门": (-60, 300), "体育馆": (-60, 320), "校园书店": (250, 220),
    "教学楼南门": (150, 405), "大学生活动中心": (270, 390), "创客中心": (500, 410),
    "文科楼": (320, 450), "理工楼": (650, 375), "艺术中心": (110, 360),
    "校友中心": (760, 100), "咖啡店": (435, 215), "奶茶店": (85, 90),
    "校医院": (640, 295), "南区餐厅": (465, -175), "北区餐厅": (370, 480),
    "三食堂": (-170, 250), "校东门": (955, -240), "校西门": (-310, 15),
    "校南门": (335, -475), "校北门": (220, 590), "文艺楼": (100, 360),
    "星桥楼": (415, 310), "海贝楼": (305, -210), "松果楼": (430, 160),
    "青藤楼": (-20, 205), "浪花楼": (615, -200), "麦穗楼": (155, -200),
    "木棉楼": (740, -115), "向阳楼": (455, -320), "清风楼": (125, 45),
    "白帆楼": (830, 270),
}
_ALIASES = {
    "菜鸟": "菜鸟驿站", "驿站": "菜鸟驿站", "快递站": "菜鸟驿站",
    "快递驿站": "菜鸟驿站", "快递柜": "菜鸟驿站", "校园超市": "超市",
    "便利店": "超市", "文印中心": "打印店", "复印店": "打印店",
    "田径场": "操场", "书店": "校园书店", "实验楼": "实验楼大厅",
    "学校门口": "校门", "校门口": "校门", "食堂": "一食堂",
}
for _n, _cn in enumerate("一二三四五六七八九十", 1):
    _lobby = f"{_n}号楼" + ("大堂" if _n == 3 else "门口")
    MAP[_lobby] = ((_n-1) % 5 * 150, -300 - ((_n-1)//5)*80)
    for _tag in (_cn, str(_n)):
        for _suffix in ("号楼", "栋", "幢", "号宿舍楼"):
            for _gate in ("", "大堂", "大厅", "门口", "正门", "楼下"):
                _ALIASES[_tag + _suffix + _gate] = _lobby
        _dorm = f"{_cn}号宿舍" if _n <= 3 else _lobby
        _ALIASES.update({_tag + s: _dorm for s in ("号宿舍", "宿", "舍")})
        if _n <= 3:
            _ALIASES.update({f"{x}{_tag}食堂": _cn + "食堂" for x in ("第", "")})
for _gate in "东西南北":
    _ALIASES[_gate+"门"] = "校"+_gate+"门"
    _ALIASES["学校"+_gate+"门"] = "校"+_gate+"门"
_ALIASES.update({p:p for p in MAP})
_PLACE = re.compile("|".join(map(re.escape, sorted(_ALIASES, key=len, reverse=True))))

MENU = [
    "照烧鸡腿饭", "鸡腿饭", "牛肉面", "热干面", "黄焖鸡", "黄焖鸡米饭", "黄焖鸡饭",
    "番茄炒蛋", "番茄炒蛋饭", "番茄炒蛋盖饭", "三鲜豆皮", "牛肉饭", "鸡排饭",
    "鱼香肉丝饭", "青椒肉丝饭", "宫保鸡丁饭", "鸡蛋炒饭", "蛋炒饭", "麻辣烫",
    "红烧牛肉面", "牛肉粉", "酸辣粉", "炸酱面", "蛋包饭", "盖浇饭", "盖饭",
    "米饭", "炒饭", "炒面", "馄饨", "饺子", "包子", "拉面", "煎饼", "汉堡",
    "奶茶", "咖啡", "拿铁", "美式", "豆浆", "面包", "热可可", "矿泉水",
    "午饭", "早饭", "晚饭", "午餐", "早餐", "晚餐", "外卖", "餐食", "面条", "可乐",
    "柠檬茶", "水果", "香蕉", "苹果", "酸奶", "牛奶", "豆奶", "汉堡包", "蛋糕",
    "牛肉拌面", "鸡丝凉面", "米线", "豆腐脑", "凉皮", "肉夹馍", "鸡肉卷",
]
_TASTE = re.compile(r"不要辣椒?|不加辣|不吃辣|不辣|微辣|少辣|中辣|加辣|少油|少盐|"
                    r"(?:不要|不加|去)(?:香菜|葱花?|洋葱|蒜)|加饭")
_DISH = re.compile("|".join(sorted(MENU, key=len, reverse=True)))
_DIG = "0-9零〇一二两三四五六七八九十百"
_N = rf"[{_DIG}]+"
_MAP = str.maketrans("零〇一二两三四五六七八九", "001223456789")
_BUILDING = r"(?:号楼|栋|幢)"
_TIME = re.compile(
    rf"(凌晨|清晨|早上|上午|中午|下午|傍晚|晚上|晚间|早|晚)?({_N})"
    rf"(?::({_N})分?|[点时](?:(半|一刻|三刻)|({_N})(?![{_DIG}]|号|栋|幢|份|碗|盒|积分)分?)?)"
)
_FEE = re.compile(
    rf"(?<![{_DIG}.+\-负减])({_N})(?:积分|分(?!钟|钱|熟|之))"
    rf"|(?:跑腿费|跑腿|小费|愿付|愿意付|酬谢|酬金|报酬|积分)[:是给]?({_N})(?=$|[,。!?，、；;])"
)
_CASH = re.compile(rf"现金|人民币|[¥￥$]|{_N}(?:元|块|角|毛|分钱)")
_CHANGE = re.compile(r"改成|改为|改到|换成|换到")
_RELATIVE = re.compile(
    rf"(?<![{_DIG}.负\-])(?:({_N})个?半小时|({_N})个?小时(?:({_N})分钟?)?|"
    rf"半个?(?:小时|钟头)|一刻钟|({_N})分(?:钟|(?=[以之]?内|后)))(?:[以之]?内|之后|后)?"
)
_CATEGORIES = [
    ("打印", r"打印(?!店)|复印(?!店)|印资料"),
    ("取件", r"快递(?!站|柜|驿站)|取件|拿件|送件|包裹|代领"),
    ("借物", r"借|求[个把支]"),
    ("带饭", r"带餐|饭|餐|奶茶|外卖|带.*吃"),
]


def kind_of(title):
    for key, pattern in _CATEGORIES:
        if re.search(pattern, title):
            return key
    return "带饭" if _DISH.search(title) else "其他"


def canonical(where):
    return _ALIASES.get(where.strip()) if isinstance(where, str) else None


def _num(s):
    # “两三份”“五六积分”是模糊数量，不是 23 份或 56 积分。
    if len(s) > 1 and not s.isascii() and "十" not in s and not s.startswith(("零", "〇")):
        return None
    s = s.translate(_MAP)
    if re.fullmatch("[0-9]{1,3}", s):
        return int(s)
    tens = re.fullmatch("([1-9]?)十([1-9]?)", s)
    if tens:
        return int(tens[1] or 1) * 10 + int(tens[2] or 0)
    return None


def _single(values, empty=""):
    options = set(values)
    return next(iter(options)) if len(options) == 1 else empty


def _food(s):
    dish = _single(_DISH.findall(s))
    if not dish or re.search(rf"(?:不要|不吃|别买|别带|不想吃)(?:(?:{_N})?[份碗盒杯瓶])?{dish}|{dish}不要了", s):
        return ""
    if re.search(rf"(?:[.+\-负约~至]|{_N}到){_N}[份碗盒杯瓶]|半[份碗盒杯瓶]|[×*](?![{_DIG}])|[xX][+\-负]|[×xX*]{_N}(?:\.|到|至|~|-)[{_DIG}]", s):
        return ""
    counts = re.findall(rf"({_N})[份碗盒杯瓶]|[×xX*]({_N})", s)
    qty = _single((_num(a or b) for a, b in counts), None) if counts else 1
    if not qty or qty > 99:
        return ""
    s = re.sub(r"(?:不要|不用|不想|别)加饭", "", s)
    tastes = "、".join(dict.fromkeys(_TASTE.findall(s)))
    item = f"{dish} × {qty}" + (f"（{tastes}）" if tastes else "")
    return item if len(item) <= 40 else ""


def _deadline(s):
    times, explicit = [], []
    for m in _TIME.finditer(s):
        period, hour, colon, fraction, minute = m.groups()
        h = _num(hour)
        mm = {"半": 30, "一刻": 15, "三刻": 45}.get(fraction, _num(colon or minute or "0"))
        before, after = s[:m.start()], s[m.end():]
        if h is None or mm is None or h > 23 or mm > 59 or len(colon or "") > 2:
            return ""
        if before.endswith(("-", "负", ".")) or re.match(r"[:.]\d|秒", after):
            return ""
        if (period in ("下午", "傍晚", "晚上", "晚间", "晚") and 1 <= h <= 11) or (period == "中午" and 1 <= h <= 2):
            h += 12
        if period == "凌晨" and h == 12:
            h = 0
        t = f"{h:02d}:{mm:02d}"
        if re.match(r"(?:可以?|能)?(?:取餐?|出餐|拿餐)|做好", after) or before.endswith(("可取", "出餐", "取餐时间", "现在", "现在是", "当前时间")):
            continue
        times.append(t)
        if re.match("[以之]?前|送到|送达", after) or before.endswith(("最晚", "最迟", "截止", "不晚于")):
            explicit.append(t)
    if len(set(times)) > 1 and re.search(r"或|还是|或者", s):
        return ""
    return _single(explicit or times)


_SOURCE = re.compile(r"(?:从|在|(?<!送)(?<!带)去|起点:?|途经)$")
_DEST = re.compile(r"(?:送到|送至|送往|送来|送回|送去|带去|带到|带回|拿到|拿回|到|至|给|终点:?|→|->)$")
_SHOPS = {"一食堂", "二食堂", "三食堂", "南区餐厅", "北区餐厅", "菜鸟驿站",
          "打印店", "奶茶店", "咖啡店", "超市", "校园书店"}


def _places(s):
    """仅取公开点位。拒绝把 13 号楼误判为 3 号楼。"""
    starts, ends, other = [], [], []
    for m in _PLACE.finditer(s):
        before, after = s[:m.start()], s[m.end():]
        if m[0][0] in "0123456789零〇一二两三四五六七八九十百" and re.search(rf"[{_DIG}]$", before):
            continue
        p = _ALIASES[m[0]]
        if (before.endswith("去") and (starts or other)
                or _DEST.search(before) and not re.match(r"(?:去|帮我)?(?:买|取|拿|打包|点单|带一)", after)):
            ends.append(p)
        elif _SOURCE.search(before) or re.match(r"(?:买|取|拿|打包|点单|带一)", after):
            starts.append(p)
        else:
            other.append(p)
    if len(set(other)) > 1 and re.search("或|还是", s):
        return "", ""
    for p in other:
        if not starts and (ends or len(other) > 1 or p in _SHOPS):
            starts.append(p)
        else:
            ends.append(p)
    return _single(starts), _single(ends)


def _item(s):
    food = _food(s)
    if food or _DISH.search(s):
        return food
    kind = kind_of(s)
    if kind == "带饭":
        return _food(re.sub("饭|餐", "餐食", s, count=1))
    if kind == "取件":
        if "送件" in s:
            return "帮忙送件"
        return "代取快递" if "包裹" not in s else "代取包裹"
    if kind == "打印":
        doc = next((x for x in ("讲义", "海报", "试卷", "简历", "报告") if x in s), "资料")
        qty = _num(m[1]) if (m := re.search(rf"({_N})份", s)) else 1
        return f"打印{doc} × {qty}" if qty and qty <= 99 else ""
    for item in ("充电宝", "数据线", "充电器", "雨伞", "伞", "计算器", "耳机", "篮球",
                 "羽毛球拍", "球拍", "水杯", "钥匙", "笔记本", "高数教材", "教材", "高数书", "书",
                 "实验报告", "报告", "社团海报", "海报", "文件", "资料", "物品", "证件袋",
                 "运动鞋", "雨衣", "作业", "讲义", "文具", "书包", "眼镜", "帽子", "外套", "笔"):
        if item in s:
            action = "借" if kind == "借物" else ("归还" if "还" in s else "帮送")
            return action + item
    return "借物" if kind == "借物" else ""


def _due(clock_text, intervals, now):
    days = set(re.findall("今天|今日|今早|今晚|明天|明日|明早|明晚|后天|昨天", clock_text))
    offsets = {{"今": 0, "明": 1, "后": 2, "昨": -1}[s[0]] for s in days}
    if len(offsets) > 1 or len(intervals) > 1:
        return 0
    point = _deadline(clock_text)
    absolute = 0
    if point:
        h, m = map(int, point.split(":"))
        base = datetime.fromtimestamp(now, SHANGHAI).replace(hour=h, minute=m, second=0, microsecond=0)
        absolute = int((base + timedelta(days=next(iter(offsets), 0))).timestamp())
    if not intervals:
        return absolute
    if offsets and not point or "或" in clock_text:
        return 0
    half, hour, minute, raw = intervals[0].groups()
    if half:
        hours = _num(half)
        duration = hours*60 + 30 if hours else 0
    elif hour:
        hours, minutes = _num(hour), _num(minute or "0")
        duration = hours*60 + minutes if hours and minutes is not None and minutes < 60 else 0
    elif raw:
        duration = _num(raw)
    else:
        duration = 15 if intervals[0][0].startswith("一刻钟") else 30
    if not duration:
        return 0
    relative = now + duration*60
    return min(absolute, relative) if absolute else relative


def _part(s, now):
    # 数字时刻后紧跟楼号、份数或积分时，优先保留完整的两位分钟。
    s = re.sub(rf"([0-9]{{1,2}}[:点时][0-9]{{2}})(?={_N}(?:[份盒碗]|{_BUILDING}|积分))", r"\1，", s)
    s = re.sub(rf"({_BUILDING})(?={_N}(?:[份盒碗]|积分|分))", r"\1，", s)
    s = re.sub(rf"(?<=[{_DIG}点时])三鲜豆皮", "，三鲜豆皮", s)
    pickup, dropoff = _places(s)
    # 排除“图书馆”中的“书”、“奶茶店”中的“奶茶”、“打印店”中的“打印”。
    words = _PLACE.sub("，", s)
    intervals = list(_RELATIVE.finditer(words))
    clocks = _RELATIVE.sub("，", words)
    rest = _TIME.sub("，", clocks)
    fee = _single((_num(a or b) for a, b in _FEE.findall(rest)), None)
    if (_CASH.search(s) or not fee or fee > 50
            or re.search(rf"{_N}(?:到|至|~|或){_N}(?:积分|分)|不要{_N}积分", rest)):
        fee = 0
    return dict(title=_item(rest), pickup=pickup, dropoff=dropoff, points=fee,
                deadline=_due(clocks, intervals, now))


def parse(text, now):
    """仅明确的改口才覆盖对应字段；缺失或冲突返回空字符串或 0，交由主人确认。"""
    s = unicodedata.normalize("NFKC", text if isinstance(text, str) else "")
    if len(s) > 1000:
        raise ValueError("求助内容过长，请精简为一句话。")
    s = re.sub(rf"(?<=[{_DIG}])\s+(?=[{_DIG}])", "，", s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"[个点]?(?:虚拟)?积分", "积分", s)
    # “清淡一点”说的是程度，不是凌晨 01:00。“中午一点前”“一点半”仍是时间。
    s = re.sub(r"(?<=[淡油盐辣咸甜热凉多冷少快慢早晚清吃来换轻软酸硬香])(?:一|1)点(?:儿)?(?![钟分前到半刻\d]|[一三]刻)", "些", s)
    base, *changes = _CHANGE.split(s)
    result = _part(base, now)
    for change in changes:
        change = change.strip(",、，。!;；")
        fields = _part(change, now)
        if result["title"]:
            dish, _, count_and_taste = result["title"].partition(" × ")
            qty, _, taste = count_and_taste.partition("（")
            if re.fullmatch(rf"{_N}[份碗盒杯瓶][。!]?", change):
                fields["title"] = _item(dish + change + taste)
            elif _TASTE.fullmatch(change.rstrip("。!")):
                fields["title"] = _food(dish + "×" + qty + change)
        if not any(fields.values()):
            result = _part("", now)
            break
        result.update((key, value) for key, value in fields.items() if value)
    inferred = []
    kind = kind_of(result["title"])
    if result["dropoff"] and not result["pickup"] and "从" not in s:
        default = {"带饭": "二食堂", "打印": "打印店", "取件": "菜鸟驿站"}.get(kind)
        if "奶茶" in result["title"]:
            default = "奶茶店"
        if "咖啡" in result["title"]:
            default = "咖啡店"
        if default and result["dropoff"] != default:
            inferred.append("pickup")
            result["pickup"] = default
    expired = bool(result["deadline"] and result["deadline"] <= now)
    missing = [key for key, value in result.items() if not value]
    # 现场批次只给“完全未提及”的时间、积分补演练默认值；明确错误或冲突要单列。
    no_time = _TIME.sub("，", _RELATIVE.sub("，", s))
    bad_points = not result["points"] and bool(_CASH.search(s) or
                      re.search(rf"积分|跑腿费|酬金|{_N}分(?!钟|熟|之)", no_time))
    bad_time = not result["deadline"] and bool(_TIME.search(s) or _RELATIVE.search(s))
    return dict(result, kind=kind, missing=missing, inferred=inferred,
                expired=expired, invalid=bad_points or bad_time)
