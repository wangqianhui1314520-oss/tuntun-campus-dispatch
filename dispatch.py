"""TUNTUN/2: one order, one account per agent. All writes share Suite's transaction."""
import json
import re
import secrets
import time
from datetime import datetime, timezone, timedelta
from accounts import defaults, dumps, plain
from visitor_knowledge import compact, blocked_topic
import credit
import diary
import escrow
import match_one

TZ = timezone(timedelta(hours=8))
SCHEMA = """
CREATE TABLE IF NOT EXISTS one_agent(
 uid TEXT PRIMARY KEY REFERENCES users(id), profile TEXT NOT NULL, available INTEGER NOT NULL, minimum INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS one_job(
 id TEXT PRIMARY KEY REFERENCES escrow_orders(id), wave INTEGER NOT NULL DEFAULT 0,
 until_at INTEGER NOT NULL DEFAULT 0, proposal TEXT, done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS one_invite(
 id TEXT REFERENCES one_job(id), uid TEXT REFERENCES users(id), wave INTEGER NOT NULL,
 state TEXT NOT NULL, score REAL NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(id,uid));
CREATE INDEX IF NOT EXISTS invited ON one_invite(uid,state);
CREATE TRIGGER IF NOT EXISTS wave_cap BEFORE INSERT ON one_invite WHEN
 (SELECT count(*) FROM one_invite WHERE id=new.id AND wave=new.wave)>=3
 BEGIN SELECT RAISE(ABORT,'wave_cap'); END;
CREATE TABLE IF NOT EXISTS one_msg(
 seq INTEGER PRIMARY KEY, id TEXT REFERENCES one_job(id), sender TEXT, peer TEXT,
 kind TEXT NOT NULL, at INTEGER NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS msg_task ON one_msg(id,seq);
CREATE TRIGGER IF NOT EXISTS msg_update BEFORE UPDATE ON one_msg BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER IF NOT EXISTS msg_delete BEFORE DELETE ON one_msg BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TABLE IF NOT EXISTS one_field(seq INTEGER PRIMARY KEY, uid TEXT NOT NULL, before_row INTEGER NOT NULL,at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS one_lab(seq INTEGER PRIMARY KEY,uid TEXT,at INTEGER,data TEXT);
"""
TYPES = dict(invite="task.invite", screen="rule.check", proposal="offer.propose", counter="offer.counter",
             agree="deal.confirm", decline="offer.decline", picked="meal.picked",arrived="meal.arrived",
             received="meal.received", settled="points.settle", review="review.reveal",cancel="task.cancel",
             dispute="dispute.open",resolve="dispute.resolve")
SAFE = dict(invite="发出一份互助邀请，写明了时间、交接点和积分。",screen="核对了空闲时间与接单规则。",
            proposal="主人愿意按原约定帮忙。",counter="提出修改建议，请对方重新核对条件。",
            agree="双方主人确认了积分、时间和公共交接点。",picked="已经取到物品。",arrived="到了约定的公共交接点。",
            received="主人确认收到物品。",settled="主人单独授权了积分结算。",review="互评结果已揭晓。",
            dispute="交接有异议，交由管理员处理。",resolve="管理员处理完争议。",cancel="这笔互助已结束。")


def setup(c):
    c.db.executescript(SCHEMA)


def provision(c, demo=False):
    now = int(time.time())
    if demo and not c.db.execute("SELECT 1 FROM one_agent").fetchone():
        people = {c.user(r[0])['nick']:r[0] for r in c.db.execute('SELECT id FROM users')}
        for i, p in enumerate(match_one.students()):
            uid = people.get(p['nick'])
            if uid is None:
                uid = secrets.token_urlsafe(14)
                data = defaults(dict(nick=p['nick'], style=list(diary.STYLES)[i%5]))
                c.db.execute("INSERT INTO users VALUES(?,?,?,?,?,1,?)",
                             (uid,"campus_"+p["id"],secrets.token_bytes(16),secrets.token_bytes(32),dumps(data),now))
            c.db.execute("INSERT INTO one_agent VALUES(?,?,?,?)", (uid,dumps(p),1,p.get("minPoints",1)))
    for u in c.db.execute("SELECT id FROM users WHERE id NOT IN(SELECT uid FROM one_agent)").fetchall():
        c.db.execute("INSERT INTO one_agent VALUES(?,?,?,1)",(u[0],dumps(dict(building="图书馆",free="00:00-23:59")),int(demo)))
    if demo:
        for o in c.db.execute("SELECT * FROM escrow_orders WHERE status='open' AND id NOT IN(SELECT id FROM one_job)").fetchall():
            start(c,o,now)


