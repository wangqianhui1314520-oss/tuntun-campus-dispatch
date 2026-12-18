import json, os, subprocess, sys, tempfile, secrets
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
out=Path('test-output');out.mkdir(exist_ok=True)
def snap(p,n):
    p.screenshot(path=out/(n+'.png'),full_page=True,animations='disabled')
    img=Image.open(out/(n+'.png'))
    img.thumbnail((1152,920))
    img.save(out/(n+'s.png'))
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),('overflow',n)
def act(p,name):p.locator('[data-act="'+name+'"]').first.click()
def until(p,selector):p.wait_for_selector(selector,timeout=9000)
def txt(p,s):p.get_by_text(s,exact=False).first.wait_for(timeout=8500)
def click(p,sel):p.locator(sel).first.click()
def sub(p,f):click(p,'#'+f+' button[type=submit]')
def q(p,path):return p.locator(path)
account_password=secrets.token_urlsafe(18)
def credentials(p,form):
    p.fill('[name=username]','orderuser')
    p.fill('[name=password]',account_password)
    if form=='bind':p.fill('[name=repeat]',account_password)
    sub(p,form)
def guide(p,mobile=False):
    until(p,'#guide[open]')
    def nav(n):
        click(p,'[data-tour='+n+']')
        p.wait_for_timeout(100)
    snap(p,'startMobile' if mobile else 'welcome')
    nav('next')
    nav('prev')
    until(p,'.guideWelcome')
    for step in range(3 if mobile else 4):
        nav('next')
        until(p,'#guide.placed')
        assert q(p,'.guideCount').inner_text().startswith(str(step+1))
        assert p.evaluate("""()=>{const a=document.querySelector('#focusRing').getBoundingClientRect(),b=document.querySelector('#guide').getBoundingClientRect();return b.left>=0 && b.right<=innerWidth+1 && b.top>=0 && b.bottom<=innerHeight+1 && (b.bottom<=a.top || b.top>=a.bottom || b.right<=a.left || b.left>=a.right)}""")
        snap(p,('guideMobile' if mobile else 'guide')+str(step))
    nav('next')
    assert not q(p,'#guide').is_visible()
    until(p,'.hallBar' if mobile else '#want')
    p.reload()
    until(p,'.hallBar' if mobile else '#want')
    assert not q(p,'#guide').is_visible()
    if mobile:
        assert not q(p,'.order').count()
        txt(p,'休息中')
    else:
        assert not q(p,'.order').count()
        p.fill('#want','引导不应改变我的输入')
        click(p,'header [data-act=guide]')
        nav('next')
        nav('next')
        nav('skip')
        assert q(p,'#want').input_value()=='引导不应改变我的输入'
        click(p,'#identity');click(p,'main [data-act=guide]')
        until(p,'#guide[open]');p.keyboard.press('Escape')
        until(p,'.numbers');assert not q(p,'#guide').is_visible()
        p.goto(p.url.split('/#')[0]+'/?guide=1')
        until(p,'#guide[open]');nav('skip');p.reload();until(p,'#want')
        assert not q(p,'#guide').is_visible()
    print('Onboarding: '+('peer' if mobile else 'host')+' OK',flush=True)
def make(p):
    p.fill('#want','请从一食堂带份午饭到图书馆，一小时内送到。')
    act(p,'preview')
    until(p,'#publish')
    assert q(p,'[name=start]').input_value()=='一食堂'
    assert q(p,'[name=end]').input_value()=='图书馆'
    act(p,'preset')
    snap(p,'form')
    sub(p,'publish')
    until(p,'.stage')
    return p.url.split('/')[-1]
