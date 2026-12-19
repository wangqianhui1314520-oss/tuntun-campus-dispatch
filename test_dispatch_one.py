"""Reproducible cross-module regression tests. Local synthetic accounts only."""
import time
from unittest import TestCase
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from accounts import Core
from suite import Suite
import dispatch
import escrow


class One(TestCase):
    def setUp(self):
        self.c=Core(":memory:",SimpleNamespace(enabled=False))
        self.addCleanup(self.c.close)
        self.app=Suite(self.c,True)
        self.addCleanup(self.app.close)
        self.ids=dict(self.c.db.execute("SELECT handle,id FROM users"))
        self.session={}
        self.card=dict(points=9,title="鸡腿饭 × 1",pickup="二食堂",dropoff="3号楼大堂",
                       deadline=int(time.time())+3600,key="school",spend=True,share=True)
        self.owner="xiaoman"

    def token(self,who):
        if who not in self.session:
            self.session[who]=self.app.switch_demo(None,dict(handle=who))
        return self.session[who]

    def view(self,who="xiaoman"):
        return self.app.view(self.token(who),False)

    def cmd(self,who,op,ref=None,**kw):
        return self.app.command(self.token(who),self.ids[who],op if "/" in op else "escrow/"+op,dict(ref or {},**kw))

    def create(self,**kw):
        return self.cmd(self.owner,"create",self.card,**kw)

    def find(self,ref,who="xiaoman"):
        return next(o for o in self.view(who)["escrow"]["orders"] if o["id"]==ref["id"])

    def waiting(self,ref):
        return [p['handle'] for p in self.find(ref)['a2a']['sends'] if p['state']=='waiting']

    def audit(self):
        a=self.view("yun")["escrow"]["audit"]
        self.assertEqual(a['difference'],0)
        self.assertTrue(a['ok'])

    def test_directed_only_and_first_proposal_stops_remainder(self):
        for k in ("share","spend"):
            with self.assertRaises(ValueError):
                self.create(**{k:False})
        ref=self.create()
        self.assertEqual(self.create(),ref)
        pending=self.waiting(ref)
        self.assertGreaterEqual(len(pending),2)
        outsider=next(h for h in self.ids if h not in pending+[self.owner,"yun"])
        self.assertNotIn(ref['id'],str(self.view(outsider)))
        for h,w,consent in [(outsider,1,True),(pending[0],2,True),(pending[0],1,False)]:
            with self.assertRaises(ValueError):
                self.cmd(h,'claim',ref,wave=w,meet=consent,share=True)
        def compete(h):
            try:
                self.cmd(h,'claim',ref,wave=1,meet=True,share=True)
                return h
            except ValueError:
                return None
        for h in pending:
            self.token(h)
        with ThreadPoolExecutor(3) as t:
            winners=[h for h in t.map(compete,pending) if h]
        self.assertEqual(len(winners),1)
        for h in set(pending)-set(winners):
            self.assertNotIn(ref["id"],str(self.view(h)))
        self.audit()

    def test_widen_after_declines_and_recruit_without_repeat_hold(self):
        ref=self.create()
        for h in self.waiting(ref):
            self.cmd(h,'pass',ref,wave=1)
        j=self.find(ref)["a2a"]
        self.assertGreaterEqual(j["wave"],2)
        h=self.waiting(ref)[0]
        proposal=self.cmd(h,"claim",ref,wave=j["wave"],meet=True,share=True)
        self.cmd(h,"decline",proposal)
        sends=self.find(ref)["a2a"]["sends"]
        self.assertEqual(len(sends),len({p["handle"] for p in sends}))
        for n in {p["wave"] for p in sends}:
            self.assertLessEqual(sum(p['wave']==n for p in sends),3)
        self.assertEqual([r['kind'] for r in self.view()['escrow']['ledger'] if r['id']==ref['id']],['hold'])
        self.audit()

    def test_caps_reset_and_user_cannot_refund_to_reuse(self):
        old=self.view()['escrow']['limits']
        self.assertEqual((old["single"],old["daily"]),(50,100))
        for n in (0,51,True,1.0):
            with self.assertRaises(ValueError):
                self.cmd(self.owner,"limits",single=n,daily=70)
        self.cmd(self.owner,"limits",single=10,daily=old["spent"]+9)
        ref=self.create()
        self.cmd(self.owner,"cancel",ref)
        with self.assertRaises(ValueError):
            self.create(key="other",points=1)
        self.assertEqual(self.view()['escrow']['limits']['remaining'],0)
        self.assertEqual(escrow.limits(self.c.db,self.ids[self.owner],int(time.time())+86400)["spent"],0)
        self.audit()

    def test_proposal_reprice_atomic_and_replay_proof(self):
        for offer in [4,12]:
            before=self.view()['escrow']
            ref=self.create(key="raise"+str(offer))
            handle=self.waiting(ref)[0]
            ref=self.cmd(handle,"claim",ref,wave=1,meet=True,share=True,points=offer,
                         deadline=self.card['deadline']+60,dropoff="体育馆")
            self.assertEqual(self.find(ref)["points"],9)
            self.assertNotIn(ref["id"],[s["id"] for s in self.view()["diary"]["stories"]])
            for key in ("meet","share","spend"):
                with self.assertRaises(ValueError):
                    self.cmd(self.owner,"accept",ref,**dict(dict(share=True,meet=True,spend=True),**{key:False}))
            if offer>9:
                self.cmd(self.owner,"limits",single=50,daily=before["limits"]["spent"]+10)
                with self.assertRaises(ValueError):
                    self.cmd(self.owner,"accept",ref,meet=True,share=True,spend=True)
                self.assertEqual(self.find(ref)["points"],9)
                self.cmd(self.owner,"limits",single=50,daily=100)
            ok=self.cmd(self.owner,"accept",ref,meet=True,share=True,spend=True)
            with self.assertRaises(ValueError):
                self.cmd(self.owner,"accept",ref,meet=True,share=True,spend=True)
            self.assertEqual(self.view()['escrow']['wallet']['frozen'],before["wallet"]["frozen"]+offer)
            self.assertIn("积分、时间、交接点",str(dispatch.story(self.c,self.ids[self.owner])))
            self.assertNotIn("体育馆",str(dispatch.story(self.c,self.ids[self.owner])))
            self.audit()
            self.cmd(self.owner,"cancel",ok)
            self.assertEqual(self.view()['escrow']['wallet'],before["wallet"])
            self.audit()

    def test_field_tracks_first_ten_not_best_ten_and_lab_never_transfers(self):
        original=self.view()["escrow"]["wallet"]
        self.cmd(self.owner,"dispatch/begin",confirm=True)
        queries=["带份饭到图书馆东门"]*9+["跑腿费100积分，帮忙送一份牛肉饭到体育馆"]
        res=self.cmd(self.owner,"dispatch/run",requests=queries)
        self.assertIsNone(res['avg'])
        self.assertEqual(self.view()["escrow"]["wallet"],original)
        self.assertEqual(self.view()["dispatch"]["field"]["results"],[])
        refs=[]
        for i in range(11):
            r=self.create(key="loop"+str(i),points=5)
            refs.append(r["id"])
            self.cmd(self.owner,"cancel",r)
        f=self.view()["dispatch"]["field"]
        self.assertEqual([q["id"] for q in f["results"]],refs[:10])
        self.assertIsNone(f["avg"])
        self.audit()

    def test_expiry_ledger_and_message_immutability(self):
        before=self.view()['escrow']['wallet']
        entry=self.create(short=True)
        self.assertEqual(self.create(short=True),entry)
        with patch.object(escrow,'time',SimpleNamespace(time=lambda:self.card['deadline'])):
            with self.c.transaction():
                escrow.tick(self.c)
        self.assertEqual(self.find(entry)["status"],"expired")
        self.assertEqual(self.view()['escrow']['wallet'],before)
        ref=self.create(key="new")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.db.execute("UPDATE one_msg SET kind='agree' WHERE id=?",(ref['id'],))
        self.audit()

