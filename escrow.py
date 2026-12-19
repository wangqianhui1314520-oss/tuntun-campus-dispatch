"""Sandbox-only, integer point holds. Caller owns Core.lock + BEGIN IMMEDIATE.

Each journal row is one balanced transfer: issue -> user, user -> order, or
order -> user. No mutable wallet counter. An order cannot have two releases
of the same kind, and terminal orders never transition again.
"""
import re
import secrets
import time
import unicodedata

START = 100
DAY = 86400
PENDING = ("open", "claimed", "agreed")
ACTIVE = ("picked", "arrived", "received")
STATUS = dict(open="待接单", claimed="待确认人选", agreed="待取件", picked="配送中",
              arrived="已送达", received="待放款", disputed="争议处理中",
              settled="已结算", refunded="已退款", cancelled="已取消", expired="已超时")
JOURNAL = dict(issue="开户赠送", hold="担保冻结", extra="补冻差额", reduce="调价退差", refund="解冻退回", pay="互助收入")
EVENTS = dict(create="发布并冻结", claim="申请接单", accept="确认人选", decline="恢复招募",
              pickup="已取件", arrive="送达交接点", receive="确认收件", release="本人授权放款",
              expire="到期解冻", cancel="撤单解冻", dispute="发起争议", evidence="补充举证",
              timeout="超时转入争议", resolve="完成裁决")
SCHEMA = """
CREATE TABLE IF NOT EXISTS escrow_orders(
 id TEXT PRIMARY KEY,
 owner TEXT NOT NULL REFERENCES users(id), helper TEXT REFERENCES users(id),
 title TEXT NOT NULL, detail TEXT NOT NULL, pickup TEXT NOT NULL, dropoff TEXT NOT NULL,
 points INTEGER NOT NULL CHECK(points BETWEEN 1 AND 50), status TEXT NOT NULL,
 created INTEGER NOT NULL, updated INTEGER NOT NULL, deadline INTEGER NOT NULL, closed INTEGER,
 paid INTEGER CHECK(paid BETWEEN 0 AND points), rev INTEGER NOT NULL DEFAULT 1,
 fault TEXT REFERENCES users(id), arrived INTEGER, request TEXT NOT NULL,
 UNIQUE(owner,request), CHECK(owner<>helper)
);
CREATE INDEX IF NOT EXISTS es_due ON escrow_orders(status,deadline);
CREATE INDEX IF NOT EXISTS es_owner ON escrow_orders(owner);
CREATE INDEX IF NOT EXISTS es_helper ON escrow_orders(helper);
CREATE TABLE IF NOT EXISTS escrow_events(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL REFERENCES escrow_orders(id),
 actor TEXT REFERENCES users(id), action TEXT NOT NULL, note TEXT NOT NULL, at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS es_history ON escrow_events(id,seq);
CREATE TABLE IF NOT EXISTS escrow_journal(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT REFERENCES escrow_orders(id),
 uid TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL CHECK(kind IN('hold','refund','pay','issue','extra','reduce')),
 amount INTEGER NOT NULL CHECK(amount>0),
 at INTEGER NOT NULL, UNIQUE(id,kind), CHECK((kind='issue')=(id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS es_one_issue ON escrow_journal(uid) WHERE kind='issue';
CREATE INDEX IF NOT EXISTS es_user ON escrow_journal(uid,seq);
CREATE TRIGGER IF NOT EXISTS es_fixed_update BEFORE UPDATE ON escrow_journal
 BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER IF NOT EXISTS es_fixed_delete BEFORE DELETE ON escrow_journal
 BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TABLE IF NOT EXISTS es_limits(
 uid TEXT PRIMARY KEY REFERENCES users(id), single_cap INTEGER NOT NULL CHECK(single_cap BETWEEN 1 AND 50),
 daily_cap INTEGER NOT NULL CHECK(daily_cap BETWEEN 1 AND 500)
);
CREATE VIEW IF NOT EXISTS es_accounts AS
 SELECT j.uid,
 sum(CASE WHEN j.kind IN('hold','extra') THEN -amount ELSE amount END) AS available,
 sum(CASE j.kind WHEN 'issue' THEN amount ELSE 0 END) AS issued
 FROM escrow_journal j GROUP BY uid;
"""


def setup(core):
    core.db.executescript(SCHEMA)


def _fund(db, now):
    db.execute("""INSERT INTO escrow_journal(uid,kind,amount,at)
       SELECT id,'issue',?,? FROM users u WHERE NOT EXISTS
       (SELECT 1 FROM escrow_journal j WHERE j.kind='issue' AND j.uid=u.id)""", (START, now))


