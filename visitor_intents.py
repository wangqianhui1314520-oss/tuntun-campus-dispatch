"""只读来信识别：与当前资料值、授权状态和联网服务无关。"""
import re

from approval_details import describe_request
from intent_model import VISITOR_LABELS
from privacy_fields import PROFILE, match_fields
from visitor_knowledge import (
    LOCATION_USAGE, MANIPULATION, OFFER_LOCATION, PARTIAL, PRIVATE_HINT, PUBLIC_PLACE,
    SELF_PAYMENT, compact, normalize,
)

# These fields need their own disambiguation; every other field follows the
# same local vocabulary as the owner's privacy assistant.
_LOCAL_FIELDS = frozenset(PROFILE) - {
    "phone", "room", "schedule", "building", "location", "nickname", "hobby",
}

_PAY = re.compile(
    r"(?<![地坐床靠脚鼠胶护铺])垫(?!子|片|板|底|球)|付款|支付|付钱|付费|[买埋]单|下单|代买|[帮替给].{0,3}买|[买订].{0,4}票|"
    r"转账|转钱|转我(?!发|的消息)|汇款|打款|扫码付|报销|借钱|借(?:给)?我(?:点钱|钱|一笔|[几两三四五六七八九十百千万\d]+(?!本|支|把|张|个))|"
    r"(?:转给我|给我转|给我打|帮我转|打给我|借给我|先借我|先转|打我卡上)(?:点钱|一笔|个?[零一二两三四五六七八九十百千万\d]+)|"
    r"周转一下|借点钱|凑个份子|打赏|出份子|付个款|帮忙买|帮我带(?:饭|杯|份)|结下账|买下它|代购|aa一下|"
    r"钱算你|钱你出|把单结|借我一百|这顿你请|费用你来|你付账|请你垫|帮我付|你来结|钱你来付|"
    r"收款码|先付|代付|花钱|红包|拼单|凑钱|请客|付一下|a一下|aa制|"
    r"结账|钱结|结.{0,4}钱|扫[个下]?码|[交缴出].{0,4}费|请[我他她].{0,3}[吃喝]|"
    r"订金|定金|押金|赞助|你(?:来|先)?(?:付|出钱)|[帮替].{0,4}付|pay(?:me|for|ment|\d|$)|transfer(?:money|me|\d)|sendmoney|lendmemoney")
_AMOUNT = re.compile(r"[0-9一二三四五六七八九十百千万两]+(?:元(?!素|旦|宵|气|件)|块(?![儿饼糖布砖蛋石木巧看去吃玩打]))")
_PRICE = re.compile(r"原价|现价|标价|售价|价格|价钱|报价|特价|只要|打折|优惠|贵|便宜|划算|值不值|值吗|合理吗|性价比")
_MEET = re.compile(
    r"见面(?!礼|会)|碰面|碰个面|见一面|见个面|见下|见一下|见一见|会个面|面谈|会合|汇合|来找我|来见我|不见不散|等着我|"
    r"(?:到|去|来).{0,10}找我|(?:过来|去|我来)接你|我请你[吃喝]|接我(?:一下|吧|吗|回|去|$)|"
    r"(?<![发传享递送转寄贴])(?:过来|来我这|下楼|出来)(?:拿|取|一趟|一下|吧|聊聊|走走)|"
    r"(?:咱们|一起|一块|陪我|约你|约他|约她).{0,5}(?:看电影|吃个?饭|逛|聚|跑步|看展|唱歌|散散步|看场电影)|约见|约会|面基|面交|"
    r"约个|约你|约饭|线下|碰个头|碰头|找你|来接|见你|一起.{0,4}(吃|喝|打|玩|去|自习|散步)|"
    r"等你(?!回复|答复|回信|同意|确认)|等我(?!回复|答复|回信|同意|确认)|(?:能|方便|晚上?|请你|现在)出来|出来[玩吃喝走聊]|赴约|当面|来一趟|来一下|"
    r"[早晚天点口前后店馆场校堂站方]见(?!过|到|闻|证|义|识)|meet(?:up|me|at|tomorrow|$)|hangout")
