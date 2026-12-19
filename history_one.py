"""Reproducible #14 replay in a throwaway database; never a source of live credit.

Only the local demo calls seed(). Persist one small manifest and paged evidence.
Neither live identities nor wallets are copied into or out of the experiment.
"""
from contextlib import closing
from datetime import datetime, timezone, timedelta
import json
import sqlite3
from types import SimpleNamespace

import credit
import escrow

VERSION = 1
PAGE = 10
START = int(datetime(2026, 10, 1, 8, tzinfo=timezone(timedelta(hours=8))).timestamp())
TITLES = ("带一份热干面", "代还图书", "取回文印资料", "送社团海报",
          "带一份午餐", "取羽毛球拍", "送还雨伞", "取实验讲义")
LABELS = {"normal": "按时完成", "late": "迟到完成", "cancel": "撤单", "refund": "仲裁全退",
          "pair": "高频互助", "burst": "集中好评", "ring": "关联闭环"}


def _scenarios():
    # 64 people with distinct pairs. Interleave 320 on time, 50 late,
    # 40 cancelled and 30 refunded. No normal user receives 3 highs in 24h.
    for i in range(440):
        q, r = divmod(i, 32)
        a, b = f"U{r+1:02}", f"U{33+(q+r)%32:02}"
        k = i*93 % 440
        if k < 320:
            yield a, b, "normal", None, 5 if i % 3 == 0 else 4, 4
        elif k < 370:
            yield a, b, "late", None, 3, 4
        elif k < 410:
            # Half cancelled before both had agreed: nobody is penalised.
            yield a, b, "cancel", (None, a, None, b)[k % 4], 0, 0
        else:
            yield a, b, "refund", (None, a, b)[k % 3], 0, 0

    # These 60 *orders* include the precursors of a match. The detector,
    # never these scenario names, decides how many alerts actually fire.
    for i in range(20):
        a, b = f"P{i//4}A", f"P{i//4}B"
        if i % 2:
            a, b = b, a
        yield a, b, "normal", None, 5, 5
    for i in range(20):
        yield f"B{i//4}{i%4}", f"B{i//4}X", "normal", None, 5, 4
    for i in range(20):
        # Six complete cycles plus a two-edge control (must not be flagged).
        g = f"R{i//3}"
        yield g+"ABC"[i%3], g+"BCA"[i%3], "normal", None, 5, 4


