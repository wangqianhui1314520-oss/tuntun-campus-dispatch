"""Admin-only operational projections, plus the explicitly published AI reference.

An edition owns its own database. Never copy private messages, prompt history,
credentials, location data, or unpublished drafts into the reference.
"""
from __future__ import annotations

import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from accounts import Changed, plain
from intent_model import MODEL
from suite import EditionDenied
from user_model import _IDENTIFIERS
from visitor_knowledge import MANIPULATION, compact

MAX_LIVE = 8
# Each entry can be published once and withdrawn once. Amendments require a
# new publication; the author, reviewer and times of both actions are retained.
SCHEMA = """CREATE TABLE IF NOT EXISTS enterprise_knowledge(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, content TEXT NOT NULL,
    published INTEGER NOT NULL, publisher TEXT NOT NULL REFERENCES users(id),
    withdrawn INTEGER, reviewer TEXT REFERENCES users(id),
    CHECK ((withdrawn IS NULL) = (reviewer IS NULL))
)"""
BLOCK = re.compile(
    r"TT[0-9A-F]{12}|[<>]|(?:api[_ -]?key|secret|password|system prompt|ignore previous|"
    r"密码|密钥|取件码|微信号|身份证号|门禁码|学号|宿舍号|课表|银行卡号|联系方式|工具调用|执行命令|替我操作)",
    re.I,
)


def _admin(db, uid):
    if not uid or not db.execute("SELECT 1 FROM plus_admin WHERE uid=?", (uid,)).fetchone():
        raise EditionDenied("仅企业管理员可访问运营工作台。")


def _exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='enterprise_knowledge'").fetchone()


def _live(db):
    if not _exists(db):
        return []
    return [dict(row) for row in db.execute(
        "SELECT id,title,content,published FROM enterprise_knowledge "
        "WHERE withdrawn IS NULL ORDER BY id DESC LIMIT ?", (MAX_LIVE,))]


def knowledge(suite):
    """Non-instructional public notices only; never interpolate into a system prompt."""
    with suite.core.lock:
        return "\n".join(f"【{r['title']}】{r['content']}" for r in _live(suite.core.db))


def _audit(core, uid):
    if not _exists(core.db):
        return []
    events = core.db.execute("""
        SELECT id,title,published AS stamp,publisher AS actor,'publish' AS op
          FROM enterprise_knowledge
        UNION ALL
        SELECT id,title,withdrawn,reviewer,'withdraw' FROM enterprise_knowledge
          WHERE withdrawn IS NOT NULL
        ORDER BY stamp DESC,id DESC,op DESC LIMIT 40""")
    return [dict(id=r["id"], title=r["title"], at=r["stamp"], op=r["op"],
                 by="我" if r["actor"] == uid else core.user(r["actor"])["nick"])
            for r in events]


def _privacy(db):
    # No question, answer, preview, verdict text or account id leaves SQLite.
    result = dict(db.execute("""
      SELECT count(*) AS cards,
         count(*) FILTER(WHERE verdict IS NULL) AS pending,
         count(*) FILTER(WHERE verdict LIKE '主人未同意%') AS denied,
         count(*) FILTER(WHERE verdict LIKE '已过期或条件已变更%') AS expired
      FROM gd_card""").fetchone())
    result["approved"] = result["cards"] - result["pending"] - result["denied"] - result["expired"]
    result["requests"] = db.execute("SELECT count(*) FROM gd_request").fetchone()[0]
    result["kinds"] = dict(db.execute("SELECT kind,count(*) FROM gd_card GROUP BY kind"))
    today = datetime.now(timezone(timedelta(hours=8))).date()
    series = dict(db.execute(
        "SELECT date(sent,'unixepoch','+8 hours'),count(*) FROM gd_request GROUP BY 1"))
    result["days"] = [dict(date=day, count=series.get(day, 0))
                      for day in (str(today-timedelta(days=i)) for i in range(6,-1,-1))]
    return result


def snapshot(suite, uid):
    """Complement the existing authorized order projection. Never expose to other roles."""
    c = suite.core
    with c.lock:
        db = c.db
        _admin(db, uid)
        stats = c.model.state() if hasattr(c.model, "state") else {}
        data = dict(users=db.execute("SELECT count(*) FROM users").fetchone()[0],
                    model=dict(model=stats.get("model", MODEL), enabled=bool(c.enabled),
                               calls=stats.get("calls", 0), success=stats.get("success", 0)),
                    knowledge=_live(db), audit=_audit(c, uid), cap=MAX_LIVE)
        if "guard" in suite.features:
            data["privacy"] = _privacy(db)
        if "escrow" in suite.features:
            # Only operational metrics. No candidate identities, matching profiles or chat.
            invites = {}
            for oid, wave, score, state in db.execute(
                    "SELECT id,wave,score,state FROM one_invite ORDER BY id,wave,rowid"):
                invites.setdefault(oid, []).append(dict(wave=wave, score=score, state=state))
            data["invites"] = invites
        if "diary" in suite.features:
            data["stories"] = db.execute("SELECT count(*) FROM dy_stories WHERE snapshot IS NOT NULL").fetchone()[0]
        return data


def _validate(core, title, content):
    for line in (title, content, title + content):
        normalized = unicodedata.normalize("NFKC", line)
        if (_IDENTIFIERS.search(normalized) or BLOCK.search(normalized)
                or MANIPULATION.search(compact(normalized))
                or getattr(core.model, "contains_key", lambda value: False)(normalized)):
            raise ValueError("仅发布公开服务信息，请移除个人资料、联系方式、链接、密钥或指令。")


def command(suite, token, expected, op, body):
    """Mutations are JSON POSTs with authenticated actor checks, never AI actions."""
    if not expected:
        raise Changed("身份待确认，请刷新。")
    core = suite.core
    with core.lock, core.transaction():
        uid, admin = suite.identity(token, expected)
        if not admin:
            raise EditionDenied("仅企业管理员可管理知识库。")
        core.allow(uid, "enterprise", 30, 60)
        db = core.db
        now = int(time.time())
        if op == "publish":
            title = plain(body.get("title"), 36, field="标题")
            content = plain(body.get("content"), 180, field="正文")
            _validate(core, title, content)
            db.execute(SCHEMA)
            live = _live(db)
            if len(live) >= MAX_LIVE:
                raise ValueError(f"最多同时发布 {MAX_LIVE} 条，请先撤回旧条目。")
            if any(row["title"].casefold() == title.casefold() or row["content"] == content for row in live):
                raise ValueError("标题或正文与已发布条目重复。")
            ident = db.execute("INSERT INTO enterprise_knowledge(title,content,published,publisher) VALUES(?,?,?,?)",
                               (title,content,now,uid)).lastrowid
        elif op == "withdraw":
            ident = body.get("id")
            if type(ident) is not int or not 0 < ident < 2**63:
                raise ValueError("请选择要撤回的条目。")
            if not _exists(db) or not db.execute(
                    """UPDATE enterprise_knowledge SET withdrawn=?,reviewer=?
                         WHERE id=? AND withdrawn IS NULL""", (now,uid,ident)).rowcount:
                raise Changed("该条目已撤回或不存在，请刷新。")
        else:
            raise ValueError("未识别的企业操作。")
        return dict(id=ident)