def pool(c,uid,omit=(),task=None):
    pool = []
    for r in c.db.execute("SELECT * FROM one_agent WHERE available=1 AND uid<>?",(uid,)):
        v=r['uid']
        if v in omit or c.blocked(uid,v):
            continue
        p=c.user(v)
        if task and blocked_topic(compact(' '.join(task[k] for k in ('title','detail','pickup','dropoff'))),p['topics']):
            continue
        item=json.loads(r['profile'])
        item.update(uid=v,handle=p["handle"],nick=p['nick'],credit=credit.card(c,v)['score'],minPoints=r["minimum"])
        item.setdefault('style',p["style"])
        pool.append(item)
    return pool


def say(c,oid,sender,peer,kind,now,text,**details):
    tone = diary.style(c,sender)
    prefix = {"温柔":"嗨，","理性":"核对一下：","元气":"来啦！","学霸":"记一笔：","幽默":"小鳍播报："}.get(tone,"")
    c.db.execute("INSERT INTO one_msg(id,sender,peer,kind,at,body) VALUES(?,?,?,?,?,?)",
                 (oid,sender,peer,kind,now,dumps(dict(text=prefix+text,style=tone,**details))))


def terms(o):
    return {k:o[k] for k in ("points","deadline","dropoff")}


def describe(o):
    eta=datetime.fromtimestamp(o['deadline'],TZ).strftime("%m-%d %H:%M")
    return f"{eta} 前在{o['dropoff']}交接，互助费 {o['points']} 积分"


def start(c,o,now):
    c.db.execute("INSERT INTO one_job(id) VALUES(?)",(o['id'],))
    wave(c,o,now)


def wave(c,o,now):
    db,oid,u=c.db,o['id'],o['owner']
    job=db.execute("SELECT * FROM one_job WHERE id=?",(oid,)).fetchone()
    if not job or job['done'] or o['status']!='open' or o['deadline']<=now:
        return
    if db.execute("SELECT 1 FROM one_invite WHERE id=? AND state='waiting'",(oid,)).fetchone():
        return
    seen = {r[0] for r in db.execute("SELECT uid FROM one_invite WHERE id=?",(oid,))}
    ranked=match_one.rank(dict(o),pool(c,u,seen,o),now)
    if not ranked:
        db.execute("UPDATE one_job SET done=1 WHERE id=?",(oid,))
        return
    n=job['wave']+1
    db.execute("UPDATE one_job SET wave=?,until_at=? WHERE id=?",(n,min(now+120,o['deadline']),oid))
    for p in ranked[:3]:
        v=p['uid']
        willing=p['willing'] and o['points']>=p['minPoints']
        state="waiting" if willing else "screened"
        db.execute("INSERT INTO one_invite VALUES(?,?,?,?,?,?)",(oid,v,n,state,p['score'],p['reason'] if c.is_demo else
               (("路线较近" if p["distance"]<=300 else "路线较远")+f" · 可按时送达 · 意愿 {p['parts'][2]} · 互助信用 {p['credit']}")))
        say(c,oid,u,v,"invite",now,f"能从{o['pickup']}帮忙吗？{describe(o)}。",round=n,
            title=o['title'],pickup=o['pickup'],**terms(o))
        say(c,oid,v,u,"screen",now,"这趟合适，我先问问主人。" if willing else "这趟不合适，先不打扰主人啦。",passed=bool(willing))
    if not any(r[0]=='waiting' for r in db.execute("SELECT state FROM one_invite WHERE id=?",(oid,))):
        db.execute("UPDATE one_job SET until_at=? WHERE id=?",(now,oid))


