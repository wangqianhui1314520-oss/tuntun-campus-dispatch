"""Order-scoped double-blind reviews. Caller holds Core.lock + one SQLite transaction.

Review windows never gate settlement. No rating or review-derived signal (even to
staff) is returned until both votes have arrived or the window has closed.
"""
import json
import re
import time
import unicodedata

DAY = 86400
WINDOW = 7 * DAY
LABELS = {"helper": ["准时送达", "物品完好", "沟通顺畅", "履行约定"],
          "owner": ["需求清晰", "及时交接", "及时确认", "沟通友善"]}
KINDS = {"appeal": "评价申诉", "pair": "高频互助", "burst": "集中好评", "ring": "关联闭环"}
RESULTS = {"clear": "保留评价", "void": "撤销评价", "abuse": "核实刷分"}


def setup(core):
    core.db.executescript("""
    CREATE TABLE IF NOT EXISTS cr_round(
      id TEXT PRIMARY KEY, owner TEXT NOT NULL, helper TEXT NOT NULL, title TEXT NOT NULL,
      closed INTEGER NOT NULL, due INTEGER NOT NULL, timely INTEGER, fault TEXT,
      eligible INTEGER NOT NULL, repeats INTEGER NOT NULL, published INTEGER,
      CHECK (owner <> helper));
    CREATE INDEX IF NOT EXISTS cr_by_owner ON cr_round(owner,helper,closed);
    CREATE INDEX IF NOT EXISTS cr_by_helper ON cr_round(helper,owner,closed);
    CREATE INDEX IF NOT EXISTS cr_due ON cr_round(due) WHERE published IS NULL;
    CREATE TABLE IF NOT EXISTS cr_vote(
      id TEXT NOT NULL REFERENCES cr_round(id), author TEXT NOT NULL, target TEXT NOT NULL,
      stars TEXT NOT NULL, total INTEGER NOT NULL CHECK(total BETWEEN 4 AND 20),
      text TEXT NOT NULL, created INTEGER NOT NULL, PRIMARY KEY(id,author),
      UNIQUE(id,target), CHECK(author<>target));
    CREATE INDEX IF NOT EXISTS cr_votes ON cr_vote(target);
    CREATE TABLE IF NOT EXISTS cr_case(
      seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES cr_round(id), target TEXT NOT NULL,
      kind TEXT NOT NULL, reason TEXT NOT NULL, created INTEGER NOT NULL, related TEXT NOT NULL,
      result TEXT, note TEXT, staff TEXT, decided INTEGER, UNIQUE(id,target,kind));
    CREATE INDEX IF NOT EXISTS cr_cases ON cr_case(target,id);
    CREATE TABLE IF NOT EXISTS cr_log(
      seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES cr_round(id), uid TEXT NOT NULL,
      effect TEXT NOT NULL, reason TEXT NOT NULL, delta INTEGER NOT NULL,
      score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100), created INTEGER NOT NULL,
      UNIQUE(uid,id,effect));
    CREATE INDEX IF NOT EXISTS cr_history ON cr_log(uid,seq);
    CREATE TRIGGER IF NOT EXISTS cr_no_log_rewrite BEFORE UPDATE ON cr_log
      BEGIN SELECT RAISE(ABORT,'credit ledger is append-only'); END;
    CREATE TRIGGER IF NOT EXISTS cr_no_log_remove BEFORE DELETE ON cr_log
      BEGIN SELECT RAISE(ABORT,'credit ledger is append-only'); END;
    """)


def _score(db, uid):
    row = db.execute("SELECT score FROM cr_log WHERE uid=? ORDER BY seq DESC LIMIT 1", (uid,)).fetchone()
    return row[0] if row else 80


def _write(db, oid, uid, effect, reason, step, now):
    old = _score(db, uid)
    value = max(0, min(100, old + step))
    if step != value - old:
        reason += "（分数已到边界）"
    db.execute("""INSERT INTO cr_log(id,uid,effect,reason,delta,score,created)
               VALUES(?,?,?,?,?,?,?) ON CONFLICT(uid,id,effect) DO NOTHING""",
               (oid, uid, effect, reason, value-old, value, now))


