"""助手的事实、权限及操作入口；不作为用户的模型回复。在调用方的锁和事务内运行；交易只预览，不代办。"""
import re
import time
from datetime import datetime

import diary
import dispatch
import escrow
import guard
import match_one
from accounts import NeedLogin, plain
from user_model import _IDENTIFIERS, _MODES, _NAMES, _plan


_FEATURE = {"11": "dispatch", "12": "guard", "13": "escrow", "14": "credit", "15": "lab", "16": "diary"}
_FIELDS = {"title": "任务", "pickup": "取件点", "dropoff": "交接点", "deadline": "截止时间", "points": "跑腿费"}
_DRAFT = ("核对任务卡", "draft")
_MINE = ("我的订单", "escrow/mine")
_WALLET = ("积分明细", "escrow/wallet")
_SETTINGS = ("隐私设置", "guard/settings")
_RULES = ("计分规则", "credit/rules")
_WRITE = ("写日记", "diary/write")


def _card(module, reply, facts=(), actions=(), **extra):
    return dict(module=module, reply=reply, facts=[[k, str(v)] for k, v in facts],
                actions=[dict(label=k, path=v) for k, v in actions], **extra)


def _intent(text, route, prev):
    def has(pattern):
        return re.search(pattern, text)

    # Keep an explicit score query on the private card route, including mixed
    # requests (e.g. "把我的信用分写进日记") and unsupported editions.
    if has(r"信用分|信誉分|互助信用|履约率"):
        return "14"
    if has(r"日记|记忆|匿名分享|故事|心情|宠物|树洞|时光信|性格|足迹"):
        return "16"
    if has(r"隐私|隐藏|保密|别告诉|别透露|不要告诉|(?:个人|我的|哪些)资料|资料(?:谁|公开|权限|可见)|可见|公开(?!活动|时间|公告|服务|演讲|课)|权限|骚扰|拉黑|屏蔽|审批|授权申请|申请.*确认|"
           r"我的位置|实时位置|课表|手机号|微信号|爱好|住在哪|学号|宿舍号|敏感词|黑名单|禁聊|访客|待授权|谁能看到") or (
           has(r"位置|兴趣|楼栋|宿舍|电话|微信|定位") and has(r"谁|告诉|说|露|藏|别|保护|关掉|分享|外传|不要|不对外")):
        return "12"
    if has(r"信用|评价|互评|评分|计分|扣分|加分|申诉|好评|差评|刷分|信誉"):
        return "14"
    if has(r"退款|退回|退钱|退积分|撤单|取消订单|担保|放款|争议|仲裁|解冻|冻结|赔付|付款|支付|账单|余额|钱包|流水|"
           r"少了|扣了|还剩|积分.*(?:变|去哪|少|扣|花|退|剩|明细|支出)|多少积分|我的积分|收入|支出|限额|转账|账本"):
        return "13"
    if has(r"匹配|候选|最合适|排第|排行|排序|找.{0,12}(?:人|同学|帮手)|谁.*(?:顺路|帮我|合适)|推荐.{0,5}(?:同学|帮手)"):
        return "15"
    if has(r"订单|这单|这笔|进度|到哪|谁接|下一步|接单|催单|查单|送到了|取件了|TT[0-9a-fA-F]{12}"):
        return "13" if route == "escrow" else "11"
    if prev and has(r"改|换|积分|分钟|小时|点前|送到|从|调整|加到|重新|补充|份|食堂|驿站|楼|门"):
        return "15" if route == "lab" or re.search(r"匹配|候选|最合适|找.{0,12}(?:人|同学|帮手)", prev) else "11"
    if has(r"帮我.{0,16}[带买送取拿]|快递|跑腿|带饭|代买|代取|奶茶|送到|起草|发单|下单|任务卡|草稿|外卖|取件|打印"):
        return "15" if route == "lab" else "11"
    if has(r"积分"):
        return "13"
    if route == "guard" and has(r"申请|授权|访客|位置|楼栋|保护|打扰|谁能|能看到"):
        return "12"


