"""Persistent peer-to-peer campus orders."""
import hashlib
import secrets
import uuid
import re
import math
import json
import time
import sqlite3
from datetime import datetime
import engine
import ai_routes

ACTIVE = ('accepted','moving','delivered')
CLOSED = ('done','cancelled','expired')
KINDS = ['带饭','取件','打印','借物','其他']
SESSION_AGE = 90 * 86400
INVITATION_LIFE = 180
BAD_LOGINS = []


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS members (
       id TEXT PRIMARY KEY, username TEXT UNIQUE, salt TEXT, pwd TEXT,
       profile TEXT NOT NULL, seen REAL NOT NULL, created REAL NOT NULL
    );
    CREATE TABLE IF NOT EXISTS member_sessions (
       digest TEXT PRIMARY KEY, member TEXT NOT NULL, expiry REAL NOT NULL
    );
    CREATE TABLE IF NOT EXISTS jobs (
       id TEXT PRIMARY KEY, publisher TEXT NOT NULL, client_id TEXT NOT NULL,
       worker TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL,
       body TEXT NOT NULL, UNIQUE(publisher,client_id)
    );
    CREATE INDEX IF NOT EXISTS publisher_idx ON jobs(publisher,created);
    CREATE INDEX IF NOT EXISTS worker_idx ON jobs(worker,created);
    CREATE INDEX IF NOT EXISTS status_idx ON jobs(status,created);
    """)


def js(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def check(ok, message='请检查填写内容'):
    if not ok:
        raise ValueError(message)


def field(s, limit=300):
    check(isinstance(s,str) and 0<len(s.strip())<=limit,'请填写 1–%d 个字'%limit)
    check(not re.search(r'[\x00-\x1f<>]|(?:\d[ -]?){7,}|sk-[a-z0-9_-]{10,}|\w+@\w+\.',s,re.I),'请勿填写电话、学号、邮箱、密钥或特殊符号')
    return s.strip()


def when(ts=None):
    return datetime.fromtimestamp(ts or time.time()).strftime('%Y-%m-%d %H:%M')


def issue(c,uid):
    token=secrets.token_urlsafe(32)
    c.execute('delete from member_sessions where expiry<?',(time.time(),))
    c.execute('insert into member_sessions values(?,?,?)',(digest(token),uid,time.time()+SESSION_AGE))
    return token


def identity(c, token):
    r=c.execute("""select id,username,profile,seen,created from members join member_sessions
                   on member=id where digest=? and expiry>?""",(digest(token),time.time())).fetchone()
    if not r:
        return None
    return dict(id=r[0],username=r[1],**json.loads(r[2]),created=when(r[4]))


def profile(c,who):
    cols=['name','place','dest','likes','available','will','minutes','avatar']
    c.execute('update members set profile=? where id=?',(js({k:who[k] for k in cols}),who['id']))


def guest(c,cfg):
    uid=uuid.uuid4().hex
    n=c.execute('select count(*) from members').fetchone()[0]
    name='用户'+uid[-5:].upper()
    p=dict(name=name,place=cfg['places'][0],dest=cfg['places'][1],likes=KINDS.copy(),
           available=False,will=85,minutes=120,avatar=n%6)
    now=time.time()
    c.execute('insert into members values(?,NULL,NULL,NULL,?,?,?)',(uid,js(p),now,now))
    return issue(c,uid)


def log(o,msg):
    o['events'].append(dict(time=when(),body=msg))


def write(c,o):
    c.execute('update jobs set body=?,status=?,worker=? where id=?',
              (js(o),o['status'],o['worker'],o['id']))


def get(c,key):
    r=c.execute('select body from jobs where id=?',(key,)).fetchone()
    check(r,'订单不存在')
    return json.loads(r[0])


def revoke(o,status='已撤回'):
    for batch in o['rounds']:
        for p in batch:
            if p['reply']=='待回应':p['reply']=status


def credit(c,uid):
    ratings=[json.loads(r[0]).get('stars') for r in c.execute(
        "select body from jobs where worker=? and status='done'",(uid,))]
    rated=[x for x in ratings if x]
    # Starting prior 4/5; only actual completed orders can change reputation.
    return round(20*(12+sum(rated))/(3+len(rated))),len(ratings)


def matching(c,o,people,busy,now):
    """Rank only eligible, online, opted-in members using the order's config snapshot."""
    layout=o['_layout']
    xy=dict(zip(layout['places'],layout['coords']))
    dist=lambda a,b:math.ceil(math.dist(xy[a],xy[b]))
    a,b=o['start'],o['end']
    used={p['id'] for batch in o['rounds'] for p in batch}
    ranked=[]
    for uid,p in people.items():
        if uid==o['publisher'] or uid in used or uid in busy or p['place'] not in xy or p['dest'] not in xy:
            continue
        walk=dist(p['place'],a)
        trip=dist(a,b)
        extra=max(0,walk+trip+dist(b,p['dest'])-dist(p['place'],p['dest']))
        eta=math.ceil(walk/75)+engine._SERVICE[o['kind']]+math.ceil(trip/75)
        slack=min(int((o['due']-now)/60),p['minutes'])-eta
        if slack<0:continue
        will=min(100,p['will']+15*(o['kind'] in p['likes']))
        parts=[round(100/(1+(walk+extra)/900),2),min(100,50+slack*2),will,credit(c,uid)[0]]
        score=round(sum(w*v for w,v in zip(o['weights'],parts))/100,2)
        reason=f"距取件点约 {walk} 米 · 预计绕行 {extra} 米 · 约 {eta} 分钟送达"
        ranked.append(dict(id=uid,name=p['name'],avatar=p['avatar'],score=score,
                           reason=reason,walk=walk,reply='待回应'))
    return sorted(ranked,key=lambda p:(-p['score'],p['walk'],p['id']))


