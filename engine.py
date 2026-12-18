"""校园互助：可在工作台调整服务点和相对坐标（米）。"""
import re
import time

_MAP = {'一食堂': (0, 0), '图书馆': (300, 150), '菜鸟驿站': (600, 0),
        '三号宿舍': (300, -300), '二食堂': (750, 300), '教学楼': (150, 450),
        '打印店': (375, 225), '操场': (-300, 225), '校门': (900, -225),
        '一号宿舍': (0, -375), '二号宿舍': (150, -375), '超市': (525, -300)}
_KINDS = ('带饭', '取件', '打印', '借物', '其他')
_SERVICE = dict(zip(_KINDS, (5, 3, 4, 2, 2)))
_RULES = [('打印', r'打印|复印|印资料'), ('取件', r'快递|取件|拿件|取包裹|包裹|代领|拿包裹'),
          ('借物', r'借|求[个把支]'), ('带饭', r'带饭|带餐|打饭|买饭|饭|餐|奶茶|外卖|带.*吃')]


def _clock(m):
    return f'{m // 60:02d}:{m % 60:02d}'


def _minutes(s):
    if not isinstance(s, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', s):
        raise ValueError('时间格式应为 HH:MM')
    return int(s[:2]) * 60 + int(s[3:])


def defaults():
    places = list(_MAP)
    return dict(brand='豚豚搭子', places=places, coords=[list(_MAP[p]) for p in places], weights=[30, 25, 35, 10], limit=3)


def _places(cfg):
    ps = cfg.get('places') if isinstance(cfg, dict) else None
    if (not isinstance(ps, list) or len(ps) < 2 or
            not all(isinstance(x, str) and x.strip() for x in ps) or len(set(ps)) != len(ps)):
        raise ValueError('地点列表无效')
    return ps


_NUM = r'[零〇一二两三四五六七八九十\d]{1,3}'
_TIME = re.compile(rf'(凌晨|清晨|早上|早晨|早|上午|中午|下午|傍晚|晚上|晚间|晚)?\s*({_NUM})(?:[:：](\d{{1,2}})|[点时](半|一刻|三刻|{_NUM})?分?)')


def _number(s):
    s = s.translate(str.maketrans('零〇一二两三四五六七八九', '001223456789'))
    if '十' in s:
        a, b = s.split('十')
        return int(a or 1) * 10 + int(b or 0)
    return int(s)


def parse(text, cfg):
    places = _places(cfg)
    if not isinstance(text, str) or not text.strip():
        raise ValueError('请输入求助内容')
    kind = next((k for k, pattern in _RULES if re.search(pattern, text)), '其他')
    names = {p: p for p in places}
    for alias, p in [('驿站', '菜鸟驿站'), ('菜鸟', '菜鸟驿站'), ('快递站', '菜鸟驿站'),
                     ('一宿', '一号宿舍'), ('二宿', '二号宿舍'), ('三宿', '三号宿舍'),
                     ('1号宿舍', '一号宿舍'), ('2号宿舍', '二号宿舍'), ('3号宿舍', '三号宿舍'),
                     ('第一食堂', '一食堂'), ('第二食堂', '二食堂'), ('1食堂', '一食堂'),
                     ('2食堂', '二食堂'), ('复印店', '打印店')]:
        if p in places:
            names.setdefault(alias, p)
    start = end = ''
    loose = []
    for m in re.finditer('|'.join(map(re.escape, sorted(names, key=len, reverse=True))), text):
        p = names[m[0]]
        prefix = text[:m.start()].rstrip()
        if re.search(r'(?:从|(?<!送)(?<!带)去|起点[:：]?|途经)$', prefix):
            start = p
        elif re.search(r'(?:送到|送至|送往|送来|送回|送去|带去|带到|带回|拿到|拿回|到|至|给|终点[:：]?|→|->)$', prefix):
            end = p
        else:
            loose.append(p)
    for p in loose:
        if not start:
            start = p
        elif not end:
            end = p
    now = deadline = None
    matches = [m for m in _TIME.finditer(text)
               if not (m[0].strip() == '一点' and text[m.end():].startswith(('饭', '餐', '吃', '东西', '水')))]
    explicit = [bool(re.search(r'(?:现在|当前(?:时间)?|此刻|发起时间|\bnow)(?:是|为)?\s*[:：=]?\s*$',
                               text[:m.start()], re.I)) for m in matches]
    for i, m in enumerate(matches):
        period, h, mm, words = m.groups()
        hour = _number(h)
        minute = {'半': 30, '一刻': 15, '三刻': 45}.get(words)
        if minute is None:
            minute = _number(mm or words or '0')
        if (period in ('下午', '傍晚', '晚上', '晚间', '晚') and hour < 12) or (period == '中午' and 1 <= hour <= 3):
            hour += 12
        elif period == '凌晨' and hour == 12:
            hour = 0
        if hour > 23 or minute > 59:
            raise ValueError('时间超出范围')
        value = hour * 60 + minute
        if explicit[i] or (not any(explicit) and i == 0 and len(matches) > 1):
            now = value
        else:
            deadline = value
    inferred = []
    # 同时出现时刻和相对期限时，未标成「前」的单一时刻通常是发起时刻。
    relative = re.search(rf'(?:(?P<mins>{_NUM})\s*分钟?|(?P<hours>{_NUM})\s*个?小时|(?P<half>半个?小时)|(?P<quarter>一刻钟))\s*(?:[以之]?内|之后|后)', text)
    if relative and now is None and len(matches) == 1 and not text[matches[0].end():].lstrip().startswith('前'):
        now, deadline = deadline, None
    if now is None:
        now = _minutes(time.strftime("%H:%M"))
        inferred.append('发起时间')
    if relative:
        duration = (_number(relative['mins']) if relative['mins'] else
                    _number(relative['hours']) * 60 if relative['hours'] else
                    30 if relative['half'] else 15)
        deadline = min(deadline,now + duration) if deadline is not None else (now + duration)%1440
    if deadline is None:
        deadline = min(now + 30, 1439)
        inferred.append('截止时间')
    return dict(text=text, kind=kind, start=start, end=end, now=_clock(now), deadline=_clock(deadline), inferred=inferred)