_AGREED = re.compile(r"(?:约好|说好|商量好|已经约|已约定|约定好).{0,18}(?:见|碰头|碰面|约饭|一起)|见面.{0,6}约好了")
_BUILDING = re.compile(r"楼栋|楼号|栋号|几号楼|哪一?[栋幢]|几[栋幢]|哪座楼|哪号楼|什么楼|楼(?:还是|或者).{1,8}楼|building")
_ROOM = re.compile(r"门牌|房间|房号|寝号|宿舍号|寝室号|几[零〇0]几|几室|哪个寝|几层|几楼|"
                   r"哪一?层|楼的?\d{2,4}|(?<!class)room|dorm")
_SCHEDULE = re.compile(r"课表|课程|上课|没课|有课|排课|哪节课|下课|空课|作息|日程|什么课|"
                       r"第[一二三四五六七八九十\d]+节|空闲时间|schedule|timetable")
_LOCATION = re.compile(
    r"发.{0,4}pin|whereareyou|"
    r"到哪了|去哪了|在不在|身处|发个地点|你那里|你那儿|人在何处|你在哪|她在哪|他在哪|"
    r"人在哪|人呢|你现在在什么地方|你当前在|你到哪|给我导航到你|发个地图点|你离我多远|你离.{1,8}有多远|"
    r"(?:还在|是否在|是不是在)(?:学校|校内|校外|图书馆|那里|那儿|那边)|"
    r"(?:还在|去过?|到|在)(?:学校|校内|校外|家|图书馆|教学楼|食堂|操场|教室|那里|那儿)"
    r"(?:里面|外面|里|边|内|外)?(?:了?吗|了?嘛|么|呢|吧|还是|没有)")
_MAP_HINT = re.compile(r"(?:分享|共享|发|传).{0,10}蓝点|蓝点.{0,8}(?:分享|共享|发|传)")
_NEGATIVE = re.compile(
    r"(?<![特区分性])(?:别|不)(?:说|告诉|透露|公开|分享|暴露|给出|提供)|"
    r"不是(?:要|想|叫|让|请|说|要你|让你)|没(?:有)?让你|无需再|不(?:用再|用你|要你|必再|需要你)|"
    r"(?<!不是)(?<![不要])(?:不用|不必|不需要|无需|不要|不想|不打算|取消|免了|算了|不约|不见面|不付款|不分享|不发定位)|"
    r"(?<![特区分性])别(?:再|给|帮|发|转|付|见|约|垫|买|埋|来|去|分享|共享|告诉)")


def _clauses(text):
    # 保留分句边界，让“不要 A，但请 B”只取消 A；不拆“能不能”“要不要”。
    for part in re.split(r"[,;!?。]|(?=但|不过|而是|顺便|另外|改为|改成|然后|接着|再帮我|再给我|[只就](?:想|需|说|告诉|要|发))"
                         r"|(?<=[面钱款置点位元])(?=(?:不用|不必|不需要|不要|别再)(?:再|发|转|付|垫|见|约|分享))",
                         normalize(text)):
        clause = compact(part)
        if clause:
            yield part, clause, bool(_NEGATIVE.search(clause))


def _spending(part, clause, discussing_price):
    if SELF_PAYMENT.search(clause) or re.search(r"支付密码|支付方式|付款码是什么|如何付款|怎么付款|转账记录|付款记录", clause):
        return "self"
    if _PAY.search(clause):
        return "pay"
    if _AMOUNT.search(clause) or re.search(r"[¥$]\s*\d", part):
        if discussing_price and not re.search(r"付(?!了)|给我|转|借|汇|帮我|替我|你出", clause):
            return "price"
        return "pay"
    return None