def _blocked(row, cases):
    if any(c["result"] in ("void", "abuse") for c in cases):
        return "评价已撤销"
    if row["repeats"]:
        return "7 天内重复互助，保留评价但不计分"
    if any(not c["result"] and c["kind"] != "appeal" for c in cases):
        return "异常关联待复核，暂缓计入星级与满星奖励"
    return ""


def _award(db, row, uid, now):
    oid = row["id"]
    if row["fault"] == uid:
        return  # Sole consequence: audited sanction already posted at close.
    cases = db.execute("SELECT * FROM cr_case WHERE id=? AND target=?", (oid, uid)).fetchall()
    if row["repeats"]:
        _write(db, oid, uid, "repeat", "7 天内重复互助，不重复计分", 0, now)
        return
    _write(db, oid, uid, "done", "完成互助", 1, now)
    if uid == row["helper"] and row["timely"]:
        _write(db, oid, uid, "timely", "按时送达", 1, now)
    if _blocked(row, cases):
        return
    if db.execute("SELECT 1 FROM cr_vote WHERE id=? AND target=? AND total=20", (oid, uid)).fetchone():
        _write(db, oid, uid, "star", "获得四项满星", 1, now)


def tick(core):
    _collect(core.db, int(time.time()))


def _collect(db, now):
    """Apply the same close/expiry rules to live and simulated order facts."""
    # Deterministic ties: in one offline batch, the first finalized order wins.
    rows = db.execute("""SELECT o.* FROM escrow_orders o LEFT JOIN cr_round r ON r.id=o.id
           WHERE r.id IS NULL AND o.status IN ('settled','refunded') AND o.closed IS NOT NULL
           AND o.helper IS NOT NULL AND o.helper<>o.owner ORDER BY o.closed,o.rowid""").fetchall()
    for o in rows:
        a, b, oid, at = o["owner"], o["helper"], o["id"], o["closed"]
        ok = int(o["status"] == "settled" and (o["paid"] or 0) > 0)
        repeats = db.execute("""SELECT count(*) FROM cr_round WHERE eligible AND closed>? AND closed<=?
                    AND ((owner=? AND helper=?) OR (owner=? AND helper=?))""",
                    (at-WINDOW, at, a, b, b, a)).fetchone()[0]
        timely = int(o["arrived"] <= o["deadline"]) if o["arrived"] is not None else None
        db.execute("INSERT INTO cr_round VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (oid, a, b, o["title"], at, at+WINDOW, timely, o["fault"], ok,
                    repeats, None if ok else at))
        if o["fault"] in (a, b):
            _write(db, oid, o["fault"], "fault", "订单仲裁确认有责", -5, now)
    for row in db.execute("SELECT * FROM cr_round WHERE published IS NULL AND due<=? ORDER BY due,rowid",
                          (now,)).fetchall():
        _publish(db, row, row["due"])


def _risk(db, row, vote, now):
    """One signal per vote. An anomaly triggers human review, never a penalty."""
    oid, a, b = row["id"], vote["author"], vote["target"]
    if row["repeats"] >= 2:
        refs = db.execute("""SELECT id FROM cr_round WHERE eligible AND closed>? AND closed<=?
            AND id<>? AND ((owner=? AND helper=?) OR (owner=? AND helper=?))
            ORDER BY closed DESC LIMIT 6""", (row["closed"]-WINDOW,row["closed"],oid,a,b,b,a))
        return "pair", f"7 天内双方已完成 {row['repeats']+1} 单，含互换角色。", [r[0] for r in refs]
    if vote["total"] < 19 or row["repeats"]:
        return None
    # Only published, eligible reviews can be linked, even for the staff console.
    high = """SELECT v.id,v.author,v.target FROM cr_vote v JOIN cr_round r ON r.id=v.id
              WHERE v.total>=19 AND NOT r.repeats AND v.id<>? AND r.published BETWEEN ? AND ?
              AND NOT EXISTS (SELECT 1 FROM cr_case c WHERE c.id=v.id AND c.target=v.target
                              AND c.result IN ('void','abuse'))"""
    links = db.execute(high+" AND v.target=?", (oid,now-DAY,now,b)).fetchall()
    if len({x["author"] for x in links}|{a}) >= 3:
        return "burst", "24 小时内至少 3 个不同账号给出 4.75 星以上好评。", [r[0] for r in links[-8:]]
    # A→B, B→C, C→A. A and B both voting on a single order is not a ring.
    args = (oid,now-WINDOW,now)
    ring = db.execute(f"""WITH h AS ({high}) SELECT x.id,y.id FROM h x JOIN h y ON y.author=x.target
                    WHERE x.author=? AND y.target=? AND x.id<>y.id LIMIT 1""", (*args,b,a)).fetchone()
    if ring:
        return "ring", "7 天内 3 个不同账号组成循环好评，需核对真实履约。", list(ring)
    return None