def tick(c):
    now=int(time.time())
    provision(c)
    for r in c.db.execute("""SELECT o.*,j.until_at FROM one_job j JOIN escrow_orders o USING(id)
                   WHERE o.status='open' AND j.done=0""").fetchall():
        for pending in c.db.execute("SELECT uid FROM one_invite WHERE id=? AND state='waiting'",(r['id'],)).fetchall():
            v=pending[0]
            if r['until_at']<=now or c.blocked(v,r['owner']):
                c.db.execute("UPDATE one_invite SET state='elapsed' WHERE id=? AND uid=?",(r['id'],v))
        wave(c,r,now)
    c.db.execute("""UPDATE one_invite SET state='stopped' WHERE state='waiting'
                    AND id IN (SELECT id FROM escrow_orders WHERE closed IS NOT NULL)""")


def protect(c,u,b):
    text=" ".join(str(b.get(k,"")) for k in ("title","pickup","dropoff","detail"))
    me=c.user(u)
    if (blocked_topic(compact(text),me['topics']) or re.search(r'宿舍号|寝室号|房间号|手机号|课表|微信号|身份证|[0-9]{3,}室|\d{7}',compact(text))
        or any(v['value'] and len(compact(v['value']))>=3 and compact(v["value"]) in compact(text)
               for k,v in me['profile'].items() if k in ('phone','dorm','schedule'))):
        raise ValueError("请去掉敏感内容，改用校园公共交接点。")


def check(b,*keys):
    if not all(b.get(k) is True for k in keys):
        raise ValueError("请主人逐项确认本次操作。")


