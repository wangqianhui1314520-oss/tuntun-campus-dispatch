"""校园互助统一匹配。保留 #15 智能匹配终版的四维公式，适配 #11 同学档案。

仅负责生成草稿、排序与预审，不广播，不代替主人做接单决定，也不写账。
"""

import hashlib
import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path

from language_one import MAP, SHANGHAI, canonical, kind_of, parse


DEFAULT_WEIGHTS = (35, 25, 25, 15)  # 路线、时间、意愿、信用
PICKUP_RADIUS = 300  # 米；与演练每轮扩大半径一致
SERVICE = {"带饭": 5, "取件": 3, "打印": 4, "借物": 2, "其他": 2}
_PEOPLE = json.loads(Path(__file__).with_name("classmates.json").read_text("utf-8"))


def students():
    """每次返回独立副本，供沙盒账户绑定。展示名、偏好与坐标均为虚构。"""
    return [dict(p, nick=p["name"], style=p["trait"],
                 likes=list(p["likes"]), places=list(p["places"])) for p in _PEOPLE]


def weight_sum(weights):
    # 设置页要求总和 100；兼容演练接口传入 [0, 0, 1, 0] 等相对权重。
    if (not isinstance(weights, (list, tuple)) or len(weights) != 4
            or not all(type(x) in (int, float) and 0 <= x <= 100 for x in weights)
            or not sum(weights)):
        raise ValueError("请设置四项非负权重，合计须大于零")
    return sum(weights)


def score(walk, delivery, detour, spare, will, credit, weights):
    """按已扣除等待、取送路程与服务时间的余量评分。距离用米，时间用分钟。

    不可按时送达的人应先由调用方排除。缺少原目的地时传入 detour=None，
    此时只评估到取点的距离，不把未知路线当成零绕行。
    """
    denominator = weight_sum(weights)
    values = [walk, delivery, spare, will, credit]
    if detour is not None:
        values.append(detour)
    if (not all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in values)
            or will > 100 or credit > 100):
        raise ValueError("距离、时间余量须非负，意愿和信用须在 0 到 100 之间")

    # 300 米处接近度减半；相同绕路对短单影响更大，但不让超短单放大误差。
    proximity = 100 / (1 + walk / PICKUP_RADIUS)
    route = proximity
    if detour is not None:
        directness = 100 / (1 + detour / max(PICKUP_RADIUS, delivery))
        route = 0.45 * proximity + 0.55 * directness

    # 刚好赶上仍可候选；前 5 分钟缓冲提升 40 分，其后收益递减。
    timing = 20 + 80 * spare / (spare + 5)
    parts = [round(x) for x in (route, timing, will, credit)]
    total = sum(part * weight for part, weight in zip(parts, weights)) / denominator
    return parts, round(total, 2)


_WINDOW = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)\s*[-~—至]\s*([01]?\d|2[0-4]):([0-5]\d)")