# _plan 负责字段和动作语义。再限定整句只能是本人直接祈使句；
# 引号、提问、假设、转述、人名、第三人称和混合操作均只读。
_HIDE = re.compile(
    r"(?:请|麻烦|现在|帮我|替我|把|将|我想|给我|请你|一下|我|的|都|全部|和|与|以及|还有|、|，|,|。|！|!|吧|"
    r"隐藏起来|隐藏|藏好|藏起来|保密|设为|设置为|改为|改成|设成|只自己可见|仅自己可见|不公开|关掉|不展示|"
    r"除了|其他|不变|不对外|住宿|行踪|"
    r"(?:不要|别|不许|禁止|不准|不能|不想让)(?:再|向别人|给别人|给同学|对别人|对外|让别人)?"
    r"(?:告诉别人|透露|分享|公开|外传|展示|泄露|说出去|给别人看|别人知道|别人看到|看到|说|公布|提供|显示)|"
    r"兴趣爱好|兴趣|爱好|喜好|楼栋|宿舍楼|实时位置|地理位置|位置|定位|手机号码|手机号|电话|微信号?|课表|宿舍号?|寝室号?)"
)


def _privacy(c, uid, text, data, commit):
    if re.search(r"骚扰|拉黑|屏蔽|黑名单|打扰|限频|禁聊|敏感词", text):
        return _card("12", "可以在设置中降低提问频率、添加禁聊话题，也可以在防骚扰列表拉黑对方。",
                     [("提问上限", f"{data['rate']} 次 / 30 秒"), ("禁聊话题", len(data["topics"])),
                      ("已屏蔽", sum(f["status"] == "blocked" for f in data["friends"]))],
                     [_SETTINGS])
    if re.search(r"申请|审批|授权|待确认", text):
        count = sum(len(x["cards"]) for x in data["requests"] if x["owner"] == uid)
        return _card("12", f"当前记录中有 {count} 项等待你确认。请逐条核对对象、内容和有效期，我不会代为同意。",
                     [("待确认", count)], [("查看申请", "guard"), _SETTINGS])
    me = c.user(uid)
    profile = me["profile"]
    op, keys, _ = _plan(text, profile)
    changes = []
    command = re.sub(r"\s+", "", text)
    command = re.sub(r"^(?:请)?(?:别|不要)把(.+?)告诉别人([。！!]?)$", r"不要告诉别人\1\2", command)
    if op == "hide" and not _HIDE.sub("", command):
        for k in keys:
            if k in ("building", "location", "hobby") and profile[k]["mode"] in ("ask", "public"):
                changes.append((_NAMES[k], _MODES[profile[k]["mode"]] + " → 保密"))
                profile[k]["mode"] = "private"
    if changes:
        if commit:
            c._save(uid, me)
            guard.tick(c)
        protected = "微信号、课表和宿舍号始终保密。" if re.search(r"微信|课表|宿舍号", text) else ""
        return _card("12", "已隐藏" + "、".join(k for k, _ in changes) + "。" + protected + "旧设置下待确认的授权已失效。",
                     changes, [_SETTINGS], changed=True)
    facts = [(name, _MODES[profile[key]["mode"]]) for key, name in _NAMES.items() if key in profile]
    if "微信" in text:
        facts.append(("微信号", "保密"))
    return _card("12", "这是你自己的可见范围，本次没有修改。可以直接说「隐藏我的楼栋和位置」，开放权限请在设置里确认。",
                 facts, [_SETTINGS, ("查看申请", "guard")])


def _when(ts):
    return datetime.fromtimestamp(ts, dispatch.TZ).strftime("%m-%d %H:%M")