def order(c,uid,admin,k,b):
    db,now=c.db,int(time.time())
    if k=="create":
        check(b,"spend","share")
        protect(c,uid,b)
        if b.get("short") is True and c.is_demo:
            prev=db.execute("SELECT deadline FROM escrow_orders WHERE owner=? AND request=?",(uid,b.get("key"))).fetchone()
            b=dict(b,deadline=prev[0] if prev else now+15)
        out=escrow.act(c,uid,admin,k,b)
        if not db.execute("SELECT 1 FROM one_job WHERE id=?",(out["id"],)).fetchone():
            start(c,db.execute("SELECT * FROM escrow_orders WHERE id=?",(out["id"],)).fetchone(),now)
        return out
    if k=="limits":
        return escrow.act(c,uid,admin,k,b)
    oid=b.get("id")
    if type(oid)!=str:
        raise ValueError("缺少订单。")
    o=db.execute("SELECT * FROM escrow_orders WHERE id=?",(oid,)).fetchone()
    j=db.execute("SELECT * FROM one_job WHERE id=?",(oid,)).fetchone()
    if not o:
        raise ValueError("找不到订单。")
    owner,helper=o["owner"],o["helper"]
    if k in ("claim","pass"):
        inv=db.execute("SELECT * FROM one_invite WHERE id=? AND uid=? AND state='waiting'",(oid,uid)).fetchone()
        if not inv or not j or o['status']!='open' or b.get('rev')!=o['rev'] or b.get('wave')!=inv['wave'] or j["until_at"]<=now or c.blocked(uid,owner):
            raise ValueError("仅本轮受邀且通过预审的同学可响应。")
        if k=="pass":
            db.execute("UPDATE one_invite SET state='declined' WHERE id=? AND uid=?",(oid,uid))
            say(c,oid,uid,owner,'decline',now,'主人这次不方便，辛苦再问问。')
            wave(c,o,now)
            return dict(id=oid)
        check(b,"meet","share")
        offer=terms(o)
        if 'points' in b:
            if type(b['points'])!=int or not 1<=b['points']<=50 or type(b.get('deadline'))!=int or not now<b['deadline']<=now+30*86400:
                raise ValueError("请检查提议的积分及时间。")
            offer=dict(points=b['points'],deadline=b['deadline'],dropoff=escrow._text(b.get("dropoff"),36,"公共交接点"))
            protect(c,uid,offer)
        change=offer!=terms(o)
        out=escrow.act(c,uid,admin,k,b)
        db.execute("UPDATE one_job SET proposal=? WHERE id=?",(dumps(offer),oid))
        db.execute("UPDATE one_invite SET state=CASE WHEN uid=? THEN 'proposed' ELSE 'stopped' END WHERE id=? AND state='waiting'",(uid,oid))
        say(c,oid,uid,owner,"counter" if change else "proposal",now,
            ("主人想调整一下：" if change else "主人愿意帮忙，")+describe(offer)+"，可以吗？",**offer,
            **({"changes":[label for k,label in zip(("points","deadline","dropoff"),("积分","时间","交接点")) if offer[k]!=o[k]]} if change else {}))
        return out
    if k=="accept":
        check(b,"meet","spend","share")
        if j and j["proposal"]:
            offer=json.loads(j["proposal"])
            if owner!=uid or o['status']!='claimed' or offer["deadline"]<=now:
                raise ValueError("提议失效或已过期。")
            if offer!=terms(o):
                protect(c,uid,offer)
                diff=offer['points']-o['points']
                escrow.check_amount(db,uid,offer['points'],now,diff)
                escrow._post(db,oid,uid,'extra' if diff>0 else 'reduce',abs(diff),now)
                db.execute("UPDATE escrow_orders SET points=?,deadline=?,dropoff=? WHERE id=?",
                           (offer['points'],offer['deadline'],offer['dropoff'],oid))
        else:
            offer=terms(o)
    if k=="release":
        check(b,"spend")
    out=escrow.act(c,uid,admin,k,b)
    if not j:
        return out
    if k=="decline":
        db.execute("UPDATE one_invite SET state='declined' WHERE id=? AND uid=?",(oid,helper))
        db.execute("UPDATE one_job SET proposal=NULL WHERE id=?",(oid,))
        say(c,oid,uid,helper if uid==owner else owner,"decline",now,"这次没有谈妥，撤回本次约定。")
        wave(c,db.execute("SELECT * FROM escrow_orders WHERE id=?",(oid,)).fetchone(),now)
    elif k=="accept":
        say(c,oid,owner,helper,"agree",now,"主人确认啦！"+describe(offer)+"。",**offer)
    elif helper and k in ("pickup","arrive","receive","release","dispute","cancel"):
        kind={"pickup":"picked","arrive":"arrived","receive":"received","release":"settled"}.get(k,k)
        say(c,oid,uid,helper if uid==owner else owner,kind,now,SAFE[kind])
    return out




def story(c,uid):
    rows=[]
    for o in c.db.execute("""SELECT o.*,r.published FROM escrow_orders o JOIN one_job j USING(id)
         LEFT JOIN cr_round r USING(id) WHERE o.helper IS NOT NULL AND (o.owner=? OR o.helper=?)
         AND EXISTS (SELECT 1 FROM one_msg m WHERE m.id=o.id AND m.kind='agree') ORDER BY updated DESC""",(uid,uid)):
        oid=o['id']
        steps=[]
        for m in c.db.execute("SELECT * FROM one_msg WHERE id=? AND (sender=? OR peer=?) ORDER BY seq",(oid,o['helper'],o['helper'])):
            kind=m['kind']
            if kind not in SAFE:
                continue
            steps.append(dict(kind=kind,at=m['at'],side="me" if uid==m['sender'] else "peer",text=SAFE[kind] if kind!="counter" else "提出调整"+"、".join(json.loads(m["body"]).get("changes",[]))+"，等待确认。"))
        for e in c.db.execute("SELECT * FROM escrow_events WHERE id=? AND action IN('resolve','expire','timeout') ORDER BY seq",(oid,)):
            kind=dict(resolve='resolve',expire='cancel',timeout='dispute')[e['action']]
            steps.append(dict(kind=kind,at=e['at'],side='system',text=SAFE[kind]))
        if o['published'] and c.db.execute("SELECT 1 FROM cr_vote WHERE id=?",(oid,)).fetchone():
            steps.append(dict(kind="review",at=o['published'],side="system",text=SAFE['review']))
        rows.append(dict(id=oid,status=o['status'],role='owner' if uid==o['owner'] else 'helper',
                         at=steps[-1]['at'],steps=sorted(steps,key=lambda s:s['at'])))
    return rows