def _simulate(db):
    """Feed synthetic close events into the actual scoring & review engine."""
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    core = SimpleNamespace(db=db)
    db.execute("CREATE TABLE users(id TEXT PRIMARY KEY)")
    escrow.setup(core)
    credit.setup(core)
    roster, rows = set(), []
    for i, (owner, helper, mode, responsible, left, right) in enumerate(_scenarios(), 1):
        oid, at = f"S{i:03}", START + 10800*i
        title = TITLES[(i-1) % len(TITLES)]
        people = (owner, helper)
        for pid in people:
            if pid not in roster:
                db.execute("INSERT INTO users VALUES(?)", (pid,))
                roster.add(pid)
        before = {pid: credit._score(db, pid) for pid in people}
        paid = 6 if left else 0
        late = mode == "late"
        due = at-660 if late else at+300
        status = {"refund": "refunded", "cancel": "cancelled"}.get(mode, "settled")
        fault = responsible if mode == "refund" else None
        # The fixture contains order facts only, not a second running escrow.
        db.execute("""INSERT INTO escrow_orders(id,owner,helper,title,detail,pickup,dropoff,
                 points,status,created,updated,deadline,closed,paid,fault,arrived,request)
                 VALUES(?,?,?,?,'','模拟取件点','模拟交接点',6,?,?,?,?,?,?,?,?,?)""",
                   (oid, owner, helper, title, status, at-1800, at, due, at, paid,
                    fault, at-60 if paid else None, oid))
        if mode != "cancel" or responsible:
            escrow._event(db, oid, owner, "accept", "", at-1200)
        if mode == "cancel":
            escrow._event(db, oid, responsible or owner, "cancel", "", at)
        credit._collect(db, at)
        for pid, stars in zip(people, (left, right)):
            if stars:
                credit._submit(db, pid, False, "rate", dict(id=oid, stars=[stars]*4), at+10)
        logs = []
        for pid, received in zip(people, (right, left)):
            changes = [dict(r) for r in db.execute(
                "SELECT delta,reason FROM cr_log WHERE uid=? AND id=? ORDER BY seq", (pid, oid))]
            logs.append(dict(person=pid, before=before[pid], after=credit._score(db, pid),
                             changes=changes, received=received or None))
        flags = [dict(kind=r["kind"], reason=r["reason"], target=r["target"],
                      related=json.loads(r["related"])) for r in db.execute(
                          "SELECT * FROM cr_case WHERE id=? ORDER BY seq", (oid,))]
        outcome = LABELS[mode]
        if mode == "cancel":
            outcome += f" · {responsible} 确认后退出" if responsible else " · 确认前退出"
        if mode == "refund":
            outcome += f" · {responsible} 有责" if responsible else " · 双方无责"
        rows.append(dict(id=oid, title=title, at=at, mode=mode, outcome=outcome,
                         flags=flags, participants=logs))

    cards = [credit.card(core, pid) for pid in sorted(roster)]
    totals = {k: sum(c[k] for c in cards) for k in ("fulfilled","committed","timely","deliveries")}
    counts = {k: sum(r["mode"] == k or any(x["kind"] == k for x in r["flags"])
                     for r in rows) for k in LABELS}
    return dict(version=VERSION, total=len(rows), pageSize=PAGE,
                users=len(roster), counts=counts, labels=LABELS,
                votes=db.execute("SELECT count(*) FROM cr_vote").fetchone()[0],
                flags=sum(len(r["flags"]) for r in rows),
                fulfillment=credit.percent(totals["fulfilled"], totals["committed"]),
                onTime=credit.percent(totals["timely"], totals["deliveries"]), **totals), rows


def summary(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cr_lab'").fetchone():
        return None
    row = db.execute("SELECT payload FROM cr_lab WHERE version=?", (VERSION,)).fetchone()
    return json.loads(row[0]) if row else None


def seed(core):
    """Called in the demo setup transaction; repeated launches use the snapshot."""
    db = core.db
    if summary(db):
        return
    with closing(sqlite3.connect(":memory:")) as scratch:
        info, rows = _simulate(scratch)
    db.execute("CREATE TABLE IF NOT EXISTS cr_lab(version INTEGER PRIMARY KEY,payload TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS cr_example(
              id TEXT PRIMARY KEY,mode TEXT NOT NULL,signal TEXT,payload TEXT NOT NULL)""")
    db.execute("DELETE FROM cr_example")
    db.executemany("INSERT INTO cr_example VALUES(?,?,?,?)",
        ((r["id"], r["mode"], r["flags"][0]["kind"] if r["flags"] else None,
          json.dumps(r, ensure_ascii=False)) for r in rows))
    db.execute("INSERT INTO cr_lab VALUES(?,?)", (VERSION, json.dumps(info, ensure_ascii=False)))


def sample(db, body):
    """Return only generated cases; never accept user, table, or real order IDs."""
    info = summary(db)
    if not info:
        raise ValueError("模拟复盘仅在本机体验库提供。")
    kind, page = body.get("kind", "all"), body.get("page", 1)
    if not isinstance(kind, str) or (kind != "all" and kind not in LABELS):
        raise ValueError("不存在这种样本分类。")
    count = info["counts"].get(kind, info["total"])
    pages = (count+PAGE-1)//PAGE
    if type(page) is not int or not 1 <= page <= pages:
        raise ValueError("请选择列表范围内的页码。")
    rows = db.execute("""SELECT payload FROM cr_example
                     WHERE ?='all' OR mode=? OR signal=? ORDER BY id LIMIT ? OFFSET ?""",
                      (kind, kind, kind, PAGE, (page-1)*PAGE))
    return dict(items=[json.loads(r[0]) for r in rows], page=page, pages=pages, count=count)