def _publish(db, row, now):
    oid = row["id"]
    if not db.execute("UPDATE cr_round SET published=? WHERE id=? AND published IS NULL", (now,oid)).rowcount:
        return
    for vote in db.execute("SELECT * FROM cr_vote WHERE id=?", (oid,)).fetchall():
        risk = _risk(db, row, vote, now)
        if risk:
            kind, reason, links = risk
            db.execute("""INSERT INTO cr_case(id,target,kind,reason,created,related)
                       VALUES(?,?,?,?,?,?)""", (oid, vote["target"], kind, reason, now, json.dumps(links)))
    for target in (row["owner"], row["helper"]):
        _award(db, row, target, now)


def _text(value, minimum=0):
    if not isinstance(value, str):
        raise ValueError("请填写文字说明。")
    s = " ".join(value.split())
    if not minimum <= len(s) <= 180 or any(unicodedata.category(ch) in ("Cc","Cf","Cs") for ch in s):
        raise ValueError(f"请填写 {minimum} 至 180 字的说明。")
    if re.search(r"(?i)\d{7}|https?://|sk-|@\w+\.|(?:取餐码|取件码|密码|验证码)\s*[为是:：]?\s*\d+", s):
        raise ValueError("评价与复核说明请勿填写联系方式、链接、长号码或取件码。")
    return s


def _resolve(db, uid, b, now):
    n, result = b.get("seq"), b.get("result")
    if type(n) is not int or not 1 <= n < 2**63 or not isinstance(result, str) or result not in RESULTS:
        raise ValueError("请选择有效的复核结论。")
    case = db.execute("SELECT * FROM cr_case WHERE seq=?", (n,)).fetchone()
    if not case or case["result"]:
        raise ValueError("工单不存在或已处理。")
    oid, target = case["id"], case["target"]
    row = db.execute("SELECT * FROM cr_round WHERE id=?", (oid,)).fetchone()
    if uid in (row["owner"], row["helper"]):
        raise ValueError("当事人请回避，由其他管理员处理。")
    if case["kind"] == "appeal" and result == "abuse":
        raise ValueError("普通评价申诉不可处罚。")
    note = _text(b.get("note"), 4)
    db.execute("UPDATE cr_case SET result=?,note=?,staff=?,decided=? WHERE seq=?", (result,note,uid,now,n))
    if result in ("void", "abuse"):
        # Reverse the actual earned bonus, never more (e.g. when already at 100).
        old = db.execute("SELECT delta FROM cr_log WHERE id=? AND uid=? AND effect='star'",
                         (oid, target)).fetchone()
        if old and old[0]:
            _write(db, oid, target, "reverse", "撤销失效满星奖励", -old[0], now)
        if result == "abuse":
            _write(db, oid, target, "abuse", "复核确认本人参与刷分", -15, now)
    else:
        _award(db, row, target, now)
    return {"seq": n}


def act(core, uid, admin, action, b):
    if action == "sample":
        from history_one import sample
        return sample(core.db, b)
    tick(core)
    return _submit(core.db, uid, admin, action, b, int(time.time()))