def attach(c,uid,admin,data):
    db=c.db
    clean=[]
    for o in data["orders"]:
        oid=o["id"]
        j=db.execute("SELECT * FROM one_job WHERE id=?",(oid,)).fetchone()
        if not j:
            if o['status']!='open' or uid==o["owner"] or admin:
                clean.append(o)
            continue
        own=o['owner']==uid
        inv=db.execute("SELECT * FROM one_invite WHERE id=? AND uid=? AND state='waiting'",(oid,uid)).fetchone()
        if not (own or uid==o["helper"] or inv or admin):
            continue
        clean.append(o)
        send=[]
        if own:
            for r in db.execute("SELECT * FROM one_invite WHERE id=? ORDER BY rowid",(oid,)):
                p=c.user(r["uid"])
                send.append(dict(nick=p['nick'],handle=p['handle'] if c.is_demo else None,
                          wave=r['wave'],state=r['state'],score=r['score'],reason=r['reason']))
        messages=[]
        for m in db.execute("SELECT * FROM one_msg WHERE id=? AND (sender=? OR peer=?) ORDER BY seq",(oid,uid,uid)):
            messages.append({"v":"2.0","id":"m"+str(m["seq"]),"taskId":oid,"from":m["sender"],"to":m["peer"],
                    "type":TYPES[m["kind"]],"at":datetime.fromtimestamp(m["at"],TZ).isoformat(),
                    "body":json.loads(m["body"])})
        o["a2a"]=dict(wave=j['wave'],until=j["until_at"],done=bool(j["done"]),invited=bool(inv),
                proposal=json.loads(j["proposal"]) if j["proposal"] and (own or uid==o["helper"]) else None,
                sends=send,messages=messages)
        if c.is_demo:
            o["switchTo"]=c.user(o["helper"] if own else o["owner"])["handle"] if not own or o["helper"] else None
    data["orders"]=clean


def field(c,uid):
    """Freeze cohort membership by insertion order, never discard a timeout."""
    start=c.db.execute("SELECT * FROM one_field WHERE uid=? ORDER BY seq DESC LIMIT 1",(uid,)).fetchone()
    if not start:
        return None
    rows=[]
    for r in c.db.execute("""SELECT o.id,o.status,o.title,j.wave FROM escrow_orders o
              JOIN one_job j ON o.id=j.id WHERE o.owner=? AND o.rowid>? ORDER BY o.rowid LIMIT 10""",
              (uid,start["before_row"])):
        contacts=[dict(wave=q[0],count=q[1]) for q in c.db.execute(
            "SELECT wave,count(*) FROM one_invite WHERE id=? GROUP BY wave ORDER BY wave",(r["id"],))]
        # Count only actual mutually confirmed orders. Subsequent withdrawal after agreement
        # does not silently drop a row, and a bare offer isn't counted as a successful deal.
        accepted=c.db.execute("SELECT 1 FROM one_msg WHERE id=? AND kind='agree'",(r["id"],)).fetchone()
        rows.append(dict(r,contacts=contacts,confirmed=bool(accepted)))
    solved=sum(q["confirmed"] for q in rows)
    return dict(at=start["at"],results=rows,solved=solved,avg=sum(q["wave"] for q in rows)/10 if solved==10 else None)


