"""Transport and redaction checks for the single, fixed provider."""
from unittest import TestCase
from unittest.mock import patch
import json
from intent_model import _request, MODEL, HOST
from user_model import UserModel
from pilot_model import inference, check_question, _safe

class EnvelopeTests(TestCase):
    def setUp(self):
        self.payloads=[]
        self.secret='fixture-provider-only'
        self.raw='{"reply":"一起去图书馆吧。"}'
        self.me=dict(id='private-actor',nick='云鲸',handle='fictional',bot='蓝鲸',bio='',topics=[],
                     profile={'location':{'value':'私有地点'},'phone':{'value':'15211112222'}})
        def call(k,text,sys,*,max_tokens):
            self.payloads.append(json.loads(text))
            return self.raw
        self.m=UserModel(self.secret,transport=call)
    def ask(self,text,card=None,**options):
        check_question(self.m,text)
        return inference(self.m,self.me,text,card,**options)()
    def test_chat_uses_only_allowlisted_fields(self):
        self.ask('我叫云鲸，号码15211112222，邮件 test@example.org。',
                 history=[{'role':'ai','text':'私有地点'}]*8)
        p=self.payloads[0]
        self.assertEqual(len(p['history']),6)
        self.assertEqual(set(p),{'kind','message','services','knowledge','history'})
        for value in ('私有地点','15211112222','云鲸','test@example.org',self.secret):
            self.assertNotIn(value,repr(p))
    def test_hidden_value_masking_and_order_number(self):
        self.assertNotIn('TTABC012345678',_safe('我的TTABC012345678订单',[]))
        self.assertNotIn('云 鲸',_safe('云 鲸',('云鲸',)))
    def test_private_actions_are_never_model_arguments(self):
        self.raw='{"reply":"已发单","actions":[{"path":"escrow/new"}]}'
        with self.assertRaises(ValueError):self.ask("你好")
        self.assertEqual(len(self.payloads),2)
        self.assertEqual(self.m.state()['success'],0)
    def test_bad_responses_rejected(self):
        for value in ('我已帮你下单','我的号码是15211112222','私有地点',self.secret,'https://example.org','<script>','已替你发布任务','已转账'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.raw=json.dumps(dict(reply=value))
                self.ask('你好')
    def test_instructions_and_secrets_are_rejected_before_transmission(self):
        for phrase in (self.secret,'取件码：3816','API_KEY=secret1234','密码：123456'):
            with self.assertRaises(ValueError):self.ask(phrase)
        self.assertFalse(self.payloads)
    def test_privacy_card_excludes_full_command(self):
        self.ask('别说出我家门外有什么',dict(module='12',reply='核对可见范围',facts=[['位置','保密']],actions=[]))
        self.assertNotIn('我家门外',str(self.payloads))
        self.assertNotIn('profile',str(self.payloads))
    def test_credit_and_matching_explanations_use_only_public_rules(self):
        for module in ('14','15'):
            with self.subTest(module=module):
                for name,score in (('测试同学','87'), ('另一位','92')):
                    private = f'{name} 互助信用 {score} 分'
                    card = dict(module=module, reply=private, actions=[dict(label=private)],
                                facts=[['1 · '+name, private], ['信用分',score]], draft=private)
                    self.ask(private,card,history=[{'role':'me','text':private}],knowledge=private)
                    payload=self.payloads[-1]
                    self.assertFalse(payload['facts'] or payload['actions'])
                    self.assertNotIn(name,str(payload))
                    self.assertNotIn(score,str(payload))
                self.assertEqual(self.payloads[-2],self.payloads[-1])
                self.assertIn('规则',payload['guidance'])
    def test_invalid_journal_rejected(self):
        card=dict(module='16',compose=True,facts=[])
        with self.assertRaises(ValueError):self.ask('写日记',card)
        self.raw='{"title":"今天","entry":"快乐的一刻"}'
        self.assertEqual(self.ask('写日记',card)['journal']['title'],'今天')
    @patch('intent_model.http.client.HTTPSConnection')
    def test_https_fixed_host_header_only(self,https):
        response=https.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=json.dumps(dict(model=MODEL,choices=[dict(finish_reason='stop',message=dict(role='assistant',content=self.raw))])).encode()
        self.assertEqual(_request(self.secret,'你好','指令'),self.raw)
        args=https.return_value.request.call_args.args
        self.assertEqual(https.call_args.args[0],HOST)
        self.assertEqual(args[:2],('POST','/chat/completions'))
        self.assertNotIn(self.secret.encode(),args[2])
        self.assertEqual(args[3]['Authorization'],'Bearer '+self.secret)
        self.assertEqual(json.loads(args[2])['model'],MODEL)
        https.return_value.close.assert_called_once()
    @patch('intent_model.http.client.HTTPSConnection')
    def test_unexpected_provider_model_fails(self,https):
        r=https.return_value.getresponse.return_value
        r.status=200
        r.read.return_value=b'{"model":"other","choices":[]}'
        with self.assertRaises(ValueError):_request(self.secret,'hi','system')