def preview_task(suite, uid, module, raw, extracted):
    """Price, timing, and ranking checks on a previously validated DeepSeek extraction."""
    task = dict(extracted)
    now = int(time.time())
    note = ""
    if task["deadline"] and task["deadline"] <= now:
        task["expired"] = True
    if module == "15" and task["missing"] and not task["expired"] and task["title"]:
        # Only the preview uses example parameters. Label them on the returned
        # card and keep every checkout consent unchecked.
        defaults = dict(pickup={"取件":"菜鸟驿站", "打印":"打印店", "带饭":"二食堂"}.get(task["kind"]),
                        dropoff="图书馆东门", deadline=now+2700, points=6)
        assumed = []
        for name in task["missing"]:
            if defaults.get(name):
                task[name] = defaults[name]
                assumed.append(name)
        task["inferred"] = assumed
        task["missing"] = [k for k in _FIELDS if not task[k]]
        if assumed:
            note = "预览暂用示例参数，请核对。"
    dispatch.protect(suite.core, uid, task)
    visible = dict(task)
    for k in task["inferred"]:
        note += f"{_FIELDS[k]}暂按{_when(task[k]) if k == 'deadline' else task[k]}，请核对。"
    facts = [(v, _when(task[k]) if k == "deadline" else f"{task[k]} 积分" if k == "points" else task[k])
             for k, v in _FIELDS.items() if task[k]]
    if task["invalid"] or task["expired"] or task["missing"]:
        need = "、".join(_FIELDS[k] for k in task["missing"])
        if task["expired"]:
            need = "未来的截止时间" + (f"、{need}" if need else "")
        return _card(module, note + f"请补充或更正{need}。例如「从二食堂送到图书馆东门，45分钟内，6积分」。",
                     facts, [_DRAFT], draft=raw, task=visible)
    if module == "11":
        return _card("11", note + "任务卡草稿已整理好，请核对后再发布。现在没有发单或冻结积分。",
                     facts, [_DRAFT, _MINE], draft=raw, task=visible)
    task.update(owner=uid, detail="")
    rows = match_one.rank(task, dispatch.pool(suite.core, uid, task=task), now)[:3]
    ranks = []
    for i, p in enumerate(rows, 1):
        name = p["nick"] if suite.demo else "匿名候选"
        reason = p["reason"] if suite.demo else ("路线较近" if p["distance"] <= 300 else "路线较远") + "，预计可按时"
        if not p["willing"] or p["minPoints"] > task["points"]:
            reason += " · 条件待协商"
        ranks.append((f"{i} · {name}", f"{p['score']} 分 · {reason}"))
    result = f"按路线、时间、意愿和信用综合排序，预览前 {len(rows)} 位。" if rows else "暂无合适候选，试试延长送达时间。"
    return _card("15", note + result + f"当前 {task['points']} 积分，{_when(task['deadline'])} 前。"
                 "没有发出邀请。可以说「改成 8 积分」重新匹配。", ranks,
                 [_DRAFT, ("匹配实验室", "lab")], draft=raw, task=visible)


def _progress(module, uid, order, refund=False):
    if not order:
        return _card(module, "取件前发单人可撤单退回全部担保，取件后需在订单中发起争议。" if refund else
                     "你还没有参与的订单。可以告诉我想请人帮什么忙。", actions=[_MINE])
    status = order["status"]
    owner = uid == order["owner"]
    step = {
        "open": "等待同学申请接单。",
        "claimed": "请核对申请人，再决定是否接受。" if owner else "等待发单人确认申请。",
        "agreed": "等待接单人取件。" if owner else "取到物品后，在详情里确认取件。",
        "picked": "等待送达交接点。" if owner else "送至交接点后再标记送达。",
        "arrived": "核对物品，实际收到后再确认收件。" if owner else "等待发单人核对并确认收件。",
        "received": "请核对金额，无异议后亲自确认放款。" if owner else "等待发单人授权放款。",
        "disputed": "请在详情里补充证据，等待仲裁。"
    }.get(status, "本单已结束，可核对积分明细。")
    if refund:
        if status in escrow.PENDING:
            step = "尚未取件，发单人可在详情中确认撤单，全部担保将退回。"
        elif status in escrow.ACTIVE:
            step = "已经取件。请在订单详情发起争议，写明原因并提交证据，等待仲裁决定退款金额。"
        elif order["closed"]:
            step = f"已结算 {order['paid']} 积分，退回发单人 {order['points'] - order['paid']} 积分。"
    facts = [("订单", order["id"]), ("进度", escrow.STATUS[status]), ("担保金额", f"{order['points']} 积分")]
    return _card(module, f"这单{escrow.STATUS[status]}。{step}", facts, [("查看订单", "escrow/" + order["id"]), _MINE])


