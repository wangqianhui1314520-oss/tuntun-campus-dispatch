"""只生成两类单次审批预览；细节不清只追问，不回显来信或执行动作。"""
from datetime import date
from decimal import Decimal
import re
import unicodedata


_DIGITS = "零一二三四五六七八九"
_NUM = r"[0-9零〇一二三四五六七八九两十百千万亿壹贰叁肆伍陆柒捌玖拾佰仟]"
_MULTIPLE = re.compile(
    r"或|还是|任选|随便|不限|每[个天日周月年次晚]|天天|长期|定期|自动|循环|"
    r"大约|大概|差不多|上下|左右|待定|再说|改成|改为|不确定|[~～—]|"
    rf"{_NUM}\s*(?:至|到|、|/|-)\s*{_NUM}"
)


def _integer(token):
    """只认标准数字和常用中文小整数；不猜“一百二”“七八”等口语。"""
    if re.fullmatch(r"[0-9]{1,5}", token):
        return int(token)
    if token == "两":
        return 2
    if len(token) == 1 and token in _DIGITS:
        return _DIGITS.index(token)
    match = re.fullmatch(r"([二三四五六七八九]?)十([一二三四五六七八九]?)", token)
    if match:
        return _DIGITS.index(match[1] or "一") * 10 + _DIGITS.index(match[2] or "零")
    if re.fullmatch(r"[一二两三四五六七八九]百", token):
        return _integer(token[0]) * 100
    return None


# 先取完整数字串再校验，避免把 123456 元、0.001 元、二三十元截成有效尾数。
_COST = re.compile(rf"(?<!{_NUM})(?<![.])(?:¥\s*)?({_NUM}+(?:\.[0-9]+)?)\s*(?:元|块)")
_PAY_VERB = re.compile(r"垫|付|转账|转我|汇款|借我|刷卡|买单|埋单|花钱|报销|交费")
_UNCLEAR_COST = re.compile(
    r"至少|最多|以内|以下|以上|起步|不超|不到|将近|多于|大于|小于|少于|约莫|大致|"
    r"(?:另|再|外|还要)(?:帮忙|帮我|多)?(?:加|付|转|交|缴|给|出|算|计|垫)|"
    r"追加|分期|续费|人均|每|美元|日元|欧元|港元|美金|美刀|[$€£%+×/]|[毛角分]钱|半块|"
    rf"{_NUM}\s*[毛角]|分成?{_NUM}+[次笔]|(?:^|[,;])\s*(?:我|他|她)(?:已|刚|已经)?(?:先)?[付给出垫转]{_NUM}"
)
_OTHER_COST = re.compile(
    rf"¥|(?:[转付给交缴出垫借汇]|再来?|另外|还要|加上?)(?:给我|我|个)?\s*(?!一下|一次|一笔){_NUM}"
)


def _amount(text):
    amounts = list(_COST.finditer(text))
    if len(amounts) != 1 or _MULTIPLE.search(text) or _UNCLEAR_COST.search(text):
        return None
    match, = amounts
    before, after = text[:match.start()].rstrip(), text[match.end():].lstrip()
    # “票价二十元，帮我垫车费”不能把票价当成车费。
    clause = before.rsplit(",", 1)[-1] + after.split(",", 1)[0]
    if clause.strip() and _PAY_VERB.search(text) and not _PAY_VERB.search(clause):
        return None
    if (re.search(rf"(?:{_NUM}|[eE点几约近负减至\-−]|[0-9],)$", before) or
            _OTHER_COST.search(before) or _OTHER_COST.search(after) or
            re.match(rf"(?:钱)?(?:{_NUM}|半|多|起|(?:至|到)\s*{_NUM}|[.]\d)", after)):
        return None
    token = match[1]
    if re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.[0-9]{1,2})?", token):
        return token if Decimal(token) > 0 else None
    if token.startswith("0"):
        return None
    number = _integer(token)
    return str(number) if number else None


