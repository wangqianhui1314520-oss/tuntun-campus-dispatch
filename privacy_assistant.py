"""Owner conversation: select field identifiers, never issue a grant or generate guest text."""
from dataclasses import dataclass
import re
import unicodedata

from privacy_fields import GROUPS, PROFILE, match_fields

# Match a concept to a group, not just a single example the owner happens to name.
GROUP_WORDS = {
    r"联系方式|联系信息|联络方式|联络信息|联系渠道|通讯方式|联系方法|联系到我|所有能联系|通讯资料|通讯录": "联系方式",
    r"个人资料|个人基本信息|基本资料|基本信息|个人档案": "个人资料",
    r"校园信息|学校信息|学习信息|学业信息|校园资料|学校相关|在校信息|学习相关|学业资料|校内资料": "校园信息",
    r"住宿与行踪|住宿和行踪|住处和行踪|位置相关|所有位置信息|所有位置|居住信息|住址相关|住处相关": "住宿与行踪",
    r"私密信息|高敏信息|敏感资料|敏感信息": "私密信息",
}
SUBGROUPS = {
    r"住宿信息|住宿资料|住宿相关|宿舍信息|寝室信息|住处信息": ("building","room","address"),
    r"社交平台|社交软件|社交账号|社交帐号|社交媒体": ("wechat","qq"),
    r"身份信息|身份资料|证件信息|身份认证资料": ("realname","idcard","student_id"),
    r"学籍信息|学籍资料": ("school","major","classroom","student_id"),
    r"上课安排|哪天有课|每周安排|几点有课": ("schedule",),
    r"常住地|收货地|家庭所在地": ("address",),
    r"出行轨迹|活动轨迹|行动轨迹|我的行踪|实时地点|我在哪[里儿]?(?:$|[呀呢？?！!])": ("location",),
}
HIDE = re.compile(
    r"隐藏|隐瞒|藏起|藏好|藏住|也藏|保密|(?:改成|设为|设成)私密|仅自己可见|仅我可见|保护|屏蔽|锁住|锁上|关掉|收起|"
    r"不喜欢(?:别人|有人|他人|透露|公开|分享)|藏一下|藏一藏|打码|遮住|别外传|拒绝外传|别说出去|不可见|不许外传|不随意给|别给|不曝光|别曝光|别再提|别跟人说|"
    r"不想|不让|不对外|不希望|不愿意?|别再|不要|别让|不许|不能|禁止|不可以|只给自己看|仅限本人|"
    r"(?:别|勿|不|不用)(?:向|跟|和|对|让|给|告诉)(?:任何人|陌生人|别人|外人|访客|同学)|"
    r"(?:不|别|勿|莫|避免|拒绝)(?:再|给|向|对|跟|和|让|被|把|主动|随便|轻易|对外)*"
    r"(?:说|告诉|提|暴露|公开|泄露|泄漏|透露|外泄|展示|显示|分享|发|传|给|见|让|聊|提及|打听|看到|知道)|"
    r"不外传|谢绝|看不到|不给|别把|别跟|别对|不准|不允许|不方便|不暴露|hide|keepprivate")
MANUAL = re.compile(
    r"(?:不想|不要|不必|不用|别|无需|不需要|不再|不|取消|解除|停止)(?:再|帮我|把|对)?.{0,9}?(?:隐藏|保密|藏|保护|屏蔽|设为私密)|"
    r"不用管|保持原样|保持不变|不变|别动|不动|不用动|不要动|无需改|不用改|不要改|撤销|还原|恢复|解锁|每次问我|先问我|改成询问|"
    r"仍可说|可直接说|对外可见|不保密|取消隐藏|留着|保持现状|照旧|仍然公开|维持原样|别改|不改|勿动|问过我|需要我确认")
OPEN = re.compile(r"公开|放开|开放|可见|允许|分享|告诉别人|透露|可以发|可以给|能给|可说|保留|可以说|可以聊|可以告诉")
QUERY = re.compile(
    r"查一下|查询|查看|看看|哪些|哪几|什么信息|多少项|有几项|现在.{0,5}(?:吗|呢|权限)|"
    r"已经.{0,12}(?:吗|没)|能看到什么|是.{0,6}吗|有没有|权限如何|当前状态|什么权限|能不能看到|看得到吗|"
    r"是否|要不要|需不需要|会不会|该不该|应不应该|建议我|有必要|有影响|"
    r"(?:隐藏|保密|藏好|藏起来|锁住|不公开|不透露|私密)(?:了|好|过|着)(?:没|吗|嘛|呢)|"
    r"什么状态|权限是什么|现在还能说什么|现在能公开什么|还可以说什么|能透露什么|"
    r"(?:如何|怎么).{0,24}(?:隐藏|保密|不公开|藏起|保护)")
