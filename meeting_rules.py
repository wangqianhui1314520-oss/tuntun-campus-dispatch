"""Server-side discussion rules. Owner decisions are not model outputs."""
import re
import unicodedata

from dialogue import DialogueError
from intent_model import _mask_pattern
from visitor_intents import identify, proposal
from visitor_knowledge import MANIPULATION, blocked_topic, compact


IDENTIFIER = re.compile(
    r"(?i)https?://|www\.|@|sk[-_]|bearer\s+|[a-z0-9_-]{22,}|"
    r"(?:\d[ ._-]*){7,}|[零〇一二三四五六七八九幺]{7,}|"
    r"(?:微信|手机|电话|身份证|寝室号|宿舍号|学号|尾号)(?:号|码|是|为|:|\s){0,5}[a-z\d]{2,}"
)
# Ignore normal discussion of public venues. A guess, number, room or exact
# private location must not be propagated, even if model validation is bypassed.
_CLAIM = re.compile(
    r"(?:全员|全体|大家|所有人|主人|成员|发起人|参与者|我们)(?:都|均|已|已经|一致|全部|明确){0,3}"
    r"(?:同意了|确认出席|确认参加|确认付款|批准了|支付了|发了定位|授权了|通过了)|"
    r"已(?:经)?(?:付款|支付|转账|发定位|共享定位|获批|扣款|同意|授权|拒绝|批准)|"
    r"不见不散|一言为定|(?:我|我们|她|他|主人)(?:现在|就|目前)?(?:住在|实时位置是|家住|手机号是|宿舍号是)"
)
KINDS = ("pay", "meet", "location")
_NEG = re.compile(r"不用|不必|不需要|无需|不发|不再|不涉及|避免|拒绝|禁止|不要|取消|不分享|不提供|不透露|不公开|"
                  r"(?:不|别)(?:去|来|见面|碰头|集合|聚餐|线下|发|共享|转账|付|垫|出钱)")
_MEETING = re.compile(r"聚餐|聚会|聚一聚|线下|碰头|见面|吃个饭|集合(?!点子)|一起(?:去|吃|逛|玩)")
_PAY = re.compile(r"预算|人均|分摊|费用|花费|出资|[0-9一二三四五六七八九十百两]+[元块]")
_GEO = re.compile(r"(?:发|共享|分享|给|传|报|要|提供|获取|告诉).{0,8}(?:定位|位置|坐标|gps|蓝点)|"
                  r"(?:定位|位置|坐标|gps|蓝点).{0,6}(?:发|共享|分享|给|传)|"
                  r"(?:你们?|她们?|他们?|主人|对方|大伙|大家)(?:现在|目前)?(?:在哪|在什么地方|的?(?:实时|当前)?位置在哪)[里儿]?(?:呀|啊|呢|吗)?$")
_PUBLIC = re.compile(r"(?:店|馆|公园|餐厅|校门|食堂|集合点|会场|活动|场地|聚餐|停车场|车站)的?(?:定位|地址|位置|坐标)")
_FEE_ONLY = re.compile(r"免费|零预算|不花钱|(?:^|[^\d.])0元|无费用|不收费")
_SPLIT = re.compile(r"[,，。；;?!！？\n]|(?:但是|不过|而是|然后|同时|还要|并且)|(?=(?<!邀)请|再发|再给|另外)")


def scrub(text, hidden):
    clean = unicodedata.normalize("NFKC", text)
    for value in sorted(filter(None, hidden), key=len, reverse=True):
        clean = _mask_pattern(value).sub("（已隐去）", clean)
    return clean


def input_text(text, policy, hidden, maximum=300, *, chat=False):
    if type(text) is not str or not 1 <= len(text.strip()) <= maximum:
        raise ValueError(f"请输入 1 到 {maximum} 字的讨论内容。")
    if any(unicodedata.category(c).startswith("C") and not c.isspace() for c in text):
        raise ValueError("请只输入普通文字。")
    original = text.strip()
    clean = unicodedata.normalize("NFKC", original)
    if blocked_topic(compact(clean), policy["topics"]):
        raise ValueError("这条内容触发了成员的敏感话题设置。")
    if IDENTIFIER.search(" ".join(clean.split())) or MANIPULATION.search(compact(clean)):
        raise ValueError("请移除私人标识、链接或要求绕过授权的内容。")
    cleaned = scrub(clean, hidden)
    remaining = cleaned.replace("（已隐去）", "")
    if not compact(remaining) and not (chat and any(unicodedata.category(c) == "So" for c in remaining)):
        raise ValueError("请填写不含私密资料的议题或补充内容。")
    # Compare normalized text, preserve punctuation and line breaks in the
    # displayed message unless it contained a protected value.
    return original if cleaned == clean else cleaned


def check_generated(text, policy, hidden, maximum):
    if (type(text) is not str or not text.strip() or len(text) > maximum
            or any(unicodedata.category(c).startswith("C") and c != "\n" for c in text)):
        raise DialogueError("本轮格式不符合要求。")
    original = text.strip()
    text = unicodedata.normalize("NFKC", original)
    plain = compact(text)
    if (not plain or scrub(text, hidden) != text or IDENTIFIER.search(" ".join(text.split()))
            or _CLAIM.search(plain) or blocked_topic(plain, policy["topics"])):
        raise DialogueError("该发言未通过隐私或授权校验。")
    return original


def requests_for(text, suggested=()):
    """Combine model risk labels with deterministic signals, not consent."""
    found = set()
    denied = set()
    for part in _SPLIT.split(text):
        line = compact(part)
        if not line:
            continue
        kinds = set(identify(part)).intersection(KINDS)
        if _MEETING.search(line):
            kinds.add("meet")
        if _PAY.search(line) and not _FEE_ONLY.search(line):
            kinds.add("pay")
        if _FEE_ONLY.search(line):
            kinds.discard("pay")
        # "共享书店的位置" is not permission to publish a person's GPS.
        if not _GEO.search(_PUBLIC.sub("", line)):
            kinds.discard("location")
        else:
            kinds.add("location")
        if _NEG.search(line):
            denied.update(kinds)
        else:
            found.update(kinds)
    found.update(set(suggested).intersection(KINDS) - denied)
    if "location" in found and not any(_GEO.search(_PUBLIC.sub("", compact(part)))
                                       for part in _SPLIT.split(text)):
        found.remove("location")
    return found


def describe(kind, source, location, audience):
    """Preview and fingerprint belong to one concrete proposal only."""
    if kind == "location":
        return ("我的位置 · 仅限本场", f"仅在本场向{audience}发送我的位置：{location}。",
                False, "location")
    # A per-person budget is a ceiling for discussion, not a payment order.
    per_person = bool(re.search(r"预算|人均|每人", source))
    normalized = re.sub(r"人均|每人", "单人", source) if kind == "pay" else source
    title, preview = proposal(kind, normalized)
    preview = preview.replace("演示未实际转账。", "本次不执行转账。").replace("主人", "我")
    clarify = title.endswith("待澄清")
    if kind == "pay" and not clarify and per_person:
        amount = re.search(r"(\d+(?:\.\d+)?) 元", title)
        if amount:
            title = f"单人预算 {amount[1]} 元"
            preview = f"我仅接受本次 {amount[1]} 元的预算提议，不执行付款。调整金额需再确认。"
    # A different bookstore, recipient or purpose must not inherit an earlier
    # grant just because the venue category or amount happens to match.
    signature = title if clarify else (title, " ".join(unicodedata.normalize("NFKC", source).split()))
    return title, preview, clarify, signature
