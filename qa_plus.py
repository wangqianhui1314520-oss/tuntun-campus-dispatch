"""Isolated acceptance. All editions use a mock DeepSeek transport, never real credentials."""
import argparse
import json
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import socket
from playwright.sync_api import sync_playwright, expect
import uvicorn
from editions import EDITION, FEATURES
from server import create_app
from user_model import UserModel
from qa_users import wait_until


QA_KEY = "qa-fictional-key"
CARD_REPLY = "请核对下方信息。"
DIARY_DRAFT = {"title": "美好的一天", "entry": "今天我遇到一件小事，感到非常温暖。"}
ADVICE = "请在核对订单状态后确认交接。"


def mock_deepseek(key, text, system, *, max_tokens):
    """Exact UI fixtures only. Unknown requests fail without network access."""
    assert key == QA_KEY
    if text == "你好" and max_tokens == 64:
        return '{"reply":"连接成功"}'
    payload = json.loads(text)
    if payload.get("kind") == "card":
        assert payload["module"] in {"11", "12", "13", "14", "15", "16"}
        return json.dumps({"reply": CARD_REPLY}, ensure_ascii=False)
    if payload.get("kind") == "journal":
        return json.dumps(DIARY_DRAFT, ensure_ascii=False)
    # Insights receive anonymous material, never the whole order or a profile.
    if "note" in payload and "mood" in payload:
        assert set(payload) == {"date", "style", "energy", "mood", "note", "facts"}
        assert "读完了小说" in payload["note"]
        return json.dumps({"title": "今天的故事", "entry": "主人今天读完了小说。"}, ensure_ascii=False)
    if "status" in payload and "steps" in payload:
        assert set(payload) == {"role", "status", "points", "paid", "overdue", "steps", "rule"}
        return json.dumps({"reply": ADVICE}, ensure_ascii=False)
    message = unicodedata.normalize("NFKC", payload["message"])
    if message == "帮我找一个最合适的人取快递":
        return json.dumps(dict(title="代取快递", pickup="菜鸟驿站", dropoff="图书馆东门",
                               minutes=40, due="", points=6), ensure_ascii=False)
    meal = "帮我从第二食堂带一份照烧鸡腿饭,45分钟内送到图书馆东门,6积分"
    drafts = {
        meal: ("第二食堂", "图书馆东门", 1, 6),
        "改成8积分": ("第二食堂", "图书馆东门", 1, 8),
        "帮我从第二食堂带一份照烧鸡腿饭,45分钟内送到3号楼大堂,跑腿费6积分":
            ("第二食堂", "3号楼大堂", 1, 6),
        "帮我从二食堂带2份照烧鸡腿饭,45分钟内送到图书馆东门,跑腿费6积分":
            ("二食堂", "图书馆东门", 2, 6),
    }
    if message in drafts:
        if message == "改成8积分":
            assert payload.get("previous") == meal
        pickup, dropoff, count, points = drafts[message]
        return json.dumps(dict(title=f"照烧鸡腿饭 × {count}", pickup=pickup, dropoff=dropoff,
                               minutes=45, due="", points=points), ensure_ascii=False)
    if message in ("再给我一条学习建议", "帮我带一份面包"):
        raise OSError("mock provider offline")
    replies = {
        "今天的校园有蓝色风铃": "风铃声很适合安静的校园。",
        "给我一条英语学习建议": "每天朗读一小段英文。",
        "你好": "你好，有什么想问的？",
        "你可以做什么?": "我可以整理任务卡草稿。",
    }
    return json.dumps({"reply": replies[message]}, ensure_ascii=False)


@contextmanager
def site(tmp, demo=True, *, transport=None):
    print(f"QA {EDITION}: mock DeepSeek transport; no live API calls", flush=True)
    model = UserModel(QA_KEY, transport=transport or mock_deepseek)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        origin="http://127.0.0.1:"+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config(
            create_app(Path(tmp)/("demo" if demo else "users"),model,origin=origin,demo=demo),
            access_log=False,ws="none",log_level="warning"))
        t=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        t.start()
        try:
            wait_until(lambda: server.started)
            yield origin
        finally:
            server.should_exit=True
            t.join(5)


