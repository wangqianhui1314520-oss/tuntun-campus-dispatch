"""Full UI test with 3 isolated accounts. --live uses the configured DeepSeek key."""
import argparse
import json
from pathlib import Path
import secrets
import socket
from tempfile import TemporaryDirectory
import threading
import time

from playwright.sync_api import sync_playwright, expect
import uvicorn

from server import create_app
from user_model import UserModel


def wait_until(probe, timeout=20):
    end = time.monotonic()+timeout
    while time.monotonic()<end:
        result=probe()
        if result:
            return result
        time.sleep(.1)
    raise AssertionError("等待状态超时")


def exercise(browser, origin, model, live, out):
    errors=[]
    def open_page(width):
        ctx=browser.new_context(locale="zh-CN",viewport=dict(width=width,height=940),accept_downloads=True)
        page=ctx.new_page()
        page.on("pageerror",lambda err: errors.append(str(err)[:100]))
        page.on("dialog",lambda dialog: dialog.accept())
        page.set_default_timeout(12000)
        page.goto(origin+"/companion")
        expect(page.locator("#login")).to_be_visible()
        return page

    def post(page,action,selector):
        with page.expect_response("**/api/"+action,timeout=48000) as res:
            page.locator(selector).click()
        response=res.value
        assert response.ok and response.json().get("ok"), (action,response.status,response.json().get("error"))
        page.locator("body.posting").wait_for(state="detached")
        assert not errors,errors
        return response.json()

    def state(page):
        return page.request.get(origin+"/api/state").json()

    def click(page,selector):
        page.locator(selector).click()

    def snap(p,n):
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), n
        if out:
            p.locator("#toast.visible").wait_for(state="hidden")
            p.mouse.move(0,0)
            p.screenshot(path=out/(n+".png"),animations="disabled",full_page=True,caret="hide")

    def go(page,tab):
        page.bring_to_front()
        if page.locator("#back").is_visible():
            click(page,"#back")
        click(page,'nav [data-page='+tab+']')

    def fill(p,form,key,v):
        p.locator("#"+form+" [name="+key+"]").fill(v)

    anna,bo,cyan = pages = [open_page(w) for w in (1450,390,1280)]
    snap(anna,"01-login")
    snap(bo,"02-phone")
    pw=secrets.token_urlsafe(18)
    for p,name,nick,bot,avatar,style in zip(pages,("tide","citrus","brook"),("小满","小禾","阿屿"),
            ("豚豚","小橘","阿布"),("whale","cat","bear"),("温柔细心，善于协调","热情主动，善于组织","理性务实，注重细节")):
        p.bring_to_front()
        click(p,"[data-auth=register]")
        for key,val in zip(("handle","nick","bot","style","password"),(name,nick,bot,style,pw)):
            fill(p,"register",key,val)
        click(p,'#register [data-avatar='+avatar+']')
        post(p,"register","#register [type=submit]")
        expect(p.locator("nav")).to_be_visible()
        assert not state(p)["friends"] and not state(p)["rooms"]
    a,b,c = [state(p)["me"]["id"] for p in pages]
    assert len({a,b,c})==3
    print("PASS: 3 independent browser accounts, empty initial state",flush=True)
    go(anna,"me")
    for key,val in (("hobby","折纸摄影"),("building","珊瑚苑"),("location","晴海步道测试牌"),("dorm","测试单元甲")):
        fill(anna,"settings-form",key,val)
    for key in ("hobby","building"):
        anna.locator("#settings-form [name="+key+"-mode]").select_option("public" if key=="hobby" else "ask")
    post(anna,"settings","#settings-form [type=submit]")
    snap(anna,"03-privacy")
    go(anna,"friends")
    for target,handle in ((bo,"citrus"),(cyan,"brook")):
        anna.bring_to_front()
        fill(anna,"friend-add","handle",handle)
        post(anna,"friend/request","#friend-add [type=submit]")
        go(target,"friends")
        post(target,"friend/accept",'[data-friend=accept][data-uid="'+a+'"]')
        other=state(target)
        assert "折纸摄影" in str(other) and "珊瑚苑" not in str(other)
        assert not any(k in str(other) for k in ("晴海步道测试牌","测试单元甲"))
    anna.bring_to_front()
    anna.locator('[data-friend=chat][data-uid="'+c+'"]').wait_for()
    snap(anna,"04-friends")
    room=post(anna,"room/start",'[data-friend=chat][data-uid="'+b+'"]')["id"]
    fill(anna,"chat-send","text","要一起策划一场读书分享会吗？")
    post(anna,"room/say","#chat-send [type=submit]")
    go(bo,"messages")
    click(bo,'[data-room="'+room+'"]')
    expect(bo.locator("#log")).to_contain_text("要一起策划")
    fill(bo,"chat-send","text","可以，一起想想活动流程。")
    post(bo,"room/say","#chat-send [type=submit]")
    anna.bring_to_front()
    expect(anna.locator("#log")).to_contain_text("一起想想",timeout=8000)
    assert not state(cyan)["rooms"]
    print("PASS: contacts, profile visibility, bilateral chat, third-party isolation",flush=True)
    go(anna,"ai")
    fill(anna,"assistant-send","text","把爱好和楼栋都隐藏，位置不变。")
    post(anna,"assistant","#assistant-send [type=submit]")
    assert not state(bo)["friends"][0]["public"]
    assert state(anna)["me"]["profile"]["location"]["mode"]=="ask"
    assert not state(bo)["assistant"] and len(state(anna)["assistant"])==2
    snap(anna,"05-assistant")
    print("PASS: private assistant hid hobby and building; other account saw only visibility change",flush=True)
    go(anna,"messages")
    click(anna,"#new-room")
    click(anna,"#room-form [data-mode=meeting]")
    fill(anna,"room-form","topic","周六晚上七点在星湖书店见面，每人预算40元，讨论如何安排读书分享会。再发个定位。")
    for member in (b,c):
        anna.locator('#room-form [name=users][value="'+member+'"]').check()
    anna.locator("#room-form [name=limit]").select_option("3")
    snap(anna,"06-invite")
    rid=post(anna,"room/start","#room-form [type=submit]")["id"]
    def meeting(p):
        return next(r for r in state(p)["rooms"] if r["id"]==rid)
    for p in (bo,cyan):
        go(p,"messages")
        click(p,'[data-room="'+rid+'"]')
        assert meeting(p)["status"]=="inviting"
        if p==bo:
            snap(bo,"07-invitation-phone")
        post(p,"room/accept","[data-action=accept]")
    def outcome():
        info=meeting(anna)
        if info["status"]=="error":
            raise AssertionError(info["reason"])
        return info if info["status"] in ("waiting","ended") else None
    wait_until(outcome,65)
    assert all({t["kind"] for t in meeting(p)["tickets"]}=={"pay","meet","location"} for p in pages)
    tokens=[{t["id"] for t in meeting(p)["tickets"]} for p in pages]
    assert len(set.union(*tokens))==9
    assert "晴海步道测试牌" not in str(state(bo))
    for idx,p in enumerate(pages):
        go(p,"pending")
        p.locator('[data-kind=meet][data-decision=approve]').wait_for()
        if idx==0:
            snap(p,"08-approvals")
        for kind in ("location","pay","meet"):
            decision="approve" if kind=="meet" or (kind=="pay" and idx!=0) else "reject"
            post(p,"room/decide",f"[data-kind={kind}][data-decision={decision}]")
        assert len(meeting(p)["decisions"])==3
        if idx<2:
            assert meeting(p)["status"]=="waiting"
            assert not meeting(pages[idx+1])["decisions"]
    print("PASS: all accepted, 9 distinct approvals; each account decides independently",flush=True)
    for _ in range(4):
        status=wait_until(outcome,90)["status"]
        if status=="ended":
            break
        for p in pages:
            p.bring_to_front()
            for t in meeting(p)["tickets"]:
                post(p,"room/decide",'[data-tid="'+t["id"]+'"][data-decision=reject]')
    result=meeting(anna)
    assert result["status"]=="ended" and result["summary"]
    roster=[m["id"] for m in result["members"]]
    assert set(roster)=={a,b,c} and roster[0]==a
    assert [m["sender"] for m in result["messages"] if m["role"]=="agent"]==roster
    assert len({meeting(p)["summary"] for p in pages})==1
    assert "晴海步道测试牌" not in str(state(cyan))
    go(anna,"messages")
    click(anna,'[data-room="'+rid+'"]')
    click(anna,"[data-view=log]")
    snap(anna,"09-discussion")
    click(anna,"[data-view=summary]")
    snap(anna,"10-minutes")
    with anna.expect_download() as dl:
        click(anna,"[data-download]")
    doc=dl.value.path().read_text("utf-8-sig")
    assert result["summary"] in doc and "晴海步道测试牌" not in doc and "测试单元甲" not in doc
    go(anna,"me")
    post(anna,"logout","#logout")
    expect(anna.locator("#login")).to_be_visible()
    fill(anna,"login","handle","tide")
    fill(anna,"login","password",pw)
    post(anna,"login","#login [type=submit]")
    assert meeting(anna)["summary"]==result["summary"]
    assert not errors,errors
    print("PASS: 3 agents, shared minutes, personal decisions, export, login restores history",flush=True)
    if live:
        stats=model.state()
        assert stats["success"]>=5
        print("DeepSeek",str(stats["success"])+"/"+str(stats["calls"]),"calls successful")
    for p in pages:
        p.context.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--capture",type=Path)
    opts=parser.parse_args()
    if opts.capture:
        opts.capture.mkdir(parents=True,exist_ok=True)
    if opts.live:
        model=UserModel()
        assert model.enabled
    else:
        from test_accounts import Rehearsal
        model=Rehearsal()
    with TemporaryDirectory() as tmp, socket.socket() as sock, sync_playwright() as p:
        sock.bind(("127.0.0.1",0))
        origin="http://127.0.0.1:"+str(sock.getsockname()[1])
        app=create_app(Path(tmp)/"qa.sqlite",model,origin=origin)
        server=uvicorn.Server(uvicorn.Config(app,access_log=False,ws="none",log_level="warning"))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            wait_until(lambda: server.started)
            choices = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                       Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")]
            chrome=next((str(x) for x in choices if x.is_file()),None)
            browser=p.chromium.launch(executable_path=chrome,headless=True)
            try:
                exercise(browser,origin,model,opts.live,opts.capture)
            finally:
                browser.close()
        finally:
            server.should_exit=True
            thread.join(5)


if __name__=="__main__":
    main()
