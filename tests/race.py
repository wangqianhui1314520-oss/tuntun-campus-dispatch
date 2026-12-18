import http.client, tempfile, subprocess, os, json, time, secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    import sys
    def start():
        cmd=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [sys.executable,'-B','server.py']
        return subprocess.Popen(cmd+['--no-browser'],env=dict(os.environ,TUN_PORT='0',TUN_HOME=tmp,TUN_OFFLINE='1'),stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    proc=start()
    try:
        password=proc.stdout.readline().decode().split()[-1]
        base=proc.stdout.readline().decode().split()[-1].split('/')[2]
        class Client:
            cookie=''
            uid=None
            def post(self,action='feed',path='live',expect=200,**kw):
                conn=http.client.HTTPConnection(base,timeout=10)
                obj={'act':action,'as':self.uid,**kw}
                conn.request('POST','/api/'+path,json.dumps(obj),headers={'Cookie':self.cookie,'Content-Type':'application/json'})
                r=conn.getresponse()
                c=r.getheader('Set-Cookie')
                if c:self.cookie=c.split(';')[0]
                data=json.load(r)
                conn.close()
                if 'me' in data:self.uid=data['me']['id']
                if expect is not None:assert r.status==expect, (r.status,data.get('error'))
                else:return r.status
                return data
        a,b,c=Client(),Client(),Client()
        d=a.post()
        assert not d['orders']
        for u in (b,c):
            u.post()
            u.post('available',value=True)
        t=dict(token=secrets.token_hex(16),text='从一食堂带饭到图书馆',kind='带饭',start='一食堂',end='图书馆',due=int(time.time()+3610))
        order=a.post('publish',**t)['orders'][0]
        assert order['pending']==2
        oid=order['id']
        assert a.post('publish',**t)['newId']==oid
        a.post('claim',id=oid,round=1,expect=400)
        with ThreadPoolExecutor(2) as ex:
            r=list(ex.map(lambda u:u.post('claim',id=oid,round=1,expect=None),[b,c]))
        assert sorted(r)==[200,400]
        winner=[b,c][r.index(200)]; loser=[b,c][r.index(400)]
        assert not loser.post()['orders']
        loser.post('chat',id=oid,body='hi',expect=400)
        a.post('pickup',id=oid,expect=400)
        winner.post('withdraw',id=oid)
        a.post('cancel',id=oid)
        assert a.post()['orders'][0]['status']=='cancelled'
        admin=Client();admin.post(path='login',password=password)
        cfg=dict(brand='邻里互助',places=d['places'],limit=1,weights=[35,25,20,20],coords=[[100*i,0] for i,_ in enumerate(d['places'])])
        admin.post(path='config',config=cfg,version=1)
        t['token']=secrets.token_hex(16)
        q=a.post('publish',**t)
        assert q['brand']=='邻里互助' and q['orders'][0]['pending']==1
        admin.post(path='ops',id=q['newId'],reason='商户关店，暂时无法取货。')
        assert a.post()['orders'][0]['status']=='cancelled'
        print("duplicate publish, concurrent claim, owner/third-party denial, withdraw, cancel, admin config and close: OK")
        # One invite per round: decline -> next eligible member gets the invitation.
        t.update(token=secrets.token_hex(16))
        oid=a.post('publish',**t)['newId']
        first,second=(b,c) if any(o['id']==oid for o in b.post()['orders']) else (c,b)
        first.post('pass',id=oid,round=1)
        assert second.post()['orders'][0]['round']==2
        first.post('claim',id=oid,round=1,expect=400)
        second.post('claim',id=oid,round=2)
        second.post('available',value=False)
        a.post('finish',id=oid,expect=400)
        a.post('rate',id=oid,stars=5,expect=400)
        second.post('pickup',id=oid)
        second.post('withdraw',id=oid,expect=400)
        second.post('arrive',id=oid)
        a.post('finish',id=oid)
        second.post('rate',id=oid,stars=1,expect=400)
        a.post('rate',id=oid,stars=4)
        a.post('rate',id=oid,stars=5,expect=400)
        a.post('chat',id=oid,body='late',expect=400)
        first.post('available',value=False)
        t.update(token=secrets.token_hex(16),due=int(time.time())+2)
        short=a.post('publish',**t)['newId']
        assert a.post()['orders'][0]['status']=='waiting'
        time.sleep(2.1)
        assert a.post()['orders'][0]['status']=='expired'
        a.post('publish',**dict(t,token=secrets.token_hex(16)),expect=400)
        a.post('publish',**dict(t,token=secrets.token_hex(16),end=t['start']),expect=400)
        first.post(path='config',config=cfg,version=2,expect=401)
        admin.post(path='config',config=cfg,version=1,expect=409)
        admin.post(path='config',config={**cfg,'weights':[20,20,20,20]},version=2,expect=400)
        first.post(path='ops',expect=401)
        first.post(path='ai',action='off',expect=401)
        first.post(path='parse',text='电话 12345678901',expect=400)
        for k,txt in [('带饭','带份午饭'),('取件','取快递'),('打印','打印两份'),('借物','借把伞'),('其他','拿一本书')]:
            item=first.post(path='parse',text='从一食堂'+txt+'送到图书馆，半小时内',ai=True)
            assert (item['kind'],item['start'],item['end'],item['parser']['source'])==(k,'一食堂','图书馆','local'),item
        print('decline and rematch, state transitions, expiry, access control, config conflicts, 5 local parsers: OK')
        proc.terminate();proc.wait(10)
        proc=start()
        base=proc.stdout.readline().decode().split()[-1].split('/')[2]
        recovered=a.post()
        assert recovered['brand']=='邻里互助' and recovered['me']['id']==d['me']['id']
        assert next(x for x in recovered['orders'] if x['id']==oid)['stars']==4
        assert next(x for x in recovered['orders'] if x['id']==short)['status']=='expired'
        print('restart persistence: OK')
    finally:
        proc.terminate();proc.wait(10)