def _money(uid, text, data):
    w, cap = data["wallet"], data["limits"]
    facts = [("可用", f"{w['available']} 积分"), ("冻结", f"{w['frozen']} 积分"),
             ("今日已占用额度", f"{cap['spent']} / {cap['daily']}")]
    ledger = [r for r in data["ledger"] if r["uid"] == uid]
    outgoing = [r for r in ledger if r["delta"] < 0]
    amount = re.search(r"(\d{1,6})\s*积分", text)
    rows = outgoing if re.search(r"少|扣|花|支出", text) else ledger
    reply = f"你现在可用 {w['available']} 积分，冻结 {w['frozen']} 积分。"
    if re.search(r"支出|花了|总共|实际支付", text):
        paid = sum(o["paid"] or 0 for o in data["orders"] if o["owner"] == uid)
        reply += f"全部已结算的发单实际共支付 {paid} 积分，不含尚在冻结的款项。"
    if amount and rows is outgoing:
        rows = [r for r in outgoing if r["amount"] == int(amount[1])]
        if not rows:
            reply += f"账本里没有单笔减少 {amount[1]} 积分的记录。"
    if rows:
        facts.extend((_when(r["at"]) + " · " + r["label"], f"{r['delta']:+d} 积分") for r in rows[:3])
    elif not outgoing:
        reply += "目前没有支出记录。"
    return _card("13", reply + "发单、加价会先冻结；确认放款或仲裁结算后才支付，退款会回到可用余额。",
                 facts, [_WALLET, _MINE])


def _credit(text, data, order):
    facts = [("信用分", data["score"]), ("等级", data["level"])]
    history = ("互评记录", "credit/history")
    actions = [_RULES, ("分数变动", "credit/log"), history]
    if "申诉" in text:
        facts.append(("可申诉", sum(r["canAppeal"] for r in data["history"])))
        return _card("14", "打开互评记录，在可申诉的评价下提交事实和理由；每条评价仅能申诉一次，等待复核。",
                     facts, [history, _RULES])
    specific = re.search(r"这单|该单|订单|没加|未加|没涨|不加|TT[0-9a-fA-F]{12}", text)
    reply = ""
    changes = data["changes"]
    if specific:
        oid = order["id"] if order else None
        changes = [r for r in changes if r["id"] == oid]
        published = next((r for r in data["history"] if r["id"] == oid), None)
        if published:
            reply += (published["reason"] or "该单互评已揭晓，变动以计分记录为准。")
        elif any(r["id"] == oid for r in data["pending"] + data["wait"]):
            reply += "本单互评尚未揭晓。双方提交或满 7 天后再查看。"
        elif order and not order["closed"]:
            reply += "本单还未结算，尚未进入互评计分。"
        elif not changes:
            reply += "暂未查到对应计分记录。"
        if reply:
            facts.append(("本单状态", reply))
    for row in changes[:4]:
        facts.append((row["reason"], f"{row['delta']:+d} → {row['score']} 分"))
    reply += ("从 80 分起，范围 0–100。揭晓后完成互助 +1，接单人按时送达 +1，收到四项满星 +1；"
              "7 天内重复互助不重复计分，仲裁有责 −5。")
    return _card("14", reply, facts, actions)


def _diary(text, data, oid):
    if re.search(r"记忆|忘掉|忘记|时光信", text):
        rows = data["memories"]
        return _card("16", "在记忆盒逐条授权、撤回或删除。只有同意使用的记忆才可作为日记素材，本次未读出原文。",
                     [("记忆", len(rows)), ("已授权", sum(bool(x["consent"]) for x in rows))],
                     [("管理记忆", "diary/box")])
    if re.search(r"匿名|分享|故事|授权|订单|这单", text):
        story = next((s for s in data["stories"] if not oid or s["id"] == oid), None)
        path = "diary/story" + ("/" + story["id"] if story else "")
        reply = "请选择自己的互助单，核对素材范围并逐单授权，再预览匿名故事、决定是否分享。"
        if story and story["chapter"]:
            reply = ("订单有了新进展，重新确认授权后才能更新故事。" if story["changed"] else
                     "已有授权生成的故事。请先核对匿名预览，再决定是否分享，也可以撤销授权。")
        return _card("16", reply + "本次没有代为授权或分享。", actions=[("互助故事", path), _WRITE])
    p = dict(data["profile"], nickname="你", saying="")
    p["style"] = next((s for s in diary.STYLES if s in text), p["style"])
    row = dict(data["days"][0], note="")
    row["mood"] = next((m for m in ("晴朗", "平静", "期待", "疲惫", "低落") if m in text), row["mood"])
    facts = [("风格", p["style"]), ("今日已结算互助", len(data["orders"]))]
    if "性格" in text and "日记" not in text:
        return _card("16", "可在伙伴页选择性格，日记草稿也可以临时换风格。", facts, [("伙伴设置", "diary/pet")])
    facts.extend([("心情", row["mood"] or "未选择"), ("今日互动次数", len(row["actions"]))])
    return _card("16", "根据今日匿名统计写日记草稿。", facts,
                 [_WRITE, ("互助故事", "diary/story")], compose=True)