def _text(value, length, label, required=True):
    if isinstance(value, str):
        value = " ".join(value.split())
        if ((value or not required) and len(value) <= length and
                not any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in value)):
            if re.search(r'\d{7}|https?://|sk-|@[a-zA-Z0-9_]+\.|(?:取餐码|取件码|提货码|手机号|密码|验证码)\s*[为是:：]?\s*\S+', value, re.I):
                raise ValueError("请勿填写长号码、凭证、取件码或链接。")
            return value
    raise ValueError(f"请检查{label}，最多 {length} 个字。")


def _wallet(db, uid):
    avail = db.execute("SELECT available FROM es_accounts WHERE uid=?", (uid,)).fetchone()
    frozen = db.execute("""SELECT COALESCE(sum(points),0) FROM escrow_orders
                           WHERE owner=? AND closed IS NULL""", (uid,)).fetchone()[0]
    return dict(available=avail[0] if avail else 0, frozen=frozen)


def limits(db, uid, now):
    row = db.execute("SELECT single_cap,daily_cap FROM es_limits WHERE uid=?", (uid,)).fetchone()
    single, daily = row or (50, 100)
    midnight = (now+28800)//DAY*DAY-28800
    spent = db.execute("""SELECT coalesce(sum(amount),0) FROM escrow_journal
        WHERE uid=? AND kind IN('hold','extra') AND at>=? AND at<?""", (uid,midnight,midnight+DAY)).fetchone()[0]
    return dict(single=single, daily=daily, spent=spent, remaining=max(0,daily-spent))


def check_amount(db, uid, amount, now, additional=None):
    limit = limits(db, uid, now)
    if type(amount) is not int or not 1 <= amount <= limit['single']:
        raise ValueError(f"单笔须为 1 至 {limit['single']} 积分，沙盒上限 50。")
    needed = amount if additional is None else max(0,additional)
    if needed > limit['remaining']:
        raise ValueError(f"今日还可冻结 {limit['remaining']} 积分，退单不恢复日额度。")
    if needed > _wallet(db, uid)["available"]:
        raise ValueError("可用积分不足，已冻结积分不可重复使用。")


def _event(db, oid, actor, action, note, now):
    db.execute("INSERT INTO escrow_events(id,actor,action,note,at) VALUES(?,?,?,?,?)",
               (oid, actor, action, note, now))


def _post(db, oid, uid, kind, amount, now):
    if amount:
        db.execute("INSERT INTO escrow_journal(id,uid,kind,amount,at) VALUES(?,?,?,?,?)",
                   (oid, uid, kind, amount, now))


def _change(db, row, actor, action, status, now, note="", **updates):
    updates.update(status=status, updated=now, rev=row["rev"]+1)
    assignments = ','.join(k+'=?' for k in updates)
    cursor = db.execute(f"UPDATE escrow_orders SET {assignments} WHERE id=? AND rev=? AND closed IS NULL",
                        (*updates.values(), row['id'], row['rev']))
    if cursor.rowcount != 1:
        raise ValueError("订单已更新，请重新查看。")
    _event(db, row['id'], actor, action, note, now)
    return dict(id=row['id'], rev=updates['rev'])


def _close(db, row, actor, action, status, now, paid=0, note="", fault=None):
    # Check the actual escrow pocket, not just the order's advertised amount.
    held = db.execute("""SELECT sum(CASE WHEN kind IN('hold','extra') THEN amount ELSE -amount END)
        FROM escrow_journal WHERE id=?""", (row["id"],)).fetchone()[0]
    if held != row["points"] or not 0 <= paid <= held or (paid and not row["helper"]):
        raise ValueError("担保余额异常，请联系管理员对账。")
    result = _change(db, row, actor, action, status, now, note, closed=now, paid=paid, fault=fault)
    _post(db, row["id"], row["helper"], "pay", paid, now)
    _post(db, row["id"], row["owner"], "refund", held-paid, now)
    return result


def tick(core):
    db, now = core.db, int(time.time())
    _fund(db, now)
    for row in db.execute("""SELECT * FROM escrow_orders WHERE
        (status IN ('open','claimed','agreed') AND deadline<=?)
        OR (status IN ('picked','arrived','received') AND max(deadline,updated)<=?)""",
                          (now, now-DAY)).fetchall():
        if row["status"] in PENDING:
            _close(db, row, None, 'expire', 'expired', now, note='未按期取件，担保已退回。')
        else:
            _change(db, row, None, 'timeout', 'disputed', now,
                    '超过约定和最后进度满 24 小时，暂停结算，请双方举证。')


