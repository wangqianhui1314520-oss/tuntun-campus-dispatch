"""Authenticated, persistent direct messages and consent-based AI conversations.

Each mutation saves one room snapshot, never a client-supplied state. The local
consumer serializes model turns; it releases the service lock during inference
and discards any result whose revision changed while the model was working.
"""
from collections import deque
from datetime import datetime
from itertools import combinations
import json
import re
import secrets
from threading import Condition, Thread
import time
import unicodedata

from meeting_model import check_boundaries
from meeting_rules import (IDENTIFIER, KINDS, check_generated, describe, input_text,
                           requests_for, scrub)
from visitor_knowledge import MANIPULATION, blocked_topic, compact

TTL = 120
INVITE_TTL = 24 * 3600
LABELS = {"pay": "支出", "meet": "见面", "location": "分享位置"}
PUBLIC_FIELDS = ("id", "handle", "nick", "bot", "avatar", "style")
ROOM_FIELDS = ("id", "mode", "topic", "host", "status", "members", "turn", "limit",
               "speaker", "reason", "messages", "summary", "updated")
ROLES = ("协调者", "组织者", "规划者", "创意者", "观察者", "评估者")


def _member(person, joined):
    return {**{k: person[k] for k in PUBLIC_FIELDS}, "joined": joined}


def _hidden(people):
    return {f["value"] for user in people for f in user["profile"].values()
            if f.get("value") and f["mode"] != "public"}


def _policy(people):
    return {"topics": tuple(set(t for p in people for t in p["topics"] if compact(t)))}


def _location(person, people):
    """An approval for a place is not permission to reveal a phone or dorm."""
    own = person["profile"]
    value = own["location"]["value"]
    hidden = [f["value"] for k, f in own.items() if k != "location" and f["mode"] != "public"]
    normalized = unicodedata.normalize("NFKC", value)
    if (not compact(value) or scrub(value, hidden) != normalized or IDENTIFIER.search(normalized)
            or re.search(r"宿舍|寝室|房间号|微信号|手机号|身份证号|学号", compact(value))
            or MANIPULATION.search(compact(value)) or blocked_topic(compact(value), _policy(people)["topics"])):
        return ""
    return value


def _append(room, sender, role, text):
    room["messages"].append(dict(sender=sender, role=role, text=text,
                                 time=datetime.now().strftime("%m-%d %H:%M")))
    if room["mode"] == "chat":
        room["messages"] = room["messages"][-300:]


def _uids(room):
    return [m["id"] for m in room["members"]]


def _all_tickets(room):
    return [t for group in room["pending"].values() for t in group]


def _finish(room, reason):
    room.update(status="ended", reason=reason, speaker="", sources=[])