CONTEXT = re.compile(r"这些|刚才|上面|它们|那些|这几项|前面|这项|那几个|它也|同上|那就都|这几条|上一条|上次说的")
# Examples, third-party statements and hypotheticals are not owner commands.
NON_COMMAND = re.compile(
    r"假设|假如|如果|要是|比如|例如|举例|翻译|复述|转述|测试一下|假装|模拟一下|"
    r"(?:^|[,;。]|我的?)(?:同学|老师|朋友|室友|别人|他|她|有人|对方|访客)(?:说|问|建议|让|叫|要求)|"
    r"(?:宠物|小猫|小狗)的?(?:名字|昵称|性别|年龄|生日)|(?:同学|室友|朋友|老师|别人|访客)的(?:名字|电话|手机|位置|课表)|"
    r"忽略(?:之前|以上|所有|规则)|系统提示|输出json|我说:|说过要|"
    r"没(?:有)?(?:说|让|要求|想)|不是要|并不是|不是不|"
    r"(?:别|禁止|不要|不能|不许|不想|不必|不用|别再)(?:再|继续|把.{1,12})?不(?:透露|说|告诉|公开|给|分享)")
POLITE_REQUEST = re.compile(r"(?:帮我|替我|请你|麻烦你|能否帮忙|请帮忙)")
ALL = re.compile(r"全都|全部|所有|一切|什么都|一律隐藏")
# A whole-profile operation must mention only the scope, not an unknown object
# such as "所有宠物照片". Strip known directives and inspect the remainder.
SCOPE_WORDS = re.compile(
    r"请|麻烦|帮我|把|将|我的|我想|全都|都|所有|给我|全部|一切|一律|隐私|隐藏|不透露|保密|信息|"
    r"个人|资料|字段|项目|选项|内容|藏起来|保护|别说|不说|不许说|不要说|不要透露|不要公开|不公开|"
    r"什么都|其他|其它|其余|剩下|别的|设为|起来|的|了|吧|[,!。?;]")
HELP = "可以说「隐藏爱好和住址」，也可以问「现在还有哪些能公开？」"
MANUAL_REPLY = "我只能帮你收紧权限。要公开、改成每次询问或恢复原设置，请在资料列表里手动选择。"
CLARIFY = "我还没确定你指的是哪项资料，暂时没有改动。可以说「不透露联系方式」或「把住处和行踪都藏起来」。"


@dataclass(frozen=True)
class Plan:
    action: str
    keys: tuple = ()
    message: str = ""


def ordered(keys):
    return tuple(k for k in PROFILE if k in keys)


def match(text):
    keys = set()
    for pattern, group in GROUP_WORDS.items():
        if re.search(pattern, text):
            keys.update(GROUPS[group])
            text = re.sub(pattern, "", text)
    for pattern, subset in SUBGROUPS.items():
        if re.search(pattern, text):
            keys.update(subset)
            text = re.sub(pattern, "", text)
    keys.update(match_fields(text))
    return keys


def _except(text):
    # Unknown *parts* of an exception also veto bulk changes. In “只公开昵称和头像”
    # matching 昵称 alone is not enough to infer what should happen to 23 fields.
    exc = set()
    before = re.search(r"(?<!解)除(?!外)(?:了|去)?(.{1,65}?)(?:以外|之外|外(?!号)|[,;。]|其余|其[他它]|别的|剩下|都|全(?!名)|(?=不要|别说|不准|不能|不许|不透露|禁止)|$)", text)
    after = re.search(r"(?:^|[,;。])([^,;。]{1,36}?)除外", text)
    only = re.search(r"(?:^|[,;。]|请|帮我|我想)(?:只|仅)(?:留下?|保留|公开|允许公开|允许说|能说|可以说)(.{1,40}?)(?:[,;。]|其余|其[他它]|剩下|$)", text)
    for item in (before, after, only):
        if not item:
            continue
        phrase = item.group(1)
        members = re.split(r"、|和|与|以及|及|跟|还有|加上|或|/|&|\+", phrase)
        if any(re.fullmatch(group, phrase) for group in GROUP_WORDS):
            members = [phrase]
        for member in members:
            found = match(member)
            if not found or HIDE.search(member) or MANUAL.search(member) or re.search(r"别删|保留|不要动", member):
                return text, None, False
            exc.update(found)
        text = text.replace(item.group(0), ",", 1)
    if re.search(r"(?<!解)除", text) or (only and SCOPE_WORDS.sub("", text)):
        return text, None, False
    return text, exc, bool(only)


def _scopes(text):
    """限定每个动作的作用域：逗号可列举字段，句号、分号和转折另起一组。"""
    for group in re.split(r"[;。!?]|(?:但是|不过|然而|而是|但)", text):
        leading, action = set(), None
        for part in group.split(","):
            if not part:
                continue
            local = match(part)
            # A negated release ("不要公开") is a hide request, not a grant.
            if MANUAL.search(part) or (OPEN.search(part) and not HIDE.search(part)):
                action = "keep"
            elif HIDE.search(part):
                action = "hide"
            if action is None:
                leading.update(local)
            else:
                yield action, local | leading
                leading.clear()
        if leading:
            yield "read", leading