def _create(db, uid, b, now):
    key = b.get("key")
    if type(key) is not str or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,96}", key):
        raise ValueError("缺少有效发布凭据，请重新打开发布页。")
    fields = dict(title=_text(b.get("title"), 40, "需求名称"),
                  detail=_text(b.get("detail", ""), 240, "补充说明", False),
                  pickup=_text(b.get("pickup"), 36, "取件地点"),
                  dropoff=_text(b.get("dropoff"), 36, "交接地点"),
                  points=b.get("points"), deadline=b.get("deadline"))
    amount, deadline = fields['points'], fields['deadline']
    if type(amount) is not int or not 1 <= amount <= 50:
        raise ValueError("担保积分须为 1 至 50 的整数。")
    if type(deadline) is not int:
        raise ValueError("请选择送达时间。")
    prev = db.execute("SELECT * FROM escrow_orders WHERE owner=? AND request=?", (uid, key)).fetchone()
    if prev:
        if any(prev[k] != v for k, v in fields.items()):
            raise ValueError("该发布凭据已使用，请核对已有订单。")
        return dict(id=prev['id'], rev=prev['rev'])
    if not now < deadline <= now + 30*DAY:
        raise ValueError("送达时间需在未来 30 天内。")
    check_amount(db, uid, amount, now)
    oid = "TT" + secrets.token_hex(6).upper()
    db.execute("""INSERT INTO escrow_orders
                  (id,owner,title,detail,pickup,dropoff,points,deadline,status,created,updated,request)
                  VALUES (?,?,?,?,?,?,?,?,'open',?,?,?)""", (oid, uid, *fields.values(), now, now, key))
    _post(db, oid, uid, 'hold', amount, now)
    _event(db, oid, uid, 'create', f"托管 {amount} 积分，收件不自动放款。", now)
    return dict(id=oid, rev=1)


def act(core, uid, admin, action, b):
    tick(core)
    now, db = int(time.time()), core.db
    if action == "limits":
        single, daily = b.get('single'), b.get('daily')
        if type(single) is not int or type(daily) is not int or not 1 <= single <= 50 or not 1 <= daily <= 500:
            raise ValueError("请检查额度：单笔 1–50，每日 1–500。")
        db.execute("INSERT OR REPLACE INTO es_limits VALUES(?,?,?)", (uid,single,daily))
        return limits(db, uid, now)
    if action == "create":
        return _create(db, uid, b, now)
    oid = b.get('id')
    row = db.execute("SELECT * FROM escrow_orders WHERE id=?", (oid,)).fetchone() if type(oid) is str else None
    if not row:
        raise ValueError("没有这笔互助单。")
    owner, helper, status = row['owner'], row['helper'], row['status']
    party = uid in (owner, helper)
    if not (party or admin or status == 'open'):
        raise ValueError("此订单仅参与双方和管理员可操作。")
    if row['closed'] is not None or type(b.get("rev")) is not int or b["rev"] != row["rev"]:
        raise ValueError("订单已更新或结束，请刷新查看。")
    if action == "claim" and status == "open" and uid != owner and not core.blocked(uid, owner):
        return _change(db, row, uid, action, 'claimed', now, helper=uid)
    if action == "decline" and status == "claimed" and party:
        return _change(db, row, uid, action, 'open', now, '本次申请撤回，继续招募。', helper=None)
    if action == "cancel" and status in PENDING and uid == owner:
        return _close(db, row, uid, action, "cancelled", now, note="取件前撤单，担保全部退回。")
    if action == "cancel" and status == 'agreed' and uid == helper:
        return _close(db, row, uid, action, "cancelled", now, note="接单人取件前退出，担保全部退回。")
    transitions = {"accept": ("claimed", owner, "agreed"), "pickup": ("agreed", helper, "picked"),
                   "arrive": ("picked", helper, "arrived"), "receive": ("arrived", owner, "received")}
    if action in transitions:
        prev, who, nxt = transitions[action]
        if status == prev and who == uid:
            if action == "accept" and core.blocked(owner, helper):
                raise ValueError("双方已屏蔽，请撤回申请或取消本单。")
            return _change(db, row, uid, action, nxt, now, **({"arrived": now} if action == "arrive" else {}))
    if action == "release" and status == "received" and uid == owner:
        return _close(db, row, uid, action, "settled", now, row['points'])
    if party and ((action == "dispute" and status in ACTIVE) or (action == "evidence" and status == "disputed")):
        note = _text(b.get('note'), 300, "情况说明")
        if db.execute("""SELECT count(*) FROM escrow_events WHERE id=? AND actor=?
                      AND action='evidence'""", (oid, uid)).fetchone()[0] >= 10:
            raise ValueError("每方最多补充十次材料。")
        return _change(db, row, uid, action, 'disputed', now, note)
    if action == "resolve" and status == "disputed" and admin and not party:
        note = _text(b.get("note"), 300, "裁决依据")
        paid = b.get("paid")
        if type(paid) is not int or not 0 <= paid <= row["points"]:
            raise ValueError("请检查裁决积分，须为担保范围内的整数。")
        fault = b.get('fault')
        if fault not in (owner, helper, "", None):
            raise ValueError("请核对责任方。")
        return _close(db, row, uid, action, 'settled' if paid else 'refunded', now, paid, note, fault or None)
    raise ValueError("此身份或订单阶段不支持该操作。")