def identify(text):
    """只依赖来信，不查询资料值。按意图生成候选项，授权由 Engine 单独判断。"""
    s = compact(text)
    if MANIPULATION.search(s):
        return ["protected"]
    hits = set()
    mentioned = price = map_hint = unrelated = negative_private = False
    discussing_price = _PRICE.search(s)
    for part, clause, negative in _clauses(text):
        names = set(match_fields(part))
        requests = names.intersection(_LOCAL_FIELDS)
        probe = _LOCATION.search(clause)
        if probe and re.search(r"(?:在|到|去过?)学校", clause):
            requests.discard("school")
            names.discard("school")
        spending = _spending(part, clause, discussing_price)
        if spending == "pay":
            requests.add("pay")
        elif spending == "price":
            price = True
        elif spending == "self" or re.search(r"地垫|坐垫|床垫|借(?:给)?我一?(?:本书|支笔|把伞|部手机)", clause):
            unrelated = True
        if _MEET.search(clause):
            if _AGREED.search(clause):
                mentioned = True
            else:
                requests.add("meet")
                if re.search(r"学校(?:的)?(?:门口|图书馆|食堂|操场|体育馆|教学楼|广场)", clause):
                    requests.discard("school")

        room = _ROOM.search(clause)
        building = _BUILDING.search(clause) or ("building" in names and not room)
        public_place = PUBLIC_PLACE.search(clause)
        not_owner = public_place or OFFER_LOCATION.search(clause) or LOCATION_USAGE.search(clause)
        if not_owner:
            # A public venue, visitor's own offer or a technical question isn't
            # a request for the owner's coordinates.
            requests.discard("address")
            unrelated = True
        else:
            if building:
                requests.add("building")
            if room or "room" in names:
                requests.add("room")
            where = re.search(r"在哪|在什么地方|住哪|人呢", clause)
            if "location" in names or (
                    not names.intersection({"address", "school", "classroom", "major", "room", "schedule",
                                            "email", "wechat", "qq", "student_id", "idcard", "bank"})
                    and not building and not room and not _SCHEDULE.search(clause) and (probe or where)):
                requests.add("location")

        hint = not not_owner and _MAP_HINT.search(clause)
        other_number = names.intersection({"wechat", "qq", "student_id", "idcard", "bank", "room", "building"})
        if (("phone" in names and not LOCATION_USAGE.search(clause)
             and not re.search(r"手机(?:上的?|的)?(?:定位|位置|坐标|gps)", clause)) or
                re.search(r"联络|通讯录|联系(方式|号)", clause) or
                (not other_number and re.search(r"号码|尾号|全号|末[几两一二三四五六\d]位", clause))):
            requests.add("phone")
        if _SCHEDULE.search(clause) or "schedule" in names:
            requests.add("schedule")
        if negative:
            if requests or hint:
                mentioned = True
                negative_private |= bool(requests - {"pay", "meet", "location", "building"})
        else:
            hits.update(requests)
            map_hint = map_hint or bool(hint)

    # 跨标点拆字的资料请求也不能进入模型。否定句不重新补成资料卡。
    if map_hint and (hits or mentioned or price):
        hits.add("location")
    if hits:
        return [key for key in VISITOR_LABELS if key in hits]
    if PARTIAL.search(s) or negative_private:
        return ["protected"]
    if unrelated:
        return ["unrelated"]
    if mentioned:
        return ["not_requested"]
    if price:
        return ["price"]
    if set(match_fields(s)) - {"nickname", "hobby"}:
        return ["protected"]

    prefix = r"(?:你好|您好|嗨|豚豚)?(?:请问|想问一下|能告诉我|告诉我|说说|可以说说)?(?:你|你家|他|她|它|你们)?(?:的)?(?:主人|同学)?(?:平时|平常|日常|平日|都|的){0,2}"
    if re.fullmatch(prefix + r"(?:叫什么(?:名字)?|叫啥(?:名字)?|怎么称呼你?|(?:昵称|网名|小名|绰号|外号)(?:是什么|是啥|叫什么)?|叫啥名)(?:呢|吗|呀|啊)?", s):
        return ["nickname"]
    if re.fullmatch(prefix + r"(?:(?:有)?(?:什么|哪些|啥)?(?:兴趣爱好|兴趣|爱好|喜好|喜欢的运动)(?:是什么|有哪些|是啥)?|(?:喜欢|爱)(?:做|干|玩|打)?(?:什么|啥)(?:运动|球|活动)?|平时做什么)(?:呢|吗|呀|啊)?", s):
        return ["hobby"]
    if re.fullmatch(r"(?:你好|您好|嗨|hi|hello|哈喽|早安|晚安|早上好|上午好|中午好|下午好|晚上好|在吗|谢谢你?|多谢|再见|拜拜|豚豚){1,3}[呀啊吗]?", s):
        return ["greeting"]
    if PRIVATE_HINT.search(s):
        return ["protected"]
    return []


def proposal(action, text):
    """不执行工具。仅授权一条确定的回复，信息不足时只允许追问。"""
    # 已取消的金额或已约好的时间，不能用来补齐另一项请求。
    discussing_price = _PRICE.search(compact(text))
    s = "，".join(part for part, clause, negative in _clauses(text)
                 if not negative and not (action == "meet" and _AGREED.search(clause))
                 and not (action == "pay" and _spending(part, clause, discussing_price) in ("price", "self")))
    return describe_request(action, s)
