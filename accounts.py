"""Persistent accounts and owner-scoped operations. A single worker owns SQLite."""
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata

from rooms import Rooms
from visitor_knowledge import compact, blocked_topic


FIELDS = {
    "hobby": ("private", "public"), "building": ("private", "ask"),
    "phone": ("private",), "dorm": ("private",), "schedule": ("private",),
    "location": ("private", "ask"),
}
DEFAULT_TOPICS = ["校园贷", "赌博", "辱骂", "威胁"]
AVATARS = ("whale", "cat", "bear", "rabbit", "fox", "panda")
TTL = 7 * 24 * 3600
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, handle TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, digest BLOB NOT NULL,
 data TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 hash BLOB PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_uid ON sessions(uid);
CREATE TABLE IF NOT EXISTS contacts (
 a TEXT NOT NULL REFERENCES users(id), b TEXT NOT NULL REFERENCES users(id),
 sender TEXT NOT NULL, accepted INTEGER NOT NULL DEFAULT 0, updated INTEGER NOT NULL,
 PRIMARY KEY(a,b), CHECK(a<b)
);
CREATE TABLE IF NOT EXISTS blocks (
 owner TEXT NOT NULL REFERENCES users(id), other TEXT NOT NULL REFERENCES users(id),
 PRIMARY KEY(owner,other)
);
CREATE TABLE IF NOT EXISTS private_thread (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL REFERENCES users(id),
 role TEXT NOT NULL, text TEXT NOT NULL, time TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS private_by_uid ON private_thread(uid,seq);
CREATE TABLE IF NOT EXISTS usage (
 uid TEXT NOT NULL REFERENCES users(id), day TEXT NOT NULL, calls INTEGER NOT NULL,
 PRIMARY KEY(uid,day)
);
"""

class NeedLogin(Exception):
    pass


class Changed(ValueError):
    pass


class Throttled(ValueError):
    pass


def plain(value, maxlen, minimum=1, field="内容"):
    if type(value) is not str:
        raise ValueError(f"请检查{field}。")
    value = " ".join(value.split())
    if not minimum <= len(value) <= maxlen or any(unicodedata.category(c) in ("Cs","Cc","Cf") for c in value):
        raise ValueError(f"{field}需为 {minimum} 至 {maxlen} 个字符。")
    return value


def handle_of(value):
    if type(value) is not str or not re.fullmatch(r"[a-zA-Z0-9_]{3,24}", value.strip()):
        raise ValueError("账号需为 3 至 24 位字母、数字或下划线。")
    return value.strip().lower()


def validate_password(pw):
    if type(pw) is not str or not 8 <= len(pw) <= 100 or not pw.strip():
        raise ValueError("密码需为 8 至 100 个字符。")
    return pw


def derive(pw, salt):
    return hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=32768, r=8, p=1,
                          maxmem=64*1024*1024, dklen=32)


def hashed(token):
    return hashlib.sha256(token.encode("utf-8")).digest()


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def identity(body):
    if body.get("avatar", "whale") not in AVATARS:
        raise ValueError("请选择一个可用头像。")
    data = dict(nick=plain(body.get("nick"), 12, field="昵称"),
                bot=plain(body.get("bot", "豚豚"), 12, field="分身名字"),
                style=plain(body.get("style", "温和细心"), 30, field="交流风格"),
                avatar=body.get("avatar", "whale"))
    if any(re.search(r"(?i)https?://|sk-|@{1}|\d{7,}", d) for d in data.values()):
        raise ValueError("请使用昵称和简短的风格描述，不要包含号码、链接或邮箱。")
    if data["bot"] in ("系统", "主持人", "记录员", "主人", "管理员"):
        raise ValueError("请换一个容易区分的分身名字。")
    return data


def defaults(body):
    profile = {k: {"value": "", "mode": "ask" if k == "location" else "private"} for k in FIELDS}
    return dict(identity(body), profile=profile, bio="", topics=DEFAULT_TOPICS.copy(), rate=5)


def settings(body):
    data = identity(body)
    topics, rate = body.get("topics"), body.get("rate")
    if type(rate) is not int or not 1 <= rate <= 30:
        raise ValueError("每 30 秒的消息数应为 1 至 30。")
    if type(topics) is not list or len(topics) > 12:
        raise ValueError("最多设置 12 个敏感话题。")
    words = list(dict.fromkeys(plain(t,16,field="话题") for t in topics))
    if not all(compact(t) for t in words):
        raise ValueError("敏感话题须包含文字或数字。")
    profile = body.get("profile")
    if type(profile) is not dict or set(profile) != set(FIELDS):
        raise ValueError("请检查隐私字段是否完整。")
    safe = {}
    for key, modes in FIELDS.items():
        entry = profile[key]
        if type(entry) is not dict or entry.get("mode") not in modes:
            raise ValueError("这项资料不支持所选公开方式。")
        value = plain(entry.get("value"), 120, 0, "资料值")
        if entry["mode"] == "public" and re.search(r"(?i)sk-|https?://|@|\d{7,}", value):
            raise ValueError("公开字段请勿填写号码、链接或邮箱。")
        safe[key] = dict(mode=entry["mode"], value=value)
    visible = [data["nick"],data["bot"],data["style"]]
    if safe["hobby"]["mode"]=="public":
        visible.append(safe["hobby"]["value"])
    for k,v in safe.items():
        hidden = compact(v["value"])
        if k!="hobby" and len(hidden)>=2 and any(hidden in compact(out) for out in visible):
            raise ValueError("公开内容包含私密资料，请删除后再试。")
    return dict(data, profile=safe, bio=plain(body.get("bio", ""), 80, 0, "分身偏好"),
                topics=words, rate=rate)


class Core:
    def __init__(self, database, model):
        self.db = sqlite3.connect(str(database), isolation_level=None, check_same_thread=False, timeout=8)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.lock = threading.RLock()
        self.model, self.enabled = model, model.enabled
        self._limits = {}
        self._active = set()
        self._hash_slots = threading.BoundedSemaphore(3)
        self.daily = max(1, int(os.environ.get("TUNTUN_DAILY", "120")))
        self.rooms = Rooms(self)

    def close(self):
        self.rooms.close()
        with self.lock:
            self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def allow(self, uid, key, limit, seconds):
        now = time.monotonic()
        with self.lock:
            if len(self._limits) > 4096:
                self._limits = {k: q for k, q in self._limits.items() if q and now-q[-1] < 3600}
            queue = self._limits.setdefault((uid, key), deque())
            while queue and queue[0] <= now-seconds:
                queue.popleft()
            if len(queue) >= limit:
                raise Throttled("操作太频繁，请稍后再试。")
            queue.append(now)

    def quota(self, uid):
        today = datetime.now(timezone.utc).date().isoformat()
        with self.lock:
            cursor = self.db.execute("""INSERT INTO usage VALUES(?,?,1)
                ON CONFLICT(uid,day) DO UPDATE SET calls=calls+1 WHERE calls<?""",
                (uid,today,self.daily))
            if not cursor.rowcount:
                raise Throttled("今日 AI 任务额度已用完，请明天再试。")

    def user(self, uid):
        row = self.db.execute("SELECT id,handle,data,version FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            raise ValueError("账号不存在。")
        return dict(json.loads(row["data"]), id=row["id"], handle=row["handle"], version=row["version"])

    def _save(self, uid, data):
        safe = {k: data[k] for k in ("nick","bot","style","avatar","bio","profile","topics","rate")}
        self.db.execute("UPDATE users SET data=?,version=version+1 WHERE id=?", (dumps(safe),uid))
        self.rooms.changed(uid)

    def _session(self, uid):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        self.db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        self.db.execute("INSERT INTO sessions VALUES (?,?,?)", (hashed(token), uid, now + TTL))
        self.db.execute("""DELETE FROM sessions WHERE hash IN (SELECT hash FROM sessions
                       WHERE uid=? ORDER BY rowid DESC LIMIT -1 OFFSET 10)""", (uid,))
        return token

    def auth(self, token):
        if not token or type(token) is not str or len(token)>100:
            return None
        row = self.db.execute("SELECT uid FROM sessions WHERE hash=? AND expires>?",
                              (hashed(token),time.time())).fetchone()
        return row[0] if row else None

    def _hash(self, pw, salt):
        if not self._hash_slots.acquire(False):
            raise Throttled("当前登录较多，请稍后再试。")
        try:
            return derive(pw, salt)
        finally:
            self._hash_slots.release()

    def authenticate(self, action, body, address, token):
        handle = handle_of(body.get("handle"))
        password = validate_password(body.get("password"))
        self.allow(address, "auth", 30, 60)
        if action == "register":
            self.allow(address, "signup", 12, 600)
            info = defaults(body)
            salt = secrets.token_bytes(16)
            digest = self._hash(password,salt)
            uid = secrets.token_urlsafe(14)
            with self.lock, self.transaction():
                try:
                    self.db.execute("INSERT INTO users VALUES (?,?,?,?,?,1,?)",
                                    (uid,handle,salt,digest,dumps(info),int(time.time())))
                except sqlite3.IntegrityError:
                    raise ValueError("此账号已被使用，请换一个账号。") from None
                if token:
                    self.db.execute("DELETE FROM sessions WHERE hash=?", (hashed(token),))
                return self._session(uid)
        if action != "login":
            raise ValueError("未知登录方式。")
        self.allow(handle, "attempt", 10, 300)
        with self.lock:
            row = self.db.execute("SELECT id,salt,digest FROM users WHERE handle=?", (handle,)).fetchone()
        test = self._hash(password, row["salt"] if row else bytes(16))
        if not row or not hmac.compare_digest(row["digest"],test):
            raise ValueError("账号或密码不正确。")
        with self.lock, self.transaction():
            if not self.db.execute("SELECT 1 FROM users WHERE id=? AND digest=?", (row["id"],test)).fetchone():
                raise Changed("密码已修改，请重新登录。")
            self._limits.pop((handle,"attempt"),None)
            if token:
                self.db.execute("DELETE FROM sessions WHERE hash=?", (hashed(token),))
            return self._session(row["id"])

    def password(self, uid, token, body):
        self.allow(uid, "password", 6, 300)
        old, new = validate_password(body.get("oldPassword")), validate_password(body.get("newPassword"))
        if old == new:
            raise ValueError("新密码不能与旧密码相同。")
        with self.lock:
            row = self.db.execute("SELECT salt,digest FROM users WHERE id=?", (uid,)).fetchone()
        if not hmac.compare_digest(row["digest"],self._hash(old,row["salt"])):
            raise ValueError("原密码不正确。")
        salt = secrets.token_bytes(16)
        digest = self._hash(new,salt)
        with self.lock, self.transaction():
            if self.auth(token) != uid:
                raise NeedLogin
            if not self.db.execute("UPDATE users SET digest=?,salt=? WHERE id=? AND digest=?",
                                   (digest,salt,uid,row["digest"])).rowcount:
                raise Changed("账号状态已变化，请重新登录。")
            self.db.execute("DELETE FROM sessions WHERE uid=?", (uid,))
            return self._session(uid)

    def blocked(self, uid, peer):
        return bool(self.db.execute("""SELECT 1 FROM blocks WHERE
            (owner=? AND other=?) OR (owner=? AND other=?)""", (uid,peer,peer,uid)).fetchone())

    def friends(self, uid, peer):
        return bool(self.db.execute("SELECT 1 FROM contacts WHERE a=? AND b=? AND accepted=1",
                                    sorted((uid,peer))).fetchone()) and not self.blocked(uid,peer)

    def _friends_view(self, uid):
        result = []
        def contact(peer, status):
            person = self.user(peer)
            item = {k:person[k] for k in ("id","handle","nick","bot","avatar","style")}
            item["status"] = status
            item["public"] = {k:v["value"] for k,v in person["profile"].items()
                              if status=="friend" and v["mode"]=="public" and v["value"]}
            result.append(item)
        for row in self.db.execute("""SELECT * FROM contacts WHERE a=? OR b=?
                                     ORDER BY updated DESC""", (uid,uid)):
            peer = row["a"] if row["b"] == uid else row["b"]
            contact(peer,"friend" if row["accepted"] else "outgoing" if row["sender"]==uid else "incoming")
        for row in self.db.execute("SELECT other FROM blocks WHERE owner=?", (uid,)):
            contact(row["other"],"blocked")
        return result

    def _friend(self, uid, action, body):
        if action == "request":
            self.allow(uid,"add",12,60)
            row = self.db.execute("SELECT id FROM users WHERE handle=?",
                                  (handle_of(body.get("handle")),)).fetchone()
            if not row or self.blocked(uid,row[0]):
                raise ValueError("找不到该账号，或当前暂不接受申请。")
            peer = row[0]
        else:
            peer = plain(body.get("uid"),40)
        if uid==peer:
            raise ValueError("不能将自己添加为好友。")
        pair = sorted((uid,peer))
        row = self.db.execute("SELECT * FROM contacts WHERE a=? AND b=?",pair).fetchone()
        if action == "unblock":
            if not self.db.execute("DELETE FROM blocks WHERE owner=? AND other=?", (uid,peer)).rowcount:
                raise ValueError("该账号不在黑名单。")
            return
        if action == "request":
            if row:
                raise ValueError("你们已是好友或已有待处理的申请。")
            self.db.execute("INSERT INTO contacts VALUES(?,?,?,0,?)",(*pair,uid,time.time()))
            return
        if not row:
            raise Changed("好友关系已变化，请刷新。")
        if action == "accept" and not row["accepted"] and row["sender"] != uid:
            self.db.execute("UPDATE contacts SET accepted=1,updated=? WHERE a=? AND b=?",(time.time(),*pair))
        elif (action=="block" or (action=="decline" and not row["accepted"])
              or (action=="remove" and row["accepted"])):
            if action=="block":
                self.db.execute("INSERT INTO blocks VALUES(?,?)",(uid,peer))
            self.db.execute("DELETE FROM contacts WHERE a=? AND b=?",pair)
            if action in ("block","remove"):
                self.rooms.changed(uid,peer)
        else:
            raise ValueError("这项好友操作不适用于当前关系。")

    def history(self, uid):
        rows = self.db.execute("""SELECT role,text,time FROM private_thread
            WHERE uid=? ORDER BY seq DESC LIMIT 60""",(uid,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def state(self, token):
        with self.lock:
            uid = self.auth(token)
            if not uid:
                return dict(me=None, ai=self.enabled)
            return dict(me=self.user(uid), ai=self.enabled, friends=self._friends_view(uid),
                        rooms=self.rooms.view(uid), assistant=self.history(uid))

    def _assistant(self, uid, token, body):
        text = plain(body.get("text"),500,field="消息")
        with self.lock:
            if self.auth(token) != uid:
                raise NeedLogin
            if not self.enabled:
                raise ValueError("请先由服务管理员配置 DeepSeek。")
            if uid in self._active:
                raise Changed("分身正在处理上一条消息。")
            me = self.user(uid)
            if blocked_topic(compact(text), me["topics"]):
                raise ValueError("这条消息触发了你的敏感话题设置。")
            self.allow(uid,"assistant",me["rate"],30)
            self.quota(uid)
            history = self.history(uid)
            if hasattr(self, "personalize"):
                me = self.personalize(self, uid, me)
            self._active.add(uid)
        try:
            reply, hidden = self.model.assistant(text, history, me)
            if not reply or not isinstance(reply,str) or not isinstance(hidden,(list,tuple,set)):
                raise ValueError("回复格式无效，请稍后重试。")
            with self.lock, self.transaction():
                if self.auth(token) != uid:
                    raise NeedLogin
                now = self.user(uid)
                if hasattr(self,"personalize") and self.personalize(self,uid,now) != me:
                    raise Changed("性格、记忆或授权已变化，本轮未保存，请重试。")
                if now["version"] != me["version"]:
                    raise Changed("处理期间设置发生变化，本轮未修改，请重试。")
                if blocked_topic(compact(reply), me["topics"]):
                    raise ValueError("这条回复触发了你的敏感话题设置。")
                changed = False
                for field in hidden:
                    if field not in FIELDS:
                        raise ValueError("未找到对应授权项。")
                    if now["profile"][field]["mode"] != "private":
                        now["profile"][field]["mode"] = "private"
                        changed = True
                if changed:
                    self._save(uid,now)
                stamp = datetime.now().strftime("%m-%d %H:%M")
                self.db.executemany("INSERT INTO private_thread(uid,role,text,time) VALUES(?,?,?,?)",
                                    [(uid,"me",text,stamp),(uid,"ai",reply,stamp)])
                self.db.execute("""DELETE FROM private_thread WHERE uid=? AND seq NOT IN
                                (SELECT seq FROM private_thread WHERE uid=? ORDER BY seq DESC LIMIT 60)""",(uid,uid))
            return {"changed":changed}
        finally:
            with self.lock:
                self._active.discard(uid)

    def command(self, token, action, body, expected=""):
        with self.lock:
            uid = self.auth(token)
            if not uid:
                raise NeedLogin
            if expected and uid!=expected:
                raise Changed("当前登录账号已更换，请刷新。")
            self.allow(uid, "actions", 90, 60)
            if action == "logout":
                self.db.execute("DELETE FROM sessions WHERE hash=?", (hashed(token),))
                return {}
            if action == "settings":
                data = settings(body)
                with self.transaction():
                    me = self.user(uid)
                    if body.get("version",me["version"]) != me["version"]:
                        raise Changed("设置已变化，请刷新后再修改。")
                    if any(me[k]!=v for k,v in data.items()):
                        self._save(uid,data)
                return {}
            if action.startswith("friend/"):
                with self.transaction():
                    self._friend(uid,action[7:],body)
                return {}
            if action.startswith("room/"):
                return self.rooms.command(uid,action[5:],body) or {}
            if action == "assistant/clear":
                if uid in self._active:
                    raise Changed("请等当前回复完成后再清空。")
                self.db.execute("DELETE FROM private_thread WHERE uid=?", (uid,))
                return {}
        if action == "assistant":
            return self._assistant(uid, token, body)
        raise ValueError("没有此操作。")
