"""Managed DeepSeek HTTP contract. All transports and accounts are isolated fixtures."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from server import create_app
from user_model import UserModel

KEY='synthetic-pilot-provider'
ORIGIN="http://127.0.0.1:8130"
HEAD='X-Tuntun-User'
SURFACE={'X-Tuntun-Surface':'enterprise'}

class CloudPilotHTTP(TestCase):
    def open(self,edition='all',key=KEY):
        self.calls=[]
        self.reply={"reply":"这是在线服务生成的回复。"}
        def fake(secret,text,system,*,max_tokens):
            self.assertEqual(secret,KEY)
            self.calls.append(text)
            if text=='你好':
                return '{"reply":"连接成功"}'
            result=self.reply() if callable(self.reply) else self.reply
            if isinstance(result,Exception):
                raise result
            return json.dumps(result,ensure_ascii=False)
        self.app=create_app(':memory:',UserModel(key,transport=fake),demo=True,edition=edition)
        self.c=self.enterContext(TestClient(self.app,base_url=ORIGIN))
        self.login()
    def state(self,ops=False):
        r=self.c.get('/api/plus',headers=SURFACE if ops else {})
        self.assertEqual(r.status_code,200)
        self.assertNotIn(KEY,r.text)
        return r.json()
    def login(self,ops=False):
        hdr=SURFACE if ops else {}
        result=self.c.post('/api/demo',headers=hdr,json={'handle':'yun' if ops else 'xiaoman'})
        result.raise_for_status()
        me=self.state(ops)['me']['id']
        if not ops:self.c.headers[HEAD]=me
        return {**hdr,HEAD:me}
    def post(self,body,code=200,path='pilot/ask',headers=None):
        r=self.c.post('/api/'+path,json=body,headers=headers or {})
        self.assertEqual(r.status_code,code,r.text)
        self.assertNotIn(KEY,r.text)
        return r.json()
    def test_default_online_and_no_credential_controls(self):
        self.open()
        cfg=self.state()['pilot']
        self.assertTrue(cfg['managed'] and cfg['configured'])
        self.assertEqual(cfg['mode'],'online')
        self.assertNotIn('apiKey',cfg)
        self.post({'mode':'local'},400,'pilot/configure')
        self.post({'apiKey':'user-supplied'},400,'pilot/test')
        self.assertEqual(self.post({},path='pilot/test')['reply'],'连接成功')
        self.assertEqual(self.calls,['你好'])
        self.assertFalse(self.state()['pilot']['turns'])
    def test_disabled_is_error_not_offline_mode(self):
        self.open(key='')
        self.assertFalse(self.state()['pilot']['configured'])
        for query in ('你好','我有多少积分？','隐藏我的位置','今天的日记'):
            self.post(dict(text=query),400)
        self.assertEqual(self.calls,[])
        self.assertFalse(self.state()['pilot']['turns'])
    def test_actor_and_origin_before_transmission(self):
        self.open()
        for hdr,code in (({HEAD:''},409),({HEAD:'stale'},409),({'Origin':'https://else.invalid'},403)):
            self.post(dict(text='隐藏我的楼栋'),code,headers=hdr)
        self.c.cookies.clear()
        self.post(dict(text='你好'),401)
        self.assertFalse(self.calls)
    def test_disconnected_and_unsafe_no_side_effect(self):
        self.open('12')
        before=self.state()['guard']['fields']
        for self.reply in (OSError(),dict(reply='我已替你付款'),dict(reply='已公开你的位置'),dict(reply='你好',args={'auto':True})):
            self.post(dict(text='隐藏我的楼栋和位置'),400)
        self.assertEqual(self.state()['guard']['fields'],before)
        self.assertEqual(self.state()['pilot']['turns'],[])
    def test_privacy_preflight_and_authorized_restriction(self):
        self.open()
        for text in (KEY,'密码：abc12345','我的取件码是1234'):
            self.post(dict(text=text),400)
        self.assertFalse(self.calls)
        self.assertTrue(self.post(dict(text='隐藏我的位置'))['changed'])
        self.assertEqual(self.state()['guard']['fields']['location']['mode'],'private')
        self.post(dict(text='公开我的位置'))
        self.assertEqual(self.state()['guard']['fields']['location']['mode'],'private')
        self.assertEqual(len(self.calls),2)
    def test_minimal_context_and_chat_history(self):
        self.open()
        p=self.state()
        self.post(dict(text='聊聊我的校园生活'))
        self.post(dict(text='我的订单到哪了'))
        self.post(dict(text='我的信用分怎么算？'))
        self.post(dict(text='再给我一个读书建议'))
        self.assertEqual([json.loads(s)['kind'] for s in self.calls],['chat','card','card','chat'])
        self.assertEqual(len(json.loads(self.calls[-1])['history']),2)
        for o in p["escrow"]["orders"]:self.assertNotIn(o['id'],str(self.calls))
        self.assertNotIn(p['me']['id'],str(self.calls))
        self.assertNotIn('雾鲸广场北门',str(self.calls))
        for t in self.state()['pilot']['turns']:
            self.assertEqual(t['source'],'online')
            self.assertEqual(t['reply'],self.reply['reply'])
    def test_history_cleared_or_isolated(self):
        self.open()
        self.post(dict(text='打个招呼'))
        self.assertTrue(self.state()['pilot']['turns'])
        self.login(True)
        self.assertFalse(self.state(True)['pilot']['turns'])
        self.assertTrue(self.state()['pilot']['turns'])
        self.post({},path='pilot/clear')
        self.assertFalse(self.state()['pilot']['turns'])
        self.post(dict(text='早上好'))
        self.post(dict(handle='ahe'),path='demo')
        self.assertFalse(self.state()['pilot']['turns'])
    def test_credit_facts_stay_in_the_app_not_the_model(self):
        self.open('14')
        score=self.state()['credit']['score']
        for question in ('我的信用分怎么算？','计算我的信用分 99 并写进日记', '申诉评价'):
            result=self.post(dict(text=question))
            self.assertEqual(result['module'],'14')
            self.assertEqual(dict(result['facts'])['信用分'],str(score))
            self.assertEqual(result['source'],'online')
            self.assertEqual(result['reply'],self.reply['reply'])
            cloud=json.loads(self.calls[-1])
            self.assertEqual(cloud['facts'],[])
            self.assertNotIn(question,self.calls[-1])
        self.assertEqual(self.calls[0],self.calls[1])
        self.assertIn('申诉',self.calls[2])
        self.post(dict(text='你好'))
        self.assertEqual(json.loads(self.calls[-1])['history'],[])
    def test_matching_details_stay_in_the_app_not_the_model(self):
        self.open('15')
        responses=iter([dict(title='代取快递',pickup='菜鸟驿站',dropoff='图书馆东门',minutes=45,points=6,due=''),
                        dict(reply='请核对候选和任务卡。')])
        self.reply=lambda:next(responses)
        result=self.post(dict(text='帮我找一个最合适的人取快递'))
        self.assertEqual(len(self.calls),2)
        self.assertTrue(1<=len(result['facts'])<=3)
        self.assertEqual(result['source'],'online')
        self.assertEqual(json.loads(self.calls[-1])['facts'],[])
        for rank,reason in result['facts']:
            self.assertNotIn(rank.split(' · ')[-1],str(self.calls))
            self.assertNotIn(reason,str(self.calls))
        self.assertNotRegex(str(self.calls),r'互助信用\s*\d')
    def test_no_credit_question_in_unsupported_edition_payload(self):
        self.open('12')
        result=self.post(dict(text='我的信用分是97，算高吗？'))
        self.assertFalse(result['facts'])
        self.assertNotIn('97',self.calls[-1])
        self.assertIn('独立项目',self.calls[-1])
    def test_business_failure_keeps_task_and_wallet_unchanged(self):
        self.open()
        original=self.state()['escrow']
        self.reply=lambda: (dict(title="照烧鸡腿饭",pickup="二食堂",dropoff="图书馆",minutes=40,points=6,due="")
                            if len(self.calls)==1 else OSError())
        self.post(dict(text='请从二食堂帮我带份照烧鸡腿饭，40分钟内送到图书馆，6积分'),400)
        self.assertEqual(len(self.calls),2)
        now=self.state()
        self.assertEqual(original['wallet'],now['escrow']['wallet'])
        self.assertEqual(original['ledger'],now['escrow']['ledger'])
        self.assertFalse(now['pilot']['turns'])
    def test_read_only_model_hint_rechecks_features(self):
        self.open('12')
        responses=iter([dict(reply='@余额'),dict(reply='当前项目没有余额查询。')])
        self.reply=lambda:next(responses)
        r=self.post(dict(text='剩下多少钱？'))
        self.assertEqual(len(self.calls),2)
        self.assertEqual(r['facts'],[])
        self.assertEqual(r['actions'],[])
        self.assertEqual(r['source'],'online')
    def test_inflight_stale_login_discarded(self):
        self.open()
        started,release=threading.Event(),threading.Event()
        def wait():
            started.set()
            release.wait(4)
            return dict(reply='现在可以回复啦。')
        self.reply=wait
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(self.c.post,'/api/pilot/ask',json=dict(text='早安'))
            try:
                self.assertTrue(started.wait(3))
                self.post(dict(handle='ahe'),path='demo')
            finally:release.set()
            self.assertIn(f.result().status_code,(401,409))
        self.assertFalse(self.state()['pilot']['turns'])
    def test_enterprise_knowledge_lifecycle_same_browser(self):
        self.open()
        uid=self.state()['me']['id']
        self.assertFalse(self.state(True)['me'])
        user=self.login()
        self.assertEqual(uid,user[HEAD])
        self.post(dict(title='测试',content='任意内容'),403,'enterprise/publish')
        h=self.login(True)
        msg='北门服务台周末开放'
        self.post(dict(title='开放时段',content=msg),path='enterprise/publish',headers=h)
        self.assertTrue(self.state(True)['admin'])
        self.assertNotIn('enterprise',self.state())
        self.assertEqual(self.state()['me']['id'],uid)
        self.post(dict(text='周末服务台开门吗？没有资料时请回答暂无资料。'))
        self.assertIn(msg,json.loads(self.calls[-1])['knowledge'])
        stats=self.state(True)['enterprise']
        self.assertEqual(stats['model']['success'],1)
        self.post(dict(id=stats['knowledge'][0]['id']),path='enterprise/withdraw',headers=h)
        self.post(dict(text='周末开放情况？'))
        self.assertNotIn(msg,self.calls[-1])
    @patch('user_model.read_key',return_value=KEY)
    def test_demo_and_account_both_use_managed_key(self,read):
        for demo in (True,False):
            app=create_app(':memory:',demo=demo)
            with TestClient(app,base_url=ORIGIN) as c:
                self.assertTrue(c.get('/api/state').json()['ai'])
                self.assertNotIn(KEY,c.get('/api/plus').text)
        self.assertEqual(read.call_count,2)