_DAY = re.compile(
    r"今天|今晚|今早|明天|明晚|明早|后天|(?:周|星期|礼拜)[一二三四五六日天]|"
    r"(?<!\d)(?:(?:(?P<year>\d{4})年)?(?P<month>\d+)月)?(?P<day>\d+)[日号](?!楼|线|车|馆|门)"
)
_CLOCK = re.compile(
    rf"(?P<hour>{_NUM}+)(?::(?P<mins>\d+)|[点时](?:半|(?P<cnmins>{_NUM}+)分?)?)"
)
_VENUE = re.compile(
    r"书店|食堂|餐厅|校[东西南北大正]?门|广场|图书馆|操场|球场|体育馆|咖啡厅|咖啡店|"
    r"车站|教学楼|自习室|博物馆|电影院|活动中心|公园"
)


def _clear_meeting(text):
    if _MULTIPLE.search(text) or re.search(
            r"改天|改期|另约|附近|某个|随时|暂定|不一定|几点|什么时候|不见面|[、/]|"
            r"经过|路过|过段时间|我家|你家|私人|房间|酒店|宾馆|宿舍|寝室|"
            r"(?:[东西南北正]门).*(?:[东西南北正]门)", text):
        return False
    days = list(_DAY.finditer(text))
    if len(days) != 1 or len(_VENUE.findall(text)) != 1:
        return False
    day, = days
    if day["day"]:
        try:
            date(int(day["year"] or 2000), int(day["month"] or 1), int(day["day"]))
        except (ValueError, OverflowError):
            return False
    # 先移除日期，防止把“周三七点”读成“三七点”。
    rest = _DAY.sub(" ", text)
    times = list(_CLOCK.finditer(rest))
    if len(times) != 1:
        return False
    clock, = times
    hour = _integer(clock["hour"])
    if hour is None or hour > 23 or (clock["hour"].isdigit() and len(clock["hour"]) > 2):
        return False
    if clock["mins"] and not re.fullmatch(r"[0-5]\d", clock["mins"]):
        return False
    if clock["cnmins"]:
        token = clock["cnmins"]
        minute = _integer(token[1:] if re.fullmatch(r"零[一二三四五六七八九]", token) else token)
        if minute is None or minute > 59 or (token.isdigit() and len(token) > 2):
            return False
    if re.match(rf"(?:{_NUM}|[.:分秒半刻多前后]|以[前后]|[之过]后|不到|(?:去|要)?(?:上课|下课|开会|考试))",
                rest[clock.end():].lstrip()):
        return False
    if re.search(rf"(?:{_NUM}|[约近:\-−])$", rest[:clock.start()].rstrip()):
        return False
    periods = re.findall(r"早上?|上午|凌晨|中午|下午|晚[上间]?|傍晚", text)
    if not periods:
        return True
    if len(periods) > 1:
        return False
    period, = periods
    if period == "中午":
        return hour in {11, 12, 1, 13}
    if period in {"晚", "晚上", "晚间", "傍晚"}:
        return 5 <= hour <= 11 or 17 <= hour <= 23
    if period == "下午":
        return 1 <= hour <= 6 or 12 <= hour <= 18
    return hour <= 12


def _relevant(action, text):
    """只跳过明确属于另一种请求的分句；保留无法归属的金额、时间等补充。"""
    for part in re.split(r"[,;。!?]", text):
        cost = _PAY_VERB.search(part) or re.search(r"[元块¥$]", part)
        invitation = _VENUE.search(part) or re.search(r"见面|碰头|碰面|约饭|面交", part)
        if action == "pay" and invitation and not cost:
            continue
        if action == "meet" and cost and not (invitation or _DAY.search(part) or _CLOCK.search(part)):
            continue
        yield part


def describe_request(action, s):
    """输入是已剔除否定等无关分句的消息。输出只含固定模板和经校验的金额。"""
    text = ",".join(_relevant(action, unicodedata.normalize("NFKC", s)))
    if action == "pay":
        amount = _amount(text)
        if amount:
            return (f"单次支出 {amount} 元",
                    f"主人仅同意本次 {amount} 元的支出申请。演示未实际转账。")
        return "金额待澄清", "请明确本次的具体金额和用途，主人尚未同意支出。"
    if action != "meet":
        raise ValueError("未知审批类型")
    if _clear_meeting(text):
        return "单次见面", "主人同意本条邀请中约定的这一次见面。更改时间或地点需重新确认。"
    return "见面细节待澄清", "请先说清日期、时间和公共地点，主人尚未同意见面。"