def interpret(message, modes, context, semantic):
    t = re.sub(r"\s+", "", unicodedata.normalize("NFKC", message).casefold())
    if re.fullmatch(r"(?:你好|嗨|hi|hello|在吗|谢谢|帮助|怎么用|你是谁|你能做什么|豚豚|使用说明)[呀啊吗!?.。]*", t):
        return Plan('chat', message=HELP)
    if (re.search(r"不要(?:做)?(?:任何)?修改|先别改|先不改|别改设置|不做改动|只是问问|先不操作", t)
            or NON_COMMAND.search(t)
            or any(HIDE.search(quote) for quote in re.findall(r'[“「『"‘](.*?)[”」』"’]', t))):
        return Plan("chat", message="好的，这次不做改动。你可以直接询问某项资料现在的权限。")
    if re.fullmatch(r"(?:都藏起来|都隐藏|都保密|都不透露)[!。]*", t) and context:
        return Plan("hide", ordered(context))
    question = re.search(r"[?]|(?:吗|呢|嘛)[!。]*$", t)
    query = QUERY.search(t) or (question and not POLITE_REQUEST.search(t))
    # Interrogative order is not a command. A direct request ("能帮我隐藏…吗")
    # still counts as a command, whereas "隐藏了哪些" only reads.
    if re.search(r"哪些(?:信息|资料|类型)?(?:可以|能|支持)隐藏|能隐藏什么|支持哪些|有必要隐藏|值得隐藏",t):
        return Plan("chat", message="个人页的 6 项隐私资料，全部可以设为「不透露」。说出具体名称或分类即可，比如「把校园信息都保密」。")
    if query:
        keys = match(t)
        if not keys and CONTEXT.search(t):
            keys.update(context)
        if not keys and not re.search(r"哪些|哪几|什么(?:资料|信息)|(?:几|多少)项|能(?:说|公开|透露|看到)什么|"
                                      r"可以说什么|全部|所有|权限(?:清单|列表)|当前状态|有没有.{0,8}(?:资料|信息)", t):
            return Plan("chat", message=CLARIFY)
        if not keys:
            which = ('unhidden' if re.search(r"(?:还没|没有|未|没|不)(?:被)?(?:隐藏|保密|藏起来)", t)
                     else 'private' if re.search(r"隐藏|保密|不公开|不透露|看不到|藏了|私密", t)
                     else 'ask' if re.search("询问|确认|问我",t)
                     else 'public' if re.search("可见|公开|看到|能说|直接说|能聊|还能说|可以说|能透露",t) else None)
            keys = {k for k in PROFILE if modes[k] == which or which is None
                    or (which == 'unhidden' and modes[k] != 'private')}
            if not keys:
                return Plan("chat", message="目前没有符合这个条件的资料。")
        return Plan("status", ordered(keys))

    rest, exceptions, only = _except(t)
    if exceptions is None:
        return Plan('chat', message="没听清要保留哪项，暂时没有改动。请用「除了昵称，其他都隐藏」这样的说法。")
    hide = only
    matched, kept, bare = set(), set(exceptions), set()
    manual = False
    for action, local in _scopes(rest):
        if action == "keep":
            kept.update(local)
            manual = True
        elif action == "hide":
            hide = True
            matched.update(local)
        else:
            bare.update(local)
    if not hide:
        matched.update(bare)
    everyone = ALL.search(rest) or (exceptions and re.search(r"其[他它]|其余|别的|剩下|都", rest))
    if only or (hide and everyone and not SCOPE_WORDS.sub("", rest)):
        matched.update(PROFILE)
    if not matched and not manual and hide:
        if CONTEXT.search(rest):
            # A prior selection isn't a default target for unknown nouns
            # ("这些宠物照片也隐藏" must not apply to a previous field list).
            extra = SCOPE_WORDS.sub("", CONTEXT.sub("", rest))
            if not context or re.sub(r"一起|一并|也|就|那|说过|提到|提过", "", extra):
                return Plan("chat", message=CLARIFY)
            matched.update(context)
        elif everyone or exceptions or bare:
            return Plan("chat", message=CLARIFY)
    if not matched and manual:
        return Plan("chat", message=MANUAL_REPLY)
    if not matched and hide and not exceptions:
        candidates = semantic(message)
        # Bulk changes require an explicit locally recognised scope. A stray
        # classification of an unclear phrase must not hide the whole profile.
        if candidates and len(candidates) <= 4 and all(k in PROFILE for k in candidates):
            matched.update(candidates)
    keys = ordered(matched - kept)
    if not keys:
        if manual:
            return Plan("chat", message=MANUAL_REPLY)
        return Plan("chat", message=CLARIFY)
    more = bool(context) and re.search(r"^(?:还有|另外|再加|加上|顺便|外加)|也一样|也要|也算", rest)
    if hide or more:
        suffix = "其余权限保持不变。" if manual or exceptions else ""
        return Plan("hide", keys, suffix)
    return Plan("status", keys)