def _arrival(free, now, due, seconds):
    """按循环空闲时段计算最早可送达时间，支持跨夜；未知时段不冒充空闲。"""
    if not free or free in ("全天", "全天可用", "随时", "在线", "00:00-24:00"):
        return (now + seconds, (due-now-seconds)//60) if now + seconds <= due else None
    if not isinstance(free, str):
        return None
    windows = []
    for start_h, start_m, end_h, end_m in _WINDOW.findall(free):
        start = int(start_h)*3600 + int(start_m)*60
        end = int(end_h)*3600 + int(end_m)*60
        if end > 86400 or start == end:
            continue
        windows.append((start, end + (86400 if end < start else 0)))
    midnight = datetime.fromtimestamp(now, SHANGHAI).replace(hour=0,minute=0,second=0,microsecond=0)
    # 只需检查上一天跨夜、今天和明天最早的可行班次。
    for day in (-1, 0, 1):
        base = int((midnight + timedelta(days=day)).timestamp())
        for start, end in sorted(windows):
            eta = max(now, base+start) + seconds
            spare = (min(due, base+end)-eta)//60
            if spare >= 0:
                return eta, spare
    return None


def _screen(p, quantity, points, will):
    # 预审只判断是否可询问，真实接单仍要求受邀方本人的确认。
    if points < p.get("minPoints", 1):
        return False, "未达到主人设置的最低互助积分"
    if quantity > p.get("capacity", 3):
        return False, "超出主人愿意代带的份数"
    if not p.get("willing", True) or will < 60:
        return False, "这次不符合主人的互助偏好"
    return True, "初筛通过，待主人确认"


def simulate_owner(task, p, now):
    """仅 #15 单独演练：复用 #15 engine._receipt 的回执模型，预审和主人决定分开。

    输入为本轮已邀请的单个排序结果；不取排名或其他同学响应作为种子。
    不调用账号/下单接口；正式互助单的接单决定始终来自受邀账号。
    """
    if not p.get("willing") or task.get("deadline", 0) <= now:
        return False
    if not p.get("arrival") or p["arrival"] > task["deadline"]:
        return False
    ident = p.get("id") or p.get("handle") or p.get("uid") or p.get("nick")
    # 同样的虚构同学、任务、起止时刻（精确到分）产生相同选择，便于逐单复核。
    seed = [task.get("title"), task.get("pickup"), task.get("dropoff"), task.get("points"),
            now//60, task["deadline"]//60, ident]
    digest = hashlib.sha256(json.dumps(seed, ensure_ascii=False).encode()).digest()
    delay = int.from_bytes(digest[:4], "big") % 120 + 1
    yes = int.from_bytes(digest[4:8], "big") / 2**32 < p["parts"][2] / 100
    return delay <= 90 and now + delay < task["deadline"] and yes


def rank(task, candidates, now):
    """返回新候选列表，保留 uid、handle 等业务字段。由调用方再限每轮至多 3 席。"""
    if not isinstance(task, dict):
        raise ValueError("请先核对任务卡。")
    due = task.get("deadline")
    if type(due) is not int or due <= now:
        return []
    title = str(task.get("title") or "")
    points = task.get("points")
    if not title or not task.get("pickup") or not task.get("dropoff"):
        return []
    if type(points) is not int or not 1 <= points <= 50:
        return []
    kind = task.get("kind") if task.get("kind") in SERVICE else kind_of(title)
    amount = re.search(r"[×xX*]\s*(\d+)|(\d+)\s*[份碗杯盒]", title)
    quantity = int(amount[1] or amount[2]) if amount else 1
    pickup, dropoff = canonical(task["pickup"]), canonical(task["dropoff"])
    # 自填但未在虚构地图标注的地点，只提供明确标注的校园中心粗估。
    def distance(a, b):
        return math.ceil(math.dist(MAP.get(a, (300, 0)), MAP.get(b, (300, 0))))
    trip = distance(pickup, dropoff)
    seen, rows = set(), []
    for source in candidates:
        uid = source.get("uid") or source.get("id") or source.get("handle") or source.get("nick")
        if not uid or uid in seen or uid == task.get("owner"):
            continue
        seen.add(uid)
        # 用户可修改昵称，绝不能仅按重名给其他账号套用虚构画像。
        p = source
        if not p.get("enabled", True) or not p.get("online", True) or p.get("busy"):
            continue
        credit, will = p.get("credit", 80), p.get("will", 75)
        if not (type(credit) in (int, float) and 0 <= credit <= 100 and
                type(will) in (int, float) and 0 < will <= 100):
            continue
        start = canonical(p.get("start")) or canonical(p.get("building"))
        end = canonical(p.get("end"))
        walk = distance(start, pickup)
        detour = (max(0, walk+trip+distance(dropoff, end)-distance(start, end))
                  if end and start and pickup and dropoff else None)
        minutes = math.ceil(walk/75) + SERVICE[kind] + math.ceil(trip/75)
        window = _arrival(p.get("free"), now, due, minutes*60)
        if not window:
            continue
        eta, slack = window
        liked = kind in p.get("likes", ())
        will = min(100, will + 15 * liked)
        parts, total = score(walk, trip, detour, slack, will, credit, DEFAULT_WEIGHTS)
        ok, note = _screen(p, quantity, points, will)
        when = datetime.fromtimestamp(eta, SHANGHAI)
        clock = when.strftime("%H:%M" if when.date() == datetime.fromtimestamp(now, SHANGHAI).date()
                               else "%m-%d %H:%M")
        approx = "" if start and pickup and dropoff else "校园中心粗估 · "
        route = f"距取点 {walk} 米" if walk else "已在取点"
        if detour is not None:
            route += f"，绕行 {detour} 米" if detour else "，无需绕行"
        reason = (f"{approx}{route} · 预计 {clock} 送达，余 {slack} 分钟 · "
                  f"{'偏好' + kind + '，' if liked else ''}意愿 {parts[2]} · 互助信用 {parts[3]}")
        rows.append(dict(source, score=total, parts=parts, reason=reason, willing=ok,
                         screen=note, distance=walk, eta=clock, arrival=eta))
    return sorted(rows, key=lambda r: (-r["score"], r["arrival"], r["distance"],
                                        str(r.get("uid") or r.get("id") or r.get("nick"))))