def advance(c):
    now=time.time()
    people={}
    for uid,data in c.execute('select id,profile from members where seen>?',(now-65,)):
        p=json.loads(data)
        if p['available']:people[uid]=p
    busy={r[0] for r in c.execute("select worker from jobs where status in ('accepted','moving','delivered')")}
    work=c.execute("select body from jobs where status='waiting' order by created").fetchall()
    for (body,) in work:
        o=json.loads(body)
        if now>=o['due']:
            revoke(o,'已超时')
            o['status']='expired'
            log(o,'超过期望送达时间，未接单已关闭')
            write(c,o)
            continue
        changed=False
        for p in o['rounds'][-1] if o['rounds'] else []:
            if p['reply']!='待回应':continue
            if now>=o['until'] or p['id'] not in people or p['id'] in busy:
                p['reply']='已超时' if now>=o['until'] else '已撤回'
                changed=True
        if not o['rounds'] or not any(p['reply']=='待回应' for p in o['rounds'][-1]):
            pool=matching(c,o,people,busy,now)
            if pool:
                radius=max(o.get('radius',0)+300,300*math.ceil(min(p['walk'] for p in pool)/300))
                o['radius']=radius
                batch=[p for p in pool if p['walk']<=radius][:o['limit']]
                o['rounds'].append(batch)
                o['until']=min(now+INVITATION_LIFE,o['due'])
                log(o,'第 %d 轮 · 邀请了 %d 位顺路搭子'%(len(o['rounds']),len(batch)))
                changed=True
        if changed:write(c,o)


def serialize(o,uid=None,admin=False):
    mine=uid==o['publisher']
    helping=bool(uid and uid==o['worker'])
    interested=next((p for p in (o['rounds'][-1] if o['rounds'] else [])
                     if p['id']==uid and p['reply']=='待回应'),None)
    if not (admin or mine or helping or (interested and o['status']=='waiting')):
        return None
    result={k:v for k,v in o.items() if not k.startswith('_') and k not in ('worker','publisher','rounds','messages')}
    result['side']='owner' if mine else 'helper' if helping else 'invite'
    result['round']=len(o['rounds'])
    result['pending']=sum(1 for x in (o['rounds'][-1] if o['rounds'] else []) if x['reply']=='待回应')
    result['messages']=[dict(body=x['body'],time=x['time'],own=x['actor']==uid,name=x['name'])
                        for x in o['messages']] if mine or helping else []
    result['rounds']=[[{k:v for k,v in p.items() if k in ('name','reason','reply')} for p in row]
                      for row in o['rounds']] if admin else []
    if not admin:
        for key in ('weights','rounds','radius','limit'):
            result.pop(key,None)
    if interested:
        result['why']=interested['reason']
        result['respondBy']=when(o['until'])[-5:]
    return result


def board(c,who,cfg):
    uid=who['id']
    rows=c.execute("""select body from jobs where status='waiting' or publisher=? or worker=?
                      order by created desc""",(uid,uid)).fetchall()
    jobs=[]
    for (data,) in rows:
        row=serialize(json.loads(data),uid)
        if row:jobs.append(row)
    who['credit'],who['helped']=credit(c,uid)
    who['asked']=sum(1 for row in jobs if row['side']=='owner' and row['status']=='done')
    who['busy']=any(row['side']=='helper' and row['status'] in ACTIVE for row in jobs)
    return dict(me=who,orders=jobs,clock=int(time.time()),brand=cfg['brand'],places=cfg['places'],limit=cfg['limit'])