def view(c,uid,admin):
    r=c.db.execute("SELECT * FROM one_agent WHERE uid=?",(uid,)).fetchone()
    recent=c.db.execute("SELECT data FROM one_lab WHERE uid=? ORDER BY seq DESC LIMIT 1",(uid,)).fetchone()
    n=c.db.execute("SELECT count(*) FROM one_agent WHERE available=1").fetchone()[0]
    return dict(count=n,field=field(c,uid),minimum=r["minimum"],available=bool(r["available"]),
        building=json.loads(r["profile"])["building"],lab=json.loads(recent[0]) if recent else None,
        roster=match_one.students() if c.is_demo else [])


def act(c,uid,admin,key,b):
    now=int(time.time())
    if key=="begin":
        check(b,"confirm")
        before=c.db.execute("SELECT coalesce(max(rowid),0) FROM escrow_orders").fetchone()[0]
        c.db.execute("INSERT INTO one_field(uid,before_row,at) VALUES(?,?,?)",(uid,before,now))
        return {}
    if key=="parse":
        return match_one.parse(plain(b.get("text"),200),now)
    if key=="prefs":
        loc=plain(b.get("building"),24)
        minimum=b.get("minimum")
        if type(minimum)!=int or not 1<=minimum<=50 or type(b.get("available"))!=bool:
            raise ValueError("请核对预审条件。")
        protect(c,uid,dict(pickup=loc))
        profile=json.loads(c.db.execute("SELECT profile FROM one_agent WHERE uid=?",(uid,)).fetchone()[0])
        profile.update(building=loc,start=loc)
        c.db.execute("UPDATE one_agent SET profile=?,minimum=?,available=? WHERE uid=?",(dumps(profile),minimum,b['available'],uid))
        if b["available"]:
            c.db.execute("UPDATE one_job SET done=0 WHERE id IN(SELECT id FROM escrow_orders WHERE status='open')")
        for r in c.db.execute("SELECT id,points FROM escrow_orders WHERE status='open'").fetchall():
            if not b['available'] or r['points']<minimum:
                c.db.execute("UPDATE one_invite SET state='screened' WHERE id=? AND uid=? AND state='waiting'",(r["id"],uid))
        return {}
    if key!="run" or not c.is_demo:
        raise ValueError("此操作仅用于本机虚拟匹配实测。")
    queries=b.get('requests')
    if not isinstance(queries,list) or len(queries)!=10:
        raise ValueError("请逐行填写十条求助。")
    c.allow(uid,"lab",10,60)
    students=pool(c,uid)
    report=[]
    for i,raw in enumerate(queries):
        text=plain(raw,160)
        protect(c,uid,dict(title=text))
        task=match_one.parse(text,now)
        for k,v in dict(title=text,pickup="第二食堂",dropoff="图书馆东门",points=6,deadline=now+2700).items():
            task[k]=task.get(k) or v
        invalid=task.get("invalid") or task.get("expired") or not 1<=task['points']<=50 or task['deadline']<=now
        ranked=[] if invalid else match_one.rank(task,students,now)
        rounds=[]
        accepted=None
        for start_at in range(0,len(ranked),3):
            contacts=[]
            for p in ranked[start_at:start_at+3]:
                ok=p["willing"] and p["minPoints"]<=task["points"]
                yes=not accepted and ok and match_one.simulate_owner(task,p,now)
                contacts.append(dict(nick=p['nick'],score=p['score'],reason=p['reason'],parts=p['parts'],
                                     screen=p['screen'],passRule=bool(ok),accepted=bool(yes)))
                if yes:
                    accepted=p['nick']
            rounds.append(contacts)
            if accepted:
                break
        report.append(dict(n=i+1,text=text,rounds=rounds,accepted=accepted,
                           note="时间或积分不符合要求" if invalid else "" if accepted else "没有可接单同学"))
    solved=sum(bool(q['accepted']) for q in report)
    avg=sum(len(q["rounds"]) for q in report)/10 if solved==10 else None
    result=dict(when=now,results=report,solved=solved,avg=avg,maxContacts=max((len(r) for q in report for r in q["rounds"]),default=0))
    c.db.execute("INSERT INTO one_lab(uid,at,data) VALUES(?,?,?)",(uid,now,dumps(result)))
    return result