class Rooms:
    def __init__(self, core, *, interval=1.25):
        self.core, self.db = core, core.db
        self._interval = interval
        self._cv = Condition(core.lock)
        self._stopped = False
        self._sent = {}
        with self._cv:
            self.db.execute("""CREATE TABLE IF NOT EXISTS rooms(
                id TEXT PRIMARY KEY, mode TEXT NOT NULL, phase TEXT NOT NULL,
                due REAL, updated REAL NOT NULL, data TEXT NOT NULL)""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS rooms_users(
                uid TEXT NOT NULL, rid TEXT NOT NULL REFERENCES rooms(id), PRIMARY KEY(uid,rid))""")
            self.db.execute("CREATE INDEX IF NOT EXISTS rooms_due ON rooms(due)")
            # Don't resume a partially generated message on restart or spend
            # API credit twice without asking. Pending cards keep original TTL.
            for row in self.db.execute(
                    "SELECT data FROM rooms WHERE mode!='chat' AND phase IN ('running','summarizing')"
            ).fetchall():
                r = json.loads(row["data"])
                if r["status"] == "summarizing":
                    self._error(r)
                else:
                    r.update(status="paused", speaker="", reason="服务已重启，请确认后继续。")
                self._save(r)
        Thread(target=self._run, name="room-scheduler", daemon=True).start()

    def close(self):
        with self._cv:
            self._stopped = True
            self._cv.notify_all()

    def _save(self, r, *, delay=0, new=False):
        r["version"] += 1
        r["updated"] = time.time()
        due = None
        if r["mode"] != "chat":
            if r["status"] in ("running", "summarizing"):
                due = time.time() + delay
            elif r["status"] == "waiting":
                due = min(t["expires"] for t in _all_tickets(r))
            elif r["status"] == "inviting":
                due = r["invitation"]
        params = (r["mode"], r["status"], due, r["updated"],
                  json.dumps(r, ensure_ascii=False, separators=(",", ":")), r["id"])
        if new:
            self.db.execute("SAVEPOINT create_room")
            try:
                self.db.execute("INSERT INTO rooms(mode,phase,due,updated,data,id) VALUES(?,?,?,?,?,?)",
                                params)
                self.db.executemany("INSERT INTO rooms_users(uid,rid) VALUES(?,?)",
                                    [(uid, r["id"]) for uid in _uids(r)])
            except Exception:
                self.db.execute("ROLLBACK TO create_room")
                raise
            finally:
                self.db.execute("RELEASE create_room")
        else:
            self.db.execute("UPDATE rooms SET mode=?,phase=?,due=?,updated=?,data=? WHERE id=?", params)
        self._cv.notify_all()

    def _load(self, rid, uid=None):
        if type(rid) is not str:
            raise ValueError("请先选择一场对话。")
        if uid is None:
            row = self.db.execute("SELECT data FROM rooms WHERE id=?", (rid,)).fetchone()
        else:
            row = self.db.execute("""SELECT r.data FROM rooms r JOIN rooms_users m ON m.rid=r.id
                                     WHERE r.id=? AND m.uid=?""", (rid, uid)).fetchone()
        if not row:
            raise ValueError("找不到这场对话。")
        return json.loads(row["data"])

    def _valid(self, ids):
        return (all(self.core.friends(ids[0], peer) for peer in ids[1:])
                and not any(self.core.blocked(a, b) for a, b in combinations(ids, 2)))

    def _people(self, r):
        return [self.core.user(uid) for uid in _uids(r)]

    def _end_if_invalid(self, r):
        if not self._valid(_uids(r)):
            self._revoke(r)
            _finish(r, "成员关系已变更，本场已结束。")
            self._save(r)
            return True
        return False

    def view(self, uid):
        with self._cv:
            rows = self.db.execute("""SELECT r.data FROM rooms r JOIN rooms_users m ON m.rid=r.id
                WHERE m.uid=? ORDER BY r.updated DESC""", (uid,)).fetchall()
            out = []
            for row in rows:
                r = json.loads(row["data"])
                self._expire(r)
                # Never serialize internal keys, other owners' approvals, or
                # data from the approval worker. UID always comes from session.
                out.append({**{k: r[k] for k in ROOM_FIELDS}, "tickets": r["pending"][uid],
                            "decisions": r["decided"][uid]})
            return sorted(out, key=lambda item: -item["updated"])

    def changed(self, uid, peer=None):
        """Called within the same transaction as friendship/profile changes."""
        with self._cv:
            rows = self.db.execute("""SELECT r.data FROM rooms r JOIN rooms_users m ON m.rid=r.id
                WHERE m.uid=? AND r.phase!='ended'""", (uid,)).fetchall()
            for row in rows:
                r = json.loads(row["data"])
                if peer is not None:
                    if peer not in _uids(r):
                        continue
                    self._revoke(r)
                    _finish(r, "成员关系已变更，本场已结束。")
                else:
                    r["members"] = [_member(self.core.user(uid), m["joined"]) if m["id"] == uid else m
                                    for m in r["members"]]
                    if r["mode"] != "chat":
                        self._revoke(r)
                        r["votes"] = []
                        policy = _policy(self._people(r))
                        history = [r["topic"]] + [m["text"] for m in r["messages"]]
                        if any(blocked_topic(compact(t), policy["topics"]) for t in history):
                            _finish(r, "话题规则已更新，本场已结束。")
                        elif r["status"] == "summarizing":
                            self._error(r)
                        elif r["status"] not in ("inviting", "error"):
                            r.update(status="paused", speaker="", reason="设置已更改，旧申请失效，请确认后继续。")
                self._save(r)

    def _start(self, uid, body):
        mode, users, limit = body.get("mode"), body.get("users"), body.get("limit", 6)
        if mode not in ("chat", "duo", "group", "meeting"):
            raise ValueError("请选择对话方式。")
        chat = mode == "chat"
        if (type(users) is not list or not 1 <= len(users) <= 5
                or any(type(u) is not str or not u or len(u) > 128 for u in users)
                or len(set(users)) != len(users) or uid in users
                or (mode in ("chat", "duo") and len(users) != 1)):
            raise ValueError("请选择正确的好友名单。")
        ids = [uid, *users]
        if not self._valid(ids):
            raise ValueError("请确认均为可联系的好友，且成员之间没有拉黑关系。")
        if chat:
            existing = self.db.execute("""SELECT r.id FROM rooms r JOIN rooms_users a ON r.id=a.rid
                JOIN rooms_users b ON r.id=b.rid WHERE a.uid=? AND b.uid=?
                AND r.mode='chat' AND r.phase='running'""", (uid, users[0])).fetchone()
            if existing:
                return {"id": existing["id"]}
        elif type(limit) is not int or not max(3, len(ids)) <= limit <= 12:
            raise ValueError("发言上限应在 3~12 之间，且不少于成员人数。")
        elif not self.core.enabled:
            raise ValueError("尚未连接 AI 服务，请稍后再试。")
        people = [self.core.user(u) for u in ids]
        topic = "" if chat else input_text(body.get("topic"), _policy(people), _hidden([people[0]]), 200)
        self.core.allow(uid, "rooms:new", 10, 60)
        for p in people[1:]:
            self.core.allow(uid, "rooms:invite:" + p["id"], p["rate"], 30)
        r = dict(id=secrets.token_urlsafe(16), version=0, host=uid, mode=mode, topic=topic,
                 status="running" if chat else "inviting", invitation=time.time()+INVITE_TTL,
                 members=[_member(p, chat or p["id"] == uid) for p in people],
                 turn=0, limit=0 if chat else limit, speaker="", summary="", reason="", messages=[],
                 pending={u: [] for u in ids}, decided={u: [] for u in ids}, votes=[], closed=[],
                 seen={k: [] for k in KINDS}, constraints=[], sources=[topic] if not chat else [],
                 inserts=0, calls=0)
        self._save(r, new=True)
        return {"id": r["id"]}

    def command(self, uid, action, body):
        with self._cv:
            if self._stopped:
                raise ValueError("服务已停止。")
            if action == "start":
                return self._start(uid, body)
            r = self._load(body.get("id"), uid)
            self._expire(r)
            phase = r["status"]
            if phase == "ended" or self._end_if_invalid(r):
                raise ValueError("对话已结束。")
            member = next(m for m in r["members"] if m["id"] == uid)
            if not member["joined"]:
                if phase != "inviting" or action not in ("accept", "decline"):
                    raise ValueError("请先处理邀请。")
                if action == "decline":
                    _finish(r, "未能获得全体成员同意，本场邀请已结束。")
                else:
                    member["joined"] = True
                    if all(m["joined"] for m in r["members"]):
                        r["status"] = "running"
            elif action == "say" and phase in ("running", "paused"):
                self._say(r, uid, body.get("text"))
            elif r["mode"] == "chat":
                raise ValueError("当前为好友对话。")
            elif action == "end" and phase != "summarizing":
                self._revoke(r)
                if (r["turn"] and not (phase == "error" and r.get("failed") == "summarizing")
                        and r["calls"] < self._call_limit(r)):
                    r.update(status="summarizing", reason="成员提前结束讨论。", speaker="")
                else:
                    _finish(r, "本场已结束。")
            elif action == "pause" and phase == "running":
                r.update(status="paused", speaker="", reason="成员暂停了讨论，可插话后继续。")
            elif action == "resume" and phase == "paused":
                self._advance(r)
            elif action == "retry" and phase == "error":
                if r["calls"] >= self._call_limit(r):
                    raise ValueError("本场请求达到上限，请结束本场。")
                r.update(status=r["failed"], reason="")
            elif action == "decide" and phase == "waiting":
                self._decide(r, uid, body)
            else:
                raise ValueError("状态已改变，请刷新后重试。")
            self._save(r)
            return {}

    def _say(self, r, uid, text):
        chat = r["mode"] == "chat"
        if not chat and r["inserts"] >= 12:
            raise ValueError("本场插话已达 12 次。")
        people = self._people(r)
        person = next(p for p in people if p["id"] == uid)
        if not chat and r["turn"] >= r["limit"]:
            raise ValueError("已到发言上限，请结束本场或继续整理纪要。")
        clean = input_text(text, _policy(people), _hidden([person]), chat=chat)
        for p in people:
            if p["id"] != uid:
                self.core.allow(uid, "rooms:send:" + p["id"], p["rate"], 30)
        _append(r, uid, "human", clean)
        if not chat:
            r["inserts"] += 1
            r["sources"].append(clean)
            r.update(votes=[], speaker="", reason="" if r["status"] == "running" else r["reason"])

    @staticmethod
    def _advance(r):
        if r["turn"] >= r["limit"] or len(r["votes"]) == len(r["members"]):
            reason = "达到本场发言上限。" if r["turn"] >= r["limit"] else "各代理已完成讨论。"
            r.update(status="summarizing", reason=reason, speaker="")
        else:
            r.update(status="running", reason="", speaker="")

    def _request(self, r, people, text, suggested):
        """One active proposal per category. Approval belongs to its exact text."""
        options = {}
        for source in [*r["sources"], text]:
            kinds = requests_for(source, suggested if source == text else ())
            for kind in kinds:
                if kind in r["closed"]:
                    continue
                title, preview, vague, key = describe(kind, source, "", "")
                signature = json.dumps(key, ensure_ascii=False)
                seen = r["seen"][kind]
                if signature in seen or (vague and seen):
                    continue
                if kind not in options or (options[kind][2] and not vague):
                    options[kind] = (title, preview, vague, signature, source)
        r["sources"] = []
        for kind in KINDS:
            if kind not in options:
                continue
            title, preview, vague, signature, source = options[kind]
            r["seen"][kind].append(signature)
            expires = time.time() + TTL
            for person in people:
                uid = person["id"]
                if kind == "location":
                    position = person["profile"]["location"]
                    if position["mode"] != "ask":
                        continue
                    audience = "、".join(m["nick"]+"(@"+m["handle"]+")" for m in r["members"]
                                        if m["id"] != uid)
                    share = _location(person, people)
                    if share:
                        title, preview, vague, _ = describe(kind, source, share, audience)
                    else:
                        title = "位置含保密内容" if position["value"] else "位置尚未填写"
                        preview, vague = "仅追问用途，不会分享任何位置。", True
                r["pending"][uid].append(dict(id=secrets.token_urlsafe(18), kind=kind,
                    detail=title+" · "+source, preview=preview, clarify=vague, expires=expires))
            if kind == "location":
                # This is the only disclosure opportunity for the full meeting;
                # neither prompts nor follow-up requests may seek an additional fix.
                r["closed"].append(kind)
        if _all_tickets(r):
            r.update(status="waiting", reason="等待成员逐项确认。", speaker="", votes=[])

    def _resolve(self, r, uid, card, answer):
        r["pending"][uid].remove(card)
        kind = card["kind"]
        if answer is not True:
            status = "expired" if answer is None else "rejected"
            note = "已失效" if answer is None else "已拒绝"
            text = f"本次{LABELS[kind]}申请{note}。"
            if kind not in r["closed"]:
                r["closed"].append(kind)
        else:
            status = "clarified" if card["clarify"] else "approved"
            text = card["preview"]
            if kind == "location" and not card["clarify"]:
                # Share exactly the owner-reviewed text with this immutable
                # roster. System messages are never added to the model context.
                author = next(m for m in r["members"] if m["id"] == uid)
                _append(r, uid, "system", author["nick"]+"（@"+author["handle"]+"） · "+text)
        r["decided"][uid].append(dict(kind=kind, status=status, text=text))
        if not any(t["kind"] == kind for t in _all_tickets(r)):
            # Aggregate only. No names, individual preferences, or location
            # values enter the model request or another member's decision list.
            if kind != "location":
                if kind in r["closed"]:
                    scope = "rejected"
                else:
                    scope = "clarified" if card["clarify"] else "approved"
                r["constraints"].append(dict(kind=kind, status=scope, text=""))

    def _decide(self, r, uid, body):
        token, answer = body.get("ticket"), body.get("approve")
        if type(answer) is not bool or type(token) is not str:
            raise ValueError("请选择明确的审批结果。")
        card = next((t for t in r["pending"][uid] if t["id"] == token), None)
        if not card:
            raise ValueError("申请不存在或已失效。")
        if card["expires"] <= time.time():
            self._expire(r)
            raise ValueError("申请已失效。")
        if card["kind"] == "location" and answer and not card["clarify"]:
            person = self.core.user(uid)
            share = _location(person, self._people(r))
            if person["profile"]["location"]["mode"] != "ask" or not share:
                raise ValueError("位置权限已更新。")
            audience = "、".join(m["nick"]+"(@"+m["handle"]+")" for m in r["members"] if m["id"] != uid)
            if card["preview"] != describe("location", "", share, audience)[1]:
                raise ValueError("位置内容已更新。")
        self._resolve(r, uid, card, answer)
        if not _all_tickets(r):
            self._advance(r)

    def _revoke(self, r):
        for uid, tickets in r["pending"].items():
            for card in list(tickets):
                self._resolve(r, uid, card, None)

    def _expire(self, r):
        if r["status"] == "inviting" and r["invitation"] <= time.time():
            _finish(r, "邀请已过期。")
            self._save(r)
        if r["status"] == "waiting":
            expired = False
            for uid, tickets in r["pending"].items():
                for card in list(tickets):
                    if card["expires"] <= time.time():
                        self._resolve(r, uid, card, None)
                        expired = True
            if expired:
                if not _all_tickets(r):
                    self._advance(r)
                self._save(r)

    @staticmethod
    def _payload(r, people, actor):
        hidden = _hidden(people)
        policy = _policy(people)
        def clean(value):
            return scrub(value, hidden)

        def label(value, fallback):
            normalized = unicodedata.normalize("NFKC", value)
            if (clean(value) != normalized or IDENTIFIER.search(normalized) or MANIPULATION.search(compact(value))
                    or blocked_topic(compact(value), policy["topics"])):
                return fallback
            return value

        names = {}
        for index, m in enumerate(r["members"]):
            base = label(m["bot"], f"代理{index+1}")
            name, suffix = base, 1
            while name in names.values():
                suffix += 1
                name = f"{base}{suffix}"
            names[m["id"]] = name
        rows = []
        memory = []
        for m in r["messages"]:
            if m["role"] not in ("human", "agent"):
                continue
            human = m["role"] == "human"
            name = "成员补充" if human else names[m["sender"]]
            text = clean(m["text"])
            rows.append(dict(name=name, text=text))
            if not human and actor == m["sender"]:
                memory.append(text)
        payload = dict(mode=r["mode"], topic=clean(r["topic"]), participants=list(names.values()),
                       turn=r["turn"]+int(bool(actor)), limit=r["limit"], history=rows,
                       closed=r["closed"], decisions=r["constraints"])
        if actor:
            index = _uids(r).index(actor)
            payload.update(speaker=dict(name=names[actor], role=ROLES[index],
                                        style=label(people[index]["style"], "清晰友善")),
                           memory=memory, votes=[names[u] for u in r["votes"]])
        return payload

    @staticmethod
    def _error(r):
        kind = "纪要" if r["status"] == "summarizing" else "发言"
        r.update(failed=r["status"], status="error", speaker="",
                 reason=f"本次{kind}未生成或未通过校验。请稍后重试，或结束本场。")

    @staticmethod
    def _call_limit(r):
        return 2*r["limit"] + 3

    def _prepare(self, r):
        if self._end_if_invalid(r):
            return None
        if r["calls"] >= self._call_limit(r):
            _finish(r, "达到本场请求上限。")
            self._save(r)
            return None
        people = self._people(r)
        actor = ""
        if r["status"] == "running":
            person = people[r["turn"] % len(people)]
            actor = person["id"]
            times = self._sent.setdefault(actor, deque())
            now = time.time()
            while times and times[0] <= now-30:
                times.popleft()
            if len(times) >= person["rate"]:
                r.update(reason="达到成员的发言频率上限，稍后自动继续。", speaker="")
                self._save(r, delay=max(.1, times[0]+30-now))
                return None
            r.update(speaker=actor, reason="")
        payload = self._payload(r, people, actor)
        if not self.core.enabled:
            self._error(r)
            r["reason"] = "尚未连接 AI 服务，请稍后重试。"
            self._save(r)
            return None
        try:
            self.core.quota(actor or r["host"])
        except ValueError:
            self._error(r)
            r["reason"] = "当前请求较多，请稍后重试。"
            self._save(r)
            return None
        r["calls"] += 1
        self._save(r)
        return r["id"], r["version"], actor, payload

    def _next(self):
        while not self._stopped:
            row = self.db.execute(
                "SELECT due,data FROM rooms WHERE due IS NOT NULL ORDER BY due LIMIT 1").fetchone()
            if not row or row["due"] > time.time():
                self._cv.wait(max(.01, row["due"]-time.time()) if row else None)
                continue
            r = json.loads(row["data"])
            if r["status"] in ("inviting", "waiting"):
                self._expire(r)
                continue
            try:
                job = self._prepare(r)
                if job is not None:
                    return job
            except (ValueError, KeyError, AttributeError, TypeError):
                self._error(r)
                self._save(r)
        return None

    def _commit(self, r, actor, result):
        if not result:
            raise ValueError("模型未返回结果。")
        people = self._people(r)
        check_boundaries(result, r["closed"])
        if not actor:
            r["summary"] = check_generated(result, _policy(people), _hidden(people), 480)
            _finish(r, r["reason"] or "讨论已结束。")
            return
        text = check_generated(result["text"], _policy(people), _hidden(people), 180)
        labels, ready = result["requests"], result["ready"]
        if type(ready) is not bool or type(labels) is not list or any(k not in KINDS for k in labels):
            raise ValueError("发言格式不正确。")
        _append(r, actor, "agent", text)
        r["turn"] += 1
        r["speaker"] = ""
        if ready:
            if actor not in r["votes"]:
                r["votes"].append(actor)
        else:
            r["votes"] = []
        self._request(r, people, text, labels)
        if not _all_tickets(r):
            self._advance(r)
        self._sent[actor].append(time.time())

    def _run(self):
        while True:
            with self._cv:
                job = self._next()
            if not job:
                return
            rid, version, actor, payload = job
            try:
                model = self.core.model
                result = model.turn(payload) if actor else model.minutes(payload)
            except Exception:
                # Don't leak provider diagnostics or fall back to a script.
                result = None
            with self._cv:
                if self._stopped:
                    return
                r = self._load(rid)
                if r["version"] != version or self._end_if_invalid(r):
                    continue
                try:
                    self._commit(r, actor, result)
                except Exception:
                    # Reload to discard any partial in-memory changes if a
                    # parser, validator or proposal operation failed.
                    r = self._load(rid)
                    self._error(r)
                self._save(r, delay=self._interval if r["status"] == "running" else 0)