def publish(c,who,d,cfg):
    uid=who['id']
    key=d['token']
    check(isinstance(key,str) and re.fullmatch('[a-f0-9]{32}',key),'请重新提交订单')
    old=c.execute('select id from jobs where publisher=? and client_id=?',(uid,key)).fetchone()
    if old:return old[0]
    check(c.execute("select count(*) from jobs where publisher=? and status='waiting'",(uid,)).fetchone()[0]<10,'已有 10 个待接单，请先处理部分订单')
    start,end=d['start'],d['end']
    check(start in cfg['places'] and end in cfg['places'] and start!=end,'取送地点须在列表内且不相同')
    check(d['kind'] in KINDS,'请选择互助类型')
    now=time.time()
    due=d['due']
    check(type(due) is int and now<due<=now+86400*7,'请选未来七天内的送达时间')
    msg=field(d['text'])
    oid='TT'+datetime.now().strftime('%y%m%d')+secrets.token_hex(4).upper()
    layout=dict(places=cfg['places'],coords=cfg.get('coords') or [[i*100,0] for i in range(len(cfg['places']))])
    o=dict(id=oid,publisher=uid,worker='',owner=who['name'],ownerAvatar=who['avatar'],helper='',helperAvatar=0,
           text=msg,start=start,end=end,kind=d['kind'],status='waiting',due=due,deadline=when(due),
           created=when(now),events=[],messages=[],rounds=[],limit=cfg['limit'],weights=cfg['weights'],
           _layout=layout,stars=0)
    log(o,'已发布，等待搭子接单')
    c.execute('insert into jobs values(?,?,?,?,?,?,?)',(oid,uid,key,'','waiting',now,js(o)))
    return oid


def transition(c,who,act,d):
    uid=who['id']
    o=get(c,d['id'])
    own=o['publisher']==uid
    helper=o['worker']==uid
    st=o['status']
    if act in ('claim','pass'):
        check(not own,'自己发布的订单不能自己接')
        check(st=='waiting' and o['rounds'] and o['due']>time.time(),'本单已被接走或已关闭')
        p=next((p for p in o['rounds'][-1] if p['id']==uid and p['reply']=='待回应'),None)
        check(p and len(o['rounds'])==d.get('round') and time.time()<o['until'],'邀请已失效，请刷新')
        if act=='pass':
            p['reply']='已拒绝'
            log(o,'一位搭子暂时不便帮忙')
        else:
            check(who['available'],'请先开启接单')
            check(not c.execute("select 1 from jobs where worker=? and status in ('accepted','moving','delivered')",(uid,)).fetchone(),'请先完成进行中的帮忙')
            p['reply']='已接单'
            revoke(o)
            o.update(worker=uid,helper=who['name'],helperAvatar=who['avatar'],status='accepted')
            log(o,who['name']+' 已接单，其他邀请已撤回')
    elif act=='cancel':
        check(own and st=='waiting','仅发单人可取消待接单')
        revoke(o)
        o['status']='cancelled'
        log(o,'发单人取消了订单')
    elif act=='withdraw':
        check(helper and st=='accepted','仅接单人可在出发前退回')
        log(o,who['name']+' 已退回，重新寻找搭子')
        for p in o['rounds'][-1]:
            if p['id']==uid:p['reply']='已退回'
        o.update(worker='',helper='',status='waiting',messages=[])
    elif act=='chat':
        check((own or helper) and st in ACTIVE,'仅进行中的双方可以沟通')
        check(len(o['messages'])<200,'此单留言已满')
        o['messages'].append(dict(actor=uid,name=who['name'],body=field(d['body'],160),time=when()))
    elif act=='rate':
        check(own and st=='done' and not o['stars'] and type(d['stars']) is int and 1<=d['stars']<=5,'该订单不满足评价条件')
        o['stars']=d['stars']
        log(o,'发单人给出 %d 星评价'%o['stars'])
    else:
        next_steps={'pickup':(helper,'accepted','moving','接单人已出发，正在送达'),
                    'arrive':(helper,'moving','delivered','接单人已送达，等待确认'),
                    'finish':(own,'delivered','done','发单人已确认收到，互助完成')}
        check(act in next_steps,'操作不存在')
        allowed,required,result,event=next_steps[act]
        check(allowed and st==required,'当前账号或订单状态不支持该操作')
        o['status']=result
        log(o,event)
    write(c,o)