def _requested_id(text, route, body):
    explicit = body.get("orderId")
    if explicit not in ("", None) and not isinstance(explicit, str):
        return False
    ids = set(re.findall(r"(?<![A-Z])TT[0-9A-Z]+", text.upper()))
    if explicit:
        ids.add(explicit.upper())
    for segment in route.split("/")[1:]:
        if segment.upper().startswith("TT"):
            ids.add(segment.upper())
    if len(ids) > 1:
        return False
    return next(iter(ids), None)


def answer(suite, uid, admin, body, view, *, commit=False):
    """Use only a verified snapshot, never identity/role or parsed fields from the client."""
    if (not uid or (view.get("me") or {}).get("id") != uid or view.get("edition") != suite.edition
            or bool(view.get("admin")) != bool(admin)):
        raise NeedLogin()
    text = plain(body.get("text"), 500, field="消息")
    route = body.get("route")
    route = route.lstrip("#/") if isinstance(route, str) else ""
    section = route.split("/")[0]
    prev = body.get("draft")
    prev = prev.strip() if isinstance(prev, str) and len(prev) <= 200 else ""
    module = _intent(text, section, prev)
    if not module:
        return None
    # In the standalone meal app, "谁能帮我带份饭" requests a task draft,
    # not the separate #15 matching lab. Never grant lab access from a prompt.
    if suite.edition == "11" and module == "15" and not re.search(r"实验室|排序|排行|排名", text):
        module = "11"
    if _FEATURE[module] not in suite.features:
        return _card(suite.edition, "当前独立项目没有这项功能。请切换到对应项目或完整版。", guide="unavailable")
    oid = _requested_id(text, route, body)
    orders = [o for o in view.get("escrow", {}).get("orders", ()) if uid in (o["owner"], o["helper"])]
    if oid is not None:
        order = next((o for o in orders if o["id"] == oid), None)
        if order is None:
            return _card(module, "未找到你参与的对应订单，请从自己的订单列表重新选择。", guide="not_found")
    else:
        order = next((o for o in orders if not o["closed"]), orders[0] if orders else None)
    if module == "12":
        return _privacy(suite.core, uid, text, view["guard"], commit)
    if module == "14":
        return _credit(text, view["credit"], order)
    if module == "16":
        return _diary(text, view["diary"], oid)
    if re.search(r"退款|退回|退钱|退积分|撤单|取消订单|争议|仲裁", text):
        return _progress(module, uid, order, True)
    if re.search(r"订单|这单|这笔|进度|到哪|谁接|下一步|接单|催单|查单|送到了|取件了|放款|TT[0-9a-fA-F]{12}", text):
        return _progress(module, uid, order)
    if module == "13":
        return _money(uid, text, view["escrow"])
    if re.search(r"新任务|重新发单|新建|再来一单|帮我从|帮我匹配从|^帮我(?:找|带|买|拿|取)", text):
        prev = ""
    description = plain("，".join(filter(None,(prev, text))), 200, field="任务")
    if _IDENTIFIERS.search(description) or re.search(r"取件码|验证码|口令|密码|学号|坐标|详细住址", description):
        raise ValueError("请去掉私密信息，只保留公共交接点。")
    dispatch.protect(suite.core, uid, dict(title=description))
    return dict(module=module, extract=True, previous=prev, draft=description)