def _submit(db, uid, admin, action, b, now):
    if action == "resolve":
        if not admin:
            raise ValueError("仅运营管理员可处理。")
        return _resolve(db, uid, b, now)
    oid = b.get("id")
    row = db.execute("SELECT * FROM cr_round WHERE id=? AND eligible", (oid,)).fetchone() if type(oid) is str else None
    if not row or uid not in (row["owner"], row["helper"]):
        raise ValueError("仅本单双方可在实际放款后评价。")
    peer = row["helper"] if uid == row["owner"] else row["owner"]
    if action == "rate":
        if row["published"] is not None or now >= row["due"]:
            raise ValueError("本单已揭晓或评价期已结束。")
        if db.execute("SELECT 1 FROM cr_vote WHERE id=? AND author=?", (oid,uid)).fetchone():
            raise ValueError("每人每单只可提交一次。")
        stars = b.get("stars")
        if type(stars) is not list or len(stars)!=4 or any(type(s) is not int or not 1<=s<=5 for s in stars):
            raise ValueError("请为四项分别评 1 至 5 星。")
        db.execute("INSERT INTO cr_vote VALUES(?,?,?,?,?,?,?)",
                   (oid,uid,peer,json.dumps(stars),sum(stars),_text(b.get("text","")),now))
        revealed = db.execute("SELECT COUNT(*) FROM cr_vote WHERE id=?", (oid,)).fetchone()[0] == 2
        if revealed:
            _publish(db, row, now)
        return {"id":oid, "published":revealed}
    if action == "appeal":
        if row["published"] is None or not db.execute("SELECT 1 FROM cr_vote WHERE id=? AND target=?",
                                                      (oid,uid)).fetchone():
            raise ValueError("仅可申诉本人收到的已揭晓评价。")
        if db.execute("""SELECT 1 FROM cr_case WHERE id=? AND target=?
                         AND (kind='appeal' OR result IN ('void','abuse'))""", (oid,uid)).fetchone():
            raise ValueError("已提交申诉或该评价已被撤销。")
        db.execute("""INSERT INTO cr_case(id,target,kind,reason,created,related)
                   VALUES(?,?,'appeal',?,?,'[]')""", (oid,uid,_text(b.get("text"),4),now))
        return {"id": oid}
    raise ValueError("未知信用操作。")


def _rows(db, uid):
    return db.execute("""SELECT r.*,v.total,v.stars,v.text FROM cr_round r LEFT JOIN cr_vote v
          ON v.id=r.id AND v.target=? AND r.published IS NOT NULL
          WHERE r.eligible AND (r.helper=? OR r.owner=?) ORDER BY r.closed DESC,r.rowid DESC""",
          (uid,uid,uid)).fetchall()


def _cases(db, uid):
    result = {}
    for c in db.execute("SELECT * FROM cr_case WHERE target=? ORDER BY seq DESC", (uid,)):
        result.setdefault(c["id"], []).append(c)
    return result


def _failed(db, uid):
    """Count only terminal failures attributable to this participant.

    A cancelled application isn't a promise. A refund isn't necessarily a fault.
    Unsettled disputes and the innocent participant never accrue a failure.
    """
    return db.execute("""
        SELECT count(*) FROM escrow_orders o
        WHERE o.closed IS NOT NULL AND (o.owner=? OR o.helper=?) AND (
          (o.status IN ('settled','refunded') AND o.fault=?)
          OR (o.status IN ('cancelled','expired') AND o.helper IS NOT NULL
              AND EXISTS (SELECT 1 FROM escrow_events e WHERE e.id=o.id AND e.action='accept')
              AND ((o.status='expired' AND o.helper=?)
                  OR (o.status='cancelled' AND EXISTS (
                    SELECT 1 FROM escrow_events e WHERE e.id=o.id AND e.action='cancel' AND e.actor=?)))))
    """, (uid, uid, uid, uid, uid)).fetchone()[0]


def percent(n, d):
    """Round to the nearest integer percent, halves up; never impute missing data."""
    return (200*n+d)//(2*d) if d else None


