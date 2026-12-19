"""Shared recognition vocabulary. No account values are defined here."""
import re
import unicodedata


GROUPS = {
    "个人资料": ("nickname", "hobby", "realname", "gender", "birthday", "age"),
    "联系方式": ("phone", "wechat", "qq", "email"),
    "校园信息": ("school", "major", "classroom", "student_id", "schedule", "grades"),
    "住宿与行踪": ("building", "room", "location", "address"),
    "私密信息": ("idcard", "bank", "health", "family"),
}
PROFILE = tuple(key for keys in GROUPS.values() for key in keys)


# 只识别单项；策略、分组、否定与例外由调用方解释。相似字段避免相互命中，
# 例如“微信号码”不是手机，“宿舍楼”不是房间，“邮箱地址”不是家庭住址。
_TERMS = {
    "nickname": r"昵称|网名|小名|外号|称呼|别名|花名|绰号|叫什么|叫啥|nickname",
    "hobby": r"兴趣|爱好|喜好|业余消遣|喜欢的运动|(?:喜欢|爱)(?:做|玩|打|干)?(?:什么|啥)|hobb(?:y|ies)",
    "realname": r"姓名|真名|本名|实名|全名|大名|姓什么|姓氏|姓啥|"
                r"(?<!什么)(?<!叫啥)(?<!学校)(?<!班级)(?<!专业)名字|realname",
    "gender": r"性别|男(?:生|孩)?(?:还?是)?女|女(?:生|孩)?(?:还?是)?男|是男生吗|是女生吗|gender",
    "birthday": r"生日|生辰|诞辰|出生(?:日|年|月|时间)|(?:哪天|什么时候)出生|几月几号生|birthday",
    "age": r"年龄|年纪|年岁|岁数|几岁|多少岁|周岁|多大(?!学)|芳龄",
    "phone": r"手机|电话|联系号码|联络号码|通话号码|座机|phone|mobile|shouji|dianhua",
    "wechat": r"微信|微号|微讯|薇信|微芯|v信|加个?v|wechat|weixin|vx|wx",
    "qq": r"qq(?!邮箱|邮件)|企鹅号|扣扣|球球号|(?<!q)q号",
    "email": r"邮箱|电邮|电子邮件|邮件地址|qq邮件|email|mailbox",
    "school": r"学校|院校|校名|母校|哪(?:一)?(?:所|个|家)?(?:大学|高校)|大学名称|"
              r"在哪[里儿]?(?:上学|读书|就读|读大学)|school",
    "major": r"专业|主修|学的什么|学什么的|学的是啥|哪个系|什么系|所属院系|major",
    "classroom": r"班级|班号|班别|所在班|几班|哪(?:个|一)?班|行政班|classroom",
    "student_id": r"学号|学籍号|学籍编号|学工号|学生证|学生编?号|校园卡编?号|学生id|studentid",
    "schedule": r"课表|课程|排课|上课|没课|有课|下课|空课|作息|日程|行程|"
                r"空闲时间|哪节课|什么课|早八|空堂|课时安排|哪天有空|schedule|timetable",
    "grades": r"成绩|考分|分数|绩点|排名|挂科|考了?(?:几|多少)分|考试名次|gpa",
    "building": r"楼栋|楼号|栋号|幢号|几号楼|哪(?:一)?[栋幢]|几[栋幢]|哪座楼|哪号楼|什么楼|"
                r"(?:公寓|宿舍|寝室)楼(?!下|门口)|building",
    "room": r"门牌|房间|房号|寝号|几室|几层|楼层|哪一?层|几楼|几[零〇0]几|哪个寝|"
            r"(?:宿舍|寝室)(?!楼|栋|几号楼|哪栋|几栋|地址|位置)|(?<!class)room|dorm",
    "location": r"位置|定位|坐标|行踪|实时地点|点位|共享地点|当前方位|实时方位|所在地点|活动轨迹|去向|location|gps",
    "address": r"住址|住所|住处|地址|籍贯|户籍|老家|住的地方|哪里人|哪儿人|来自哪[里儿]|家里?在(?:哪|什么地方)|"
               r"住在?(?:哪(?!一?[栋幢层]|座楼|号楼|个寝|个宿舍)|什么地方)",
    "idcard": r"身份证|证件号|身份号码|idcard",
    "bank": r"银行卡|银行[账帐][户号]|储蓄账户|信用卡|储蓄卡|借记卡|(?<!校园)卡号|开户行",
    "health": r"健康|病史|病历|病情|过敏|疾病|体检|就诊|医疗|生病|诊断书|用药记录|身体(?:情况|状况|怎么样)",
    "family": r"家庭(?:成员|情况|信息|关系|背景)|家人|家属|亲属|亲人|父母|爸妈|爸爸|妈妈|"
              r"父亲|母亲|兄弟|姐妹|哥哥|弟弟|姐姐|妹妹|家长|几口人|家里(?:人|都有谁|有谁|有几个人)",
}
_PATTERNS = {key: re.compile(pattern) for key, pattern in _TERMS.items()}


def match_fields(text: str) -> tuple[str, ...]:
    """按资料显示顺序去重。保留列举边界，区分“QQ、邮箱”和“QQ邮箱”。"""
    s = "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold()
                if ch.isalnum() or ch in ",、;。!?")
    s = re.sub(r"(?:邮箱|电邮|邮件|email)的?地址", "邮箱", s)
    s = re.sub(r"(?:实时|现在|当前)的?地址", "实时位置", s)
    s = re.sub(r"(?:家里?|家庭|居住|住处|住址|地址|住)的?(?:具体)?(?:位置|定位|坐标)", "住址", s)
    hits = {key for key, pattern in _PATTERNS.items() if pattern.search(s)}
    if not hits.intersection({"address", "building", "room", "school", "classroom", "major", "schedule"}):
        if re.search(r"(?:现在|目前|我|你|她|他)在哪", s):
            hits.add("location")
    return tuple(key for key in PROFILE if key in hits)
