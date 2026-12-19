"""Local operator tools. No web user may promote themselves."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import time
from accounts import handle_of
from server import data_file
from escrow import _audit


def manage(path, op, arg=None, demo=False):
    path=Path(path)
    if not path.is_file():
        raise ValueError("请先启动相应版本的服务，建立独立数据库。")
    with closing(sqlite3.connect(path.as_uri()+"?mode=rw",uri=True,timeout=10)) as db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if bool(db.execute("SELECT demo FROM plus_mode").fetchone()[0]) != demo:
            raise ValueError("数据库类型不一致。")
        if op=="backup":
            directory=path.parent/"backups"
            directory.mkdir(mode=0o700,exist_ok=True)
            filename=directory/(path.stem+"-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+".sqlite3")
            filename.touch(mode=0o600, exist_ok=False)
            with closing(sqlite3.connect(filename)) as dest:
                db.backup(dest)
                if dest.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or dest.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("备份校验未通过。")
                with dest:
                    dest.execute("DELETE FROM sessions")
                dest.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            return str(filename)
        if op=="audit":
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='escrow_orders'").fetchone():
                raise ValueError("本项目没有积分账本。")
            db.execute("BEGIN")
            result=_audit(db)
            if not result['ok'] or db.execute("PRAGMA quick_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("校验失败，请联系负责人核对账目。")
            return "OK issued={issued} available={available} frozen={frozen} difference={difference}".format(**result)
        if op=="admins":
            return ", ".join(r[0] for r in db.execute(
                "SELECT handle FROM plus_admin a JOIN users u ON a.uid=u.id ORDER BY handle")) or "尚未指定管理员"
        if op not in ("grant","revoke") or demo:
            raise ValueError("仅可为账号版授权。")
        handle=handle_of(arg)
        with db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT id FROM users WHERE handle=?", (handle,)).fetchone()
            if row is None:
                raise ValueError("该账号尚未注册。")
            uid=row[0]
            if op=="grant":
                n=db.execute("INSERT OR IGNORE INTO plus_admin VALUES(?,?)",(uid,int(time.time()))).rowcount
            else:
                n=db.execute("DELETE FROM plus_admin WHERE uid=?", (uid,)).rowcount
            if not n:
                return "权限未变化。"
            db.execute("DELETE FROM sessions WHERE uid=?", (uid,))
            db.execute("CREATE TABLE IF NOT EXISTS plus_grants(uid TEXT, action TEXT, at INTEGER)")
            db.execute("INSERT INTO plus_grants VALUES(?,?,?)",(uid,op,int(time.time())))
            return f"{op} {handle} OK · 该账号请重新登录"


if __name__=="__main__":
    p=argparse.ArgumentParser(description="豚豚运营工具 · 账号版默认，演示库需 --demo")
    p.add_argument("command",choices=["admins","grant","revoke","backup","audit"])
    p.add_argument("handle",nargs="?")
    p.add_argument("--demo",action="store_true")
    a=p.parse_args()
    try:
        print(manage(data_file(a.demo),a.command,a.handle,a.demo))
    except (sqlite3.Error,ValueError,OSError) as e:
        p.error(str(e))
