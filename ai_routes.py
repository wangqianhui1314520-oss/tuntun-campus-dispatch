"""Keep slow model inference out of the order transaction and service lock."""
from contextlib import contextmanager
import sqlite3
import threading
import time
import os
import re
import json

import markyin
import vault

OFFLINE = os.environ.get("TUN_OFFLINE") == "1"
FIELDS = ("kind","start","end","now","deadline")
config_lock = threading.Lock()


def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS ai_settings (id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL)")
    c.execute("INSERT OR IGNORE INTO ai_settings VALUES (1,1)")


def state(c):
    available = not OFFLINE and vault.valid(vault.read())
    return {"configured": available, "enabled": available and bool(c.execute(
        "SELECT enabled FROM ai_settings WHERE id=1").fetchone()[0]),
        "offline":OFFLINE, "model":markyin.MODEL}


@contextmanager
def database(service):
    with service.lock:
        db = sqlite3.connect(service.DB)
        try:
            with db:
                yield db
        finally:
            db.close()


def check_input(line,service):
    if not service.text(line,500) or re.search(r"(?:\d[ \-]?){7,}|sk-[A-Za-z0-9_-]{12,}|[\w.+-]+@[\w.-]+\.\w+",line,re.I):
        raise ValueError("求助中请勿填写密钥、联系方式或学号")


def parse(data, service):
    line=data['text']
    check_input(line, service)
    with database(service) as c:
        st = state(c)
        use = data.get("ai",st["enabled"])
        if type(use) is not bool:
            raise ValueError("请选择解析模式")
        key = vault.read() if st["enabled"] and use else ""
        cfg = json.loads(c.execute("SELECT cfg FROM settings").fetchone()[0])
    source=line if re.search(r'(现在|此刻|发起时间|当前时间)\s*(是|为)?\s*[零一二两三四五六七八九十0-9]',line) else "现在 "+time.strftime("%H:%M")+"，"+line
    item=markyin.parse_order(source,cfg,use and st["enabled"],key)
    if not item.get('now'):
        item=markyin.fallback(line,cfg,item['parser'].get('note',''))
    item['text']=line
    if use and not st["enabled"]:
        item["parser"]["note"] = "本机未启用模型"
    return item,200


def configure(data, sid, service):
    action = data.get("action")
    with database(service) as c:
        if service.sessions.get(sid,0)<time.time():
            return {"error":"请先登录企业工作台"},401
        if OFFLINE:
            raise ValueError("正在强制离线运行")
        if action not in ("test","save","on","off","forget"):
            raise ValueError("操作无效")
    if not config_lock.acquire(blocking=False):
        raise ValueError("正在更新模型设置，请稍后再试")
    try:
        msg = ""
        if action in ("test","save"):
            key = data.get("key") or (vault.read() if action=="test" else "")
            if not vault.valid(key):
                raise ValueError("请输入有效的密钥")
            sample = "现在11:40，从一食堂带饭到图书馆，12:15前送到"
            try:
                row, ms = markyin.structured(sample,["一食堂","图书馆"],key)
                t = markyin.normalize(sample,row,["一食堂","图书馆"])
                if [t[k] for k in FIELDS] != ["带饭","一食堂","图书馆","11:40","12:15"]:
                    raise ValueError
            except markyin.Unavailable as exc:
                raise ValueError("模型连接失败："+str(exc)) from None
            except (TypeError,ValueError):
                raise ValueError("模型响应不符合字段格式，请检查服务配置") from None
            msg = "已连接 · %.1f 秒" % (ms/1000)
        with database(service) as c:
            if service.sessions.get(sid,0)<time.time():
                return {"error":"登录已过期"},401
            if action=="save":
                vault.save(key)
            elif action=="forget":
                vault.clear()
            elif action=="on" and not vault.valid(vault.read()):
                raise ValueError("请先保存本机密钥")
            if action!="test":
                c.execute("UPDATE ai_settings SET enabled=? WHERE id=1",(int(action in ("on","save")),))
                service.audit(c,{"save":"更新模型凭据并启用 Kimi","on":"启用 Kimi","off":"关闭 Kimi","forget":"清除 Kimi 凭据"}[action])
            return {"ai":state(c),"message":msg},200
    finally:
        config_lock.release()