def authenticate(c,d,who,token,service):
    name=d['username'].strip().lower()
    pwd=d['password']
    check(re.fullmatch(r'[a-z][a-z0-9_]{3,23}',name),'账号须为 4–24 位，字母开头，可用数字和下划线')
    check(isinstance(pwd,str) and 8<=len(pwd)<=96,'密码须为 8–96 位')
    if d['act']=='bind':
        check(not who['username'],'当前账号已经绑定')
        check(not c.execute('select 1 from members where username=?',(name,)).fetchone(),'该账号已使用')
        salt=secrets.token_hex(16)
        uid=who['id']
        c.execute('update members set username=?,salt=?,pwd=? where id=?',(name,salt,service.hashpw(pwd,salt),uid))
        c.execute('delete from member_sessions where member=?',(uid,))
    else:
        BAD_LOGINS[:]=[t for t in BAD_LOGINS if time.time()-t<60]
        check(len(BAD_LOGINS)<8,'请稍后重试')
        user=c.execute('select id,salt,pwd from members where username=?',(name,)).fetchone()
        if not user or not secrets.compare_digest(user[2],service.hashpw(pwd,user[1])):
            BAD_LOGINS.append(time.time())
            raise ValueError('账号或密码错误')
        uid=user[0]
        if not who['username']:
            check(not c.execute('select 1 from jobs where publisher=? or worker=?',(who['id'],who['id'])).fetchone(),'请先为现有订单绑定账号，再切换登录')
        c.execute('delete from member_sessions where digest=?',(digest(token),))
    return issue(c,uid)


def route(c,d,token,service,peer=False):
    c.execute('begin immediate')
    cfg=json.loads(c.execute('select cfg from settings').fetchone()[0])
    who=identity(c,token)
    act=d.get('act','feed')
    cookie=None
    if not who:
        check(act=='feed','会话已过期，请刷新页面')
        cookie=token=guest(c,cfg)
        who=identity(c,token)
    if act!='feed':
        check(d.get('as')==who['id'],'账号已切换，请刷新后操作')
    oid=''
    if act in ('signin','logout') and who['available']:
        who['available']=False
        profile(c,who)
    if act in ('bind','signin','logout'):
        check(not peer,'同网端仅使用独立设备账户')
        if act=='logout':
            check(who['username'],'请先绑定账号以保留订单')
            c.execute('delete from member_sessions where digest=?',(digest(token),))
            cookie=guest(c,cfg)
        else:
            cookie=authenticate(c,d,who,token,service)
        who=identity(c,cookie)
    elif act=='profile':
        place=d['place'];dest=d['dest'];likes=d['likes']
        check(place in cfg['places'] and dest in cfg['places'],'请选择已配置的地点')
        check(isinstance(likes,list) and len(likes)<=5 and all(item in KINDS for item in likes))
        check(type(d['avatar']) is int and 0<=d['avatar']<=5)
        check(d['minutes'] in [30,60,120,240] and type(d['will']) is int and 1<=d['will']<=100)
        who.update(name=field(d['name'],12),place=place,dest=dest,likes=likes,
                   avatar=d['avatar'],minutes=d['minutes'],will=d['will'])
        profile(c,who)
    elif act=='available':
        check(type(d['value']) is bool)
        if d['value']:
            check(who['place'] in cfg['places'] and who['dest'] in cfg['places'],'服务地点有调整，请先修改接单路线')
        who['available']=d['value']
        profile(c,who)
    elif act=='publish':
        oid=publish(c,who,d,cfg)
    elif act!='feed':
        transition(c,who,act,d)
    c.execute("update members set seen=? where id=? and seen<?",(time.time(),who['id'],time.time()-12))
    advance(c)
    data=board(c,who,cfg)
    data.update(newId=oid,peer=peer,ai=ai_routes.state(c) if not peer else {'enabled':False})
    return data,cookie


def operations(c,post,d,service):
    c.execute('begin immediate')
    advance(c)
    if post:
        o=get(c,d['id'])
        check(o['status'] not in CLOSED,'订单已结束')
        reason=field(d['reason'],100)
        revoke(o)
        o['status']='cancelled'
        log(o,'工作台关闭订单：'+reason)
        write(c,o)
        service.audit(c,'关闭 '+o['id']+'：'+reason)
        return dict(ok=True)
    orders=[serialize(json.loads(data),admin=True) for (data,) in c.execute('select body from jobs order by created desc limit 500')]
    return dict(members=c.execute('select count(*) from members').fetchone()[0],
                online=c.execute('select count(*) from members where seen>?',(time.time()-65,)).fetchone()[0],orders=orders)