def _profile(db, uid, rows, cases):
    score = _score(db, uid)
    level = next(label for low,label in [(95,"金牌互助达人"),(85,"靠谱伙伴"),(75,"普通伙伴"),
                                        (60,"待提升"),(0,"需要关注")] if score >= low)
    qualified = [r for r in rows if r["published"] and r["total"] and not _blocked(r,cases.get(r["id"],()))]
    kept = [r for r in rows if not r["repeats"] and r["fault"] != uid]
    committed = len(kept) + _failed(db, uid)
    fulfillment = percent(len(kept), committed)
    deliveries = [r["timely"] for r in kept if r["helper"] == uid and r["timely"] is not None]
    timely = percent(sum(deliveries), len(deliveries))
    avg = round(sum(r["total"] for r in qualified)/(4*len(qualified)),2) if qualified else None
    desc = [f"已完成 {len(rows)} 笔互助" if rows else "还没有完成的互助单"]
    if committed:
        desc.append(f"有效履约 {len(kept)}/{committed} 次，履约率 {fulfillment}%")
    if timely is not None:
        desc.append(f"有效送达 {len(deliveries)} 次，准时率 {timely}%")
    desc.append(f"{len(qualified)} 条有效评价，平均 {avg:g} 星" if avg else "暂未积累有效评价")
    stats = {}
    for role in LABELS:
        values = [json.loads(r["stars"]) for r in qualified if r[role] == uid]
        stats[role] = [round(sum(xs)/len(xs),2) for xs in zip(*values)] or [None]*4
    return dict(score=score,level=level,count=len(rows),rated=len(qualified),stars=avg,
                fulfillment=fulfillment,fulfilled=len(kept),committed=committed,
                deliveries=len(deliveries),timely=sum(deliveries),
                onTime=timely,summary="；".join(desc)+"。",stats=stats)


def card(core, uid):
    """In-app mutual aid only: aggregate facts, no messages or identities."""
    return _profile(core.db,uid,_rows(core.db,uid),_cases(core.db,uid))


def _vote(v):
    if not v or not v["total"]:
        return None
    return dict(stars=json.loads(v["stars"]), avg=v["total"]/4, text=v["text"])


def _queue(db, nick):
    items = []
    for c in db.execute("""SELECT c.*,r.helper,r.owner,r.title,v.stars,v.text,v.total
                           FROM cr_case c JOIN cr_round r ON r.id=c.id
                           JOIN cr_vote v ON v.id=c.id AND v.target=c.target
                           WHERE r.published IS NOT NULL ORDER BY c.result IS NULL DESC,c.seq DESC"""):
        peer = c["helper"] if c["owner"] == c["target"] else c["owner"]
        item = {k:c[k] for k in ("id","seq","kind","reason","created","result","note","decided","title")}
        item.update(label=KINDS[c["kind"]], target=nick(c["target"]), author=nick(peer),
                    role="owner" if c["owner"]==c["target"] else "helper",vote=_vote(c),
                    staff=nick(c["staff"]) if c["staff"] else "", related=json.loads(c["related"]))
        items.append(item)
    return items


def view(core, uid, admin):
    from history_one import summary
    db = core.db
    rows, cases = _rows(db,uid), _cases(db,uid)
    data = _profile(db,uid,rows,cases)
    names = {}
    def nick(key):
        if key not in names:
            names[key] = core.user(key)["nick"]
        return names[key]
    data.update(pending=[],wait=[],history=[],queue=_queue(db,nick) if admin else [],
                changes=[dict(x) for x in db.execute("""SELECT l.id,r.title,l.reason,l.delta,l.score,l.created
                       FROM cr_log l JOIN cr_round r ON l.id=r.id WHERE l.uid=? ORDER BY l.seq DESC""",(uid,))],
                labels=LABELS,results=RESULTS,lab=summary(db))
    mine = {v["id"]:_vote(v) for v in db.execute("SELECT * FROM cr_vote WHERE author=?", (uid,))}
    for r in rows:
        item = {k:r[k] for k in ("id","title","closed","due","published")}
        is_owner = uid == r["owner"]
        item.update(role="owner" if is_owner else "helper", peer=nick(r["helper"] if is_owner else r["owner"]),
                    mine=mine.get(r["id"]))
        if r["published"] is None:
            data["wait" if item["mine"] else "pending"].append(item)
            continue
        cs = cases.get(r["id"],[])
        appeal = next((c for c in cs if c["kind"]=="appeal"),None)
        removed = any(c["result"] in ("void","abuse") for c in cs)
        item.update(received=None if removed else _vote(r), reason=_blocked(r,cs),
                    canAppeal=bool(not removed and r["total"] and not appeal),
                    appeal={k:appeal[k] for k in ("result","reason","note")} if appeal else None)
        data["history"].append(item)
    return data