def verify(out=None,quick=False):
    if out:
        out.mkdir(exist_ok=True,parents=True)
    errors=[]
    features=FEATURES[EDITION]
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        candidates=[r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
        browser=pw.chromium.launch(executable_path=next((x for x in candidates if Path(x).is_file()),None))
        def new(width=1440):
            p=browser.new_context(viewport=dict(width=width,height=1000),locale="zh-CN").new_page()
            p.on("pageerror",lambda exc:errors.append(str(exc)))
            p.on("dialog",lambda d:d.accept())
            p.set_default_timeout(6500)
            return p

        def snap(p,name):
            if out:
                p.locator("#tt-toast.on").wait_for(state="hidden")
                p.mouse.move(0,0)
                p.wait_for_timeout(220)
                p.screenshot(path=out/(name+".png"),full_page=True,animations="disabled")
            assert p.evaluate("document.body.scrollWidth<=innerWidth+1"),name
            assert not errors, errors

        with site(tmp) as origin:
            admin_headers={"X-Tuntun-Surface":"enterprise"}
            visits=0
            def visit(p,route):
                nonlocal visits
                visits+=1
                surface="/enterprise" if p is z else "/"
                p.goto(f"{origin}{surface}?visit={visits}#{route}")
                p.wait_for_selector("#tt-page > *")
            def state(p):
                headers=admin_headers if p is z else {}
                return p.request.get(origin+"/api/plus", headers=headers).json()
            def choose(p,user):
                p.locator('.tt-top [data-tt=switch]').click()
                p.locator('[data-as='+user+']').click()
                p.wait_for_function("h=>window.TT.state.me?.handle===h",arg=user)
            def post(p,name,sel):
                with p.expect_response("**/api/"+name) as res:
                    p.locator(sel).click()
                assert res.value.ok,(name,res.value.text())
                return res.value.json()

            a=new()
            z=a.context.new_page()  # same browser, isolated user and enterprise login slots
            z.on("pageerror",lambda exc:errors.append(str(exc)))
            z.on("dialog",lambda d:d.accept())
            z.set_default_timeout(8500)
            for w in [1440,390]:
                a.set_viewport_size({"width":w,"height":960 if w>600 else 844})
                routes=["home"]
                for route in ("escrow","credit","diary","guard","lab"):
                    if route in features:
                        routes.append(route)
                for route in routes:
                    visit(a,route)
                    snap(a,route+str(w))
            a.set_viewport_size({"width":1440,"height":950})
            pilot=state(a)["pilot"]
            assert pilot["managed"] and pilot["configured"] and pilot["mode"]=="online"
            assert QA_KEY not in str(pilot) and "enterprise" not in state(a)
            assert z.request.post(origin+"/api/demo",headers=admin_headers,data={"handle":"yun"}).ok
            visit(z,"ops")
            expect(z.locator("#enterprise")).to_be_visible()
            assert "enterprise" in state(z) and state(z)["admin"]
            assert "enterprise" not in state(a) and state(a)["me"]["handle"]=="xiaoman"
            snap(z,"ops")
            if "escrow" in features:
                visit(z,"escrow/admin")
                snap(z,"audit")
            if "credit" in features:
                visit(z,"credit/admin")
                snap(z,"review")
            print("PASS desktop + mobile edition routes / managed AI (mock) / separate enterprise",flush=True)
            if "escrow" not in features:
                browser.close()
                return
            visit(a,"escrow")
            expect(a.locator(".one-fold")).to_contain_text("接单偏好")
            visit(a,"escrow/mine")
            expect(a.locator("#es-results")).to_contain_text("鸡腿饭")
            expect(a.locator("#es-results")).to_contain_text("高数教材")
            if quick:
                browser.close()
                return
            b=new(390)
            visit(b,"home")
            choose(b,"ahe")
            start=state(a)["escrow"]["wallet"]
            visit(a,"escrow/new")
            for field,value in dict(title="帮忙取美术工具",pickup="艺术中心",dropoff="南门",points="11").items():
                a.fill('form [name='+field+']',value)
            for box in a.locator("[data-kind=create] input[type=checkbox][required]").all():
                box.check()
            oid=post(a,"escrow/create","form[data-kind=create] button")["id"]
            a.wait_for_url("**#escrow/"+oid)
            result=post(a,"insight/escrow","[data-es=advise]")
            assert result["insight"]==ADVICE
            expect(a.locator("#es-advice")).to_contain_text(ADVICE)
            print("PASS mock DeepSeek order analysis / only authorized summary",flush=True)
            invites=next(o for o in state(a)["escrow"]["orders"] if o["id"]==oid)["a2a"]["sends"]
            chosen=next(p["handle"] for p in invites if p["state"]=="waiting")
            if chosen!="ahe":
                choose(b,chosen)
            w=state(a)["escrow"]["wallet"]
            assert w["available"]==start["available"]-11 and w["frozen"]==start["frozen"]+11

            def advance(p,action,order=oid):
                visit(p,"escrow/"+order)
                p.click("[data-es="+action+"]")
                if action=="resolve":
                    p.fill("[name=paid]","2")
                    p.fill("[name=note]","经核对双方协商决定按比例结算")
                for box in p.locator("form.es-confirm input[type=checkbox][required]").all():
                    box.check()
                post(p,"escrow/"+action,"form.es-confirm button:first-child")
            for p,action in [(b,"claim"),(a,"accept"),(b,"pickup"),(b,"arrive"),(a,"receive"),(a,"release")]:
                advance(p,action)
            assert state(a)["escrow"]["wallet"]["frozen"]==start["frozen"]
            print("PASS 2 browser accounts / freeze 11 / claim to authorized payout",flush=True)
            if "credit" in features:
                for p in (a,b):
                    visit(p,"credit/rate/"+oid)
                    for i in range(4):
                        p.locator('[name=star'+str(i)+'][value="5"]').locator('..').click()
                    p.fill('textarea[name=text]',"互评独有内容，交接顺利")
                    post(p,"credit/rate","form[data-cr=rate] button[type=submit]")
                    if p==a:
                        assert "互评独有内容" not in str(state(b))
                        assert "互评独有内容" not in str(state(z))
                assert "互评独有内容" in str(state(b)["credit"]["history"])
                print("PASS double-blind review / release on both votes",flush=True)
            if "diary" in features:
                visit(a,"diary/write")
                a.fill("textarea[name=note]","日记私有内容：读完了小说")
                generated=post(a,"insight/diary",'[data-dy=ai]')["insight"]
                assert generated["entry"]=="主人今天读完了小说。"
                expect(a.locator("textarea[name=entry]")).to_have_value(generated["entry"])
                a.fill("textarea[name=entry]",generated["entry"]+"日记私有内容，已自行核对。")
                post(a,"diary/save","form[data-dyform=save] button.dy-primary")
                a.wait_for_selector("article.dy-paper")
                snap(a,"saved")
                with a.expect_download() as dl:
                    a.click('[data-dy=PNG]')
                assert dl.value.path().read_bytes()[:4]==b"\x89PNG"
                assert "日记私有内容" not in str(state(z))+str(state(b))
                assert oid in str(state(a)["diary"]["days"][0]["orders"])
                print("PASS mock DeepSeek diary draft / owner edit / personal event link / private PNG export",flush=True)
            dispute=next(o for o in state(z)["escrow"]["orders"] if o["status"]=="disputed")
            advance(z,"resolve",dispute["id"])
            audit=state(z)["escrow"]["audit"]
            assert audit["ok"] and audit["difference"]==0
            visit(z,"escrow/admin")
            with z.expect_download() as dl:
                z.click("[data-es=export]")
            assert dispute["id"] in dl.value.path().read_text(encoding="utf-8-sig")
            print("PASS arbitration / split 2+4 / audit difference=0 / CSV",flush=True)

        with site(tmp,False) as url:
            p=new(390)
            p.goto(url)
            p.click('[data-tt=reg]')
            for field,value in dict(handle="new_user",nick="同学",password="Temporary_QA_Only").items():
                p.fill('[name='+field+']',value)
            post(p,"register","#tt-login [type=submit]")
            p.wait_for_selector(".tt-hero")
            assert p.request.get(url+"/api/plus").json()["escrow"]["wallet"]=={"available":100,"frozen":0}
            assert not p.locator('[data-tt=switch]').count()
            p.locator(".tt-user").click()
            p.locator('#tt-pop a[href="/companion#me"]').click()
            p.wait_for_selector('#settings-form')
            p.locator('[data-home]').click()
            p.wait_for_selector(".tt-hero")
            print("PASS empty account registration / 100 points / companion navigation",flush=True)
        assert not errors,errors
        browser.close()


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--capture",type=Path)
    cli.add_argument("--quick",action="store_true")
    args=cli.parse_args()
    verify(args.capture,args.quick)