with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
    env=dict(os.environ,TUN_HOME=tmp,TUN_PORT='0',TUN_TEST='1',TUN_LAN_IP='127.0.0.1',TUN_PEER_PORT='0',TUN_OFFLINE='1',PYTHONIOENCODING='utf-8')
    cmd=[sys.argv[1]] if len(sys.argv)>1 else [sys.executable,'-B','server.py']
    proc=subprocess.Popen(cmd+['--no-browser'],env=env,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    errors=[];pages=[]
    try:
        password=proc.stdout.readline().decode('utf8').strip().split()[-1]
        base=proc.stdout.readline().decode('utf8').split()[-1].rstrip('/')
        b=pw.chromium.launch(channel='chrome',headless=True)
        def page(w=1360):
            p=b.new_page(viewport={'width':w,'height':900 if w>800 else 844},is_mobile=w<=450,has_touch=w<=450)
            p.set_default_timeout(6500);p.on('pageerror',lambda x: errors.append(str(x)))
            pages.append(p)
            return p
        p=page()
        p.goto(base);guide(p)
        snap(p,'home')
        me=p.locator('#identity b').inner_text()
        for path in ['/lab','/lab.html','/lab.js','/api/batches','/api/orders','/guest.html']:
            assert p.request.get(base+path).status==404,path
        for path in ['/api/parse-batch','/api/order','/api/batch','/api/reply','/api/issue']:
            assert p.request.post(base+path,data={'act':'feed'}).status==404,path
        print('retired endpoints: 11/11 absent',flush=True)
        oid=make(p);txt(p,'等待接单')
        click(p,'#nav a[href="#home"]');until(p,'#activity .order');snap(p,'current')
        click(p,'#activity .orderBody')
        act(p,'share');act(p,'openShare');until(p,'#invite')
        link=q(p,'#invite').input_value()
        assert p.evaluate("document.querySelector('.qr').naturalWidth>0")
        act(p,'close')
        m=page(390)
        m.goto(link);guide(m,True)
        assert m.locator('#identity b').inner_text()!=me
        assert m.request.get(link.split('/#')[0]+'/admin').status==404
        act(m,'profile');m.fill('[name=name]','小橙');sub(m,'profile');txt(m,'小橙 · 休息中')
        act(m,'willing');until(m,'[data-act=askclaim]');snap(m,'offers')
        act(m,'askclaim');act(m,'claim');until(m,'#chat')
        txt(p,'小橙 已接单');snap(p,'accepted')
        m.fill('[name=body]','我在门口等你。');sub(m,'chat')
        txt(p,'我在门口等你。')
        p.fill('[name=body]','好的，穿蓝外套。');sub(p,'chat');txt(m,'穿蓝外套')
        act(m,'pickup');until(m,'[data-act=askarrive]');snap(m,'moving')
        act(m,'askarrive');act(m,'arrive');until(p,'[data-act=askfinish]')
        act(p,'askfinish');act(p,'finish');until(p,'.star');click(p,'.star[data-n="5"]');txt(p,'本次服务评价')
        txt(m,'互助完成');snap(m,'done')
        click(m,'#nav a[href="#home"]');until(m,'#want');snap(m,'mobile')
        click(m,'#identity');until(m,'.numbers');snap(m,'profile')
        click(p,'#identity');until(p,'.numbers')
        act(p,'bind');credentials(p,'bind');until(p,'[data-act=logout]');snap(p,'me')
        act(p,'logout');act(p,'doLogout');until(p,'[data-act=signin]');act(p,'signin');credentials(p,'signin');until(p,'[data-act=logout]')
        click(p,'#nav a[href="#orders"]');until(p,'.order');snap(p,'orders')
        click(p,'.orderBody');txt(p,oid);p.reload();txt(p,'本次服务评价')
        print('profiles + independent order acceptance + messages + delivery + completion + account recovery: OK',flush=True)
        a=page();a.goto(base+'/admin');a.fill('input[name=password]',password);click(a,'.ad-login button')
        until(a,'[data-order-id]');txt(a,oid);snap(a,'ops')
        act(a,'order-detail');until(a,'#order-timeline');snap(a,'opsdetail')
        act(a,'cancel')
        click(a,'[data-tab=settings]');until(a,'input[name=brand]')
        act(a,'place');a.locator('input[name=place]').last.fill('南门自提柜')
        a.fill('input[name=brand]','互助中心')
        click(a,'[data-form=settings] button.primary')
        a.locator('#company').filter(has_text='互助中心').wait_for()
        click(a,'[data-tab=backup]')
        with a.expect_download() as dl:act(a,'export')
        data=json.loads(Path(dl.value.path()).read_text('utf-8-sig'))
        assert data['brand']=='互助中心' and data['places'][-1]=='南门自提柜'
        assert set(data)=={'brand','places','coords','weights','limit'}
        data['brand']='豚豚搭子'
        a.set_input_files('input[type=file]',{'name':'cfg.json','mimeType':'application/json','buffer':json.dumps(data).encode()})
        click(a,'[data-form=import] button.primary')
        a.locator('#company').filter(has_text='豚豚搭子').wait_for()
        click(a,'[data-tab=ai]');txt(a,'kimi-k3.1-pro')
        click(a,'[data-tab=logs]');txt(a,'保存配置')
        act(a,'password');a.fill('[name=password]',password)
        other=secrets.token_hex(10)
        a.fill('[name=newPassword]',other);a.fill('[name=repeat]',other)
        click(a,'[data-form=password] button.primary')
        a.wait_for_selector('[data-form=password]',state='hidden')
        act(a,'logout');until(a,'.ad-login')
        a.fill('input[name=password]',other);click(a,'.ad-login button');until(a,'[data-order-id]')
        print('admin edit + export/import + AI + logs + password change + login: OK',flush=True)
        click(p,'#nav a[href="#me"]');act(p,'stopshare');act(p,'doStop');p.wait_for_timeout(950)
        assert q(p,'[data-act=stopshare]').count()==0
        assert not errors,errors
        print('workbench + sharing off + responsive layouts: OK',flush=True)
        b.close()
    finally:
        proc.terminate();proc.wait(10)