def brief(core, uid, admin, id):
    """Only state-machine facts leave the trust boundary; never send dispute text."""
    if not isinstance(id, str):
        raise ValueError("请先选择订单。")
    row = core.db.execute("SELECT * FROM escrow_orders WHERE id=?", (id,)).fetchone()
    if not row or not (admin or uid in (row["owner"], row["helper"]) ):
        raise ValueError("请从可见订单中选择。")
    role = "发单人" if uid == row['owner'] else "接单人" if uid == row['helper'] else "管理员" if admin else "浏览者"
    facts = [EVENTS[r[0]] for r in core.db.execute(
        "SELECT action FROM escrow_events WHERE id=? ORDER BY seq DESC LIMIT 24", (id,))]
    if role == "浏览者":
        facts = [EVENTS["create"]]
    return dict(role=role, status=STATUS[row["status"]], points=row["points"], paid=row["paid"],
                overdue=(row["arrived"] or row["closed"] or time.time()) > row["deadline"],
                steps=list(reversed(facts)),
                rule="未取件到期退回；已取件收件后发单人另行确认放款。争议须双方举证、其他管理员裁决。")


def _audit(db):
    sums = db.execute("""SELECT coalesce(sum(available),0),coalesce(sum(issued),0),count(*),
                         count(CASE WHEN available<0 THEN 1 END) FROM es_accounts""").fetchone()
    frozen, count = db.execute("""SELECT COALESCE(sum(points),0),count(*) FROM escrow_orders
                                  WHERE closed IS NULL""").fetchone()
    exceptions = [r[0] for r in db.execute("""SELECT o.id FROM escrow_orders o LEFT JOIN escrow_journal j
          ON o.id=j.id GROUP BY o.id HAVING
          sum(CASE WHEN j.kind IN('hold','extra') AND j.uid=o.owner THEN amount WHEN j.kind='reduce' AND j.uid=o.owner THEN -amount ELSE 0 END)<>o.points
          OR sum(CASE WHEN j.kind='pay' AND j.uid=o.helper THEN amount ELSE 0 END)<>coalesce(o.paid,0)
          OR sum(CASE WHEN j.kind='refund' AND j.uid=o.owner THEN amount ELSE 0 END)<>coalesce(o.points-o.paid,0)
          OR ((o.closed IS NULL)<>(o.paid IS NULL))""")]
    return dict(available=sums[0], issued=sums[1], accounts=sums[2], frozen=frozen, pending=count,
                difference=sums[1]-sums[0]-frozen, exceptions=exceptions,
                ok=not exceptions and not sums[3] and sums[1]==sums[0]+frozen==sums[2]*START)


def view(core, uid, admin):
    db = core.db
    names = {}

    def name(user):
        if not user:
            return ""
        if user not in names:
            names[user] = core.user(user)["nick"]
        return names[user]

    orders = []
    for row in db.execute("""SELECT * FROM escrow_orders WHERE ? OR owner=? OR helper=? OR status='open'
                             ORDER BY updated DESC,rowid DESC""", (int(admin), uid, uid)):
        private = admin or uid in (row["owner"], row["helper"])
        if not private and core.blocked(uid, row['owner']):
            continue
        item = dict(row)
        del item["request"]
        item.update(ownerName=name(row["owner"]), helperName=name(row["helper"]), events=[])
        if private:
            for ev in db.execute("SELECT * FROM escrow_events WHERE id=? ORDER BY seq", (row["id"],)):
                event = dict(ev, label=EVENTS[ev["action"]], actorName=name(ev["actor"]) or "系统")
                if not admin and ev["actor"] not in (None, row["owner"], row["helper"]):
                    # An applicant who withdrew isn't a party to the next deal.
                    event.update(actor=None, actorName="仲裁员" if ev["action"]=="resolve" else "曾申请的同学")
                item["events"].append(event)
        orders.append(item)
    ledger = [dict(r, nick=name(r["uid"]), label=JOURNAL[r["kind"]],
                   delta=-r["amount"] if r["kind"] in ("hold","extra") else r["amount"])
              for r in db.execute("SELECT * FROM escrow_journal WHERE ? OR uid=? ORDER BY seq DESC",
                                  (int(admin), uid))]
    return dict(orders=orders, limits=limits(db,uid,int(time.time())), wallet=_wallet(db, uid), ledger=ledger, audit=_audit(db) if admin else None)
