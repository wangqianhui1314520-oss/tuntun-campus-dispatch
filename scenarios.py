"""Fictional, local-only seed. No operator password, personal data or cloud calls."""
import secrets
import time
from accounts import defaults, dumps
import credit
import diary
import escrow

CAST = [
    ("xiaoman","小满","我的主页","whale"),
    ("ahe","阿禾","顺路同学","cat"),
    ("yuanli","圆栗","互助伙伴","rabbit"),
    ("xiaoyu","小屿","互助伙伴","bear"),
    ("mocha","抹茶","互助伙伴","panda"),
    ("yun","云朵","运营管理员","fox"),
]


def people(c):
    ids = dict(c.db.execute("SELECT handle,id FROM users"))
    result = [dict(handle=h,nick=c.user(ids[h])["nick"],role=r,id=ids[h]) for h,n,r,_ in CAST]
    return result + [dict(handle=h,nick=c.user(i)["nick"],role="互助伙伴",id=i)
                     for h,i in sorted(ids.items()) if h.startswith("campus_")]


def seed(c, *, orders=True, journals=True):
    if c.db.execute("SELECT count(*) FROM users").fetchone()[0]:
        return
    now = int(time.time())
    ids = []
    for h,n,_,avatar in CAST:
        uid = secrets.token_urlsafe(14)
        ids.append(uid)
        info = defaults(dict(nick=n,avatar=avatar,style={"ahe":"元气","yuanli":"理性"}.get(h,"温柔")))
        if h=="xiaoman":
            for k,v,mode in (("hobby","羽毛球","public"),("building","云鲸楼","ask"),("location","雾鲸广场北门","ask"),
                             ("phone","000-0000-2749","private"),("dorm","星河-506","private"),("schedule","周三 14:20 星图课","private")):
                info["profile"][k].update(value=v,mode=mode)
            info["rate"]=25
        c.db.execute("INSERT INTO users VALUES (?,?,?,?,?,1,?)",
                     (uid,h,secrets.token_bytes(16),secrets.token_bytes(32),dumps(info),now))
    x,a,y,b,m,z = ids
    c.db.execute("INSERT INTO plus_admin VALUES(?,?)",(z,now))
    for other in (a,y,b,m):
        c.db.execute("INSERT INTO contacts VALUES (?,?,?,1,?)", (*sorted((x,other)),x,now))
    if not orders:
        return
    escrow.tick(c)

    def order(u,v,title,pickup,dest,amount,phase="open",detail="到达后在互助单里提醒我，感谢！"):
        change = escrow.act(c,u,False,"create",dict(title=title,detail=detail,pickup=pickup,
                            dropoff=dest,points=amount,deadline=now+86400*3,key=secrets.token_hex(10)))

        def step(actor, key, **more):
            change.update(escrow.act(c,actor,False,key,dict(id=change["id"],rev=change["rev"],**more)))
        if phase=="open":
            return
        for who, action in [(v,"claim"),(u,"accept"),(v,"pickup"),(v,"arrive"),(u,"receive"),(u,"release")]:
            step(who,action)
            if action==phase:
                return
            if phase=="dispute" and action=="arrive":
                step(u,"dispute",note="我在约定地点没有见到对方，申请核对交接情况。")
                step(v,"evidence",note="我在东门等候，发现对方在西门，还没有完成交接。")
                return
        credit.tick(c)
        if phase=="rated":
            for who,txt in [(u,"准时送到，交接顺利。"),(v,"要求清楚，及时确认。")]:
                credit.act(c,who,False,"rate",dict(id=change["id"],stars=[5,5,5,5],text=txt))

    order(m,x,"顺路带两杯豆浆","南区餐厅","文科楼",8,"rated")
    order(x,b,"帮我取一份打印资料","文印中心","图书馆东门",4,"rated")
    order(y,x,"帮忙归还图书","教学楼","图书馆",5,"rated")
    order(m,b,"取回运动水杯","田径场","体育馆",6,"dispute")
    order(y,a,"帮忙送还羽毛球拍","体育馆","校友中心",5)
    order(m,b,"顺路带一杯热可可","咖啡店","艺术中心",6)
    order(a,y,"帮忙取实验报告","文印中心","理工楼",4)
    order(x,y,"代取一份社团海报","创客中心","大学生活动中心",5,"release")
    order(b,x,"帮忙带一本高数教材","校园书店","教学楼南门",8,"accept")
    order(x,a,"顺路带一份鸡腿饭","第二食堂","图书馆东门",6,"arrive")
    if journals:
        for uid in ids:
            diary.seed(c,uid)
    credit.tick(c)

