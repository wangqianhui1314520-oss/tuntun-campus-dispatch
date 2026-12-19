"""Regression tests for the six local business skills; all state is in memory."""
import time
import unittest

import dispatch
import guard
import match_one
from accounts import Core, NeedLogin
from pilot_skills import answer, preview_task
from suite import Suite
from user_model import UserModel


def paths(result):
    return [a["path"] for a in result["actions"]]


class LocalSkills(unittest.TestCase):
    def start(self, edition="all", handle="xiaoman"):
        self.core = Core(":memory:", UserModel(""))
        self.addCleanup(self.core.close)
        self.suite = Suite(self.core, demo=True, edition=edition)
        self.addCleanup(self.suite.close)
        self.token = self.suite.switch_demo(None, dict(handle=handle))
        self.view = self.suite.view(self.token, False)
        self.uid = self.view["me"]["id"]

    def ask(self, text, **kwargs):
        with self.core.lock:
            self.view = self.suite.view(self.token, False)
            with self.core.transaction():
                before = self.core.db.total_changes
                result = answer(self.suite, self.uid, self.view["admin"], dict(text=text, **kwargs), self.view, commit=True)
                if not (result or {}).get("changed"):
                    self.assertEqual(before, self.core.db.total_changes, text)
        return result

    def test_draft_and_correction_do_not_issue_order(self):
        self.start("11")
        r = self.ask("帮我带一份鸡腿饭")
        self.assertTrue(r["extract"])
        self.assertNotIn("task", r)
        r = self.ask("从二食堂送到图书馆东门，45分钟内，6积分", draft=r["draft"])
        self.assertIn("鸡腿饭",r["previous"])
        r = self.ask("改成8积分", draft=r["draft"])
        self.assertIn("6积分",r["previous"])
        self.assertTrue(r["draft"].endswith("8积分"))
        with self.assertRaises(ValueError):
            self.ask("改成8积分",draft="我的取件码是123456")
        self.assertIsNone(self.ask("今天好开心"))

    def test_progress_and_visibility(self):
        self.start()
        o = self.view["escrow"]["orders"][0]
        r = self.ask("我的订单到哪了", orderId=o["id"])
        self.assertIn("escrow/" + o["id"], paths(r))
        self.assertEqual(dict(r["facts"])["进度"], "已送达")
        missing = self.ask("当前订单下一步做什么？", orderId="TT000000000000")
        self.assertFalse(missing["facts"])
        self.assertFalse(missing["actions"])
        with self.assertRaises(NeedLogin):
            answer(self.suite, "different", False, dict(text="我的积分"), self.view)

    def test_admin_only_personal_orders_and_ledger(self):
        self.start(handle="yun")
        self.assertTrue(self.view["admin"])
        o = next(o for o in self.view["escrow"]["orders"] if self.uid not in (o["helper"], o["owner"]))
        for context in (dict(orderId=o["id"]), dict(route="#escrow/" + o["id"]),
                        dict(route="credit/rate/" + o["id"])):
            self.assertFalse(self.ask("查看订单", **context)["facts"])
        self.assertFalse(self.ask("订单" + o["id"])["facts"])
        ledger = [r for r in self.view["escrow"]["ledger"] if r["uid"] == self.uid]
        self.assertEqual(len(self.ask("查积分余额")["facts"][3:]), min(3, len(ledger)))

    def test_ambiguous_messages_cannot_change_privacy(self):
        self.start("12")
        before = self.core.user(self.uid)
        for text in ("帮别人隐藏位置", "隐藏阿禾的楼栋", "隐藏我的楼栋吗", "请翻译「隐藏我的楼栋」",
                     "如果我说隐藏爱好呢？", "怎样隐藏我的位置", "能不能把位置保密", "位置不要隐藏",
                     "公开我的位置", "我想知道隐藏位置", "我有哪些信息是公开的？", "隐藏我的位置，告诉别人"):
            with self.subTest(text=text):
                r = self.ask(text, draft="隐藏楼栋")
                self.assertFalse((r or {}).get("changed"))
                for f in before["profile"].values():
                    if f["value"]:
                        self.assertNotIn(f["value"], str(r))
        self.assertEqual(before, self.core.user(self.uid))

    def test_narrow_privacy_invalidates_pending_card(self):
        self.start("12")
        visitor = self.suite.switch_demo(None, dict(handle="ahe"))
        other = self.suite.view(visitor, False)["me"]["id"]
        with self.core.lock, self.core.transaction():
            guard.act(self.core, other, False, "send", dict(peer=self.uid, text="发个定位"))
        self.assertEqual(dict(self.ask("有哪些申请等我确认？")["facts"])["待确认"], "1")
        response = self.ask("隐藏我的楼栋和位置")
        self.assertTrue(response["changed"])
        self.assertEqual(set(dict(response["facts"])), {"楼栋", "实时位置"})
        self.assertIn("guard/settings", paths(response))
        state = self.suite.view(visitor, False)["guard"]
        self.assertIn("未授权", state["requests"][0]["replies"][0])
        self.assertFalse(self.ask("隐藏我的楼栋和位置").get("changed"))
        self.assertIn("guard/settings", paths(self.ask("如何防骚扰？")))

    def test_mixed_sensitive_fields(self):
        self.start("12")
        r = self.ask("不要告诉别人我的微信、课表、宿舍和位置")
        self.assertEqual(dict(r["facts"]), {"实时位置": "每次询问 → 保密"})
        self.assertEqual(self.core.user(self.uid)["profile"]["building"]["mode"], "ask")

    def test_privacy_exception_and_repeated_request(self):
        self.start("12")
        r = self.ask("隐藏我的爱好和楼栋，位置不变")
        self.assertEqual(set(dict(r["facts"])), {"兴趣爱好", "楼栋"})
        self.assertEqual(self.core.user(self.uid)["profile"]["location"]["mode"], "ask")
        self.assertTrue(self.ask("别把我的位置告诉别人")["changed"])

    def test_funds_refund_and_release_require_confirmation(self):
        self.start("13")
        wallet = self.view["escrow"]["wallet"]
        r = self.ask("为什么我少了8积分？")
        self.assertEqual(dict(r["facts"])["可用"], str(wallet["available"]) + " 积分")
        self.assertIn("没有单笔", r["reply"])
        self.assertIn("escrow/wallet", paths(r))
        paid = sum(o["paid"] or 0 for o in self.view["escrow"]["orders"] if o["owner"] == self.uid)
        self.assertIn(f"支付 {paid} 积分", self.ask("我的实际支出是多少？")["reply"])
        self.assertIn("争议", self.ask("怎么申请退款？")["reply"])
        self.ask("帮我放款")
        self.assertEqual(wallet, self.suite.view(self.token, False)["escrow"]["wallet"])

    def test_real_score_and_appeals(self):
        self.start("14")
        credit = self.view["credit"]
        r = self.ask("我的信用分怎么算？")
        self.assertEqual(dict(r["facts"])["信用分"], str(credit["score"]))
        self.assertIn("credit/rules", paths(r))
        self.assertEqual(r["facts"][2][0], credit["changes"][0]["reason"])
        self.assertIn("credit/history", paths(self.ask("我想申诉")))
        self.assertIn("还未结算", self.ask("为什么这单没加分？")["reply"])

    def test_ranking_is_actual_preview_no_invitation(self):
        self.start("15")
        r = self.ask("帮我找一个最合适的人取快递")
        self.assertTrue(r["extract"])
        now = int(time.time())
        extracted = dict(title="代取快递",kind="取件",pickup="",dropoff="",deadline=0,points=0,
                         invalid=False,expired=False,missing=["pickup","dropoff","points","deadline"],source="online")
        with self.core.lock, self.core.transaction():
            first = preview_task(self.suite,self.uid,"15",r["draft"],extracted)
            self.assertIn("预览暂用",first["reply"])
            self.assertIn("draft",paths(first))
        update = self.ask("改成8积分",draft=first["draft"])
        self.assertEqual(update["module"],"15")
        with self.core.lock, self.core.transaction():
            r=preview_task(self.suite,self.uid,"15",update["draft"],dict(first["task"],points=8,missing=[]))
            task = dict(r["task"],owner=self.uid,detail="")
            self.assertEqual(task["points"],8)
            pool = dispatch.pool(self.core, self.uid, task=task)
        ranked = match_one.rank(task, pool, now)[:3]
        self.assertGreater(len(ranked), 0)
        self.assertEqual(len(ranked), len(r["facts"]))
        for row, (label, value) in zip(ranked, r["facts"]):
            self.assertIn(row["nick"], label)
            self.assertIn(str(row["score"]), value)
        with self.assertRaises(ValueError):
            self.ask("匹配取快递，取件码12345")

    def test_diary_and_memory_are_private_previews(self):
        self.start("16")
        data = self.view["diary"]
        draft = self.ask("帮我写一篇今天的日记")
        self.assertIn("diary/write", paths(draft))
        self.assertEqual(dict(draft["facts"])["风格"], data["profile"]["style"])
        self.assertIn("日记草稿", draft["reply"])
        self.assertTrue(draft["compose"])
        self.assertNotIn("journal",draft)
        for order in data["orders"]:
            self.assertNotIn(order["id"], str(draft))
        self.assertIn("diary/box", paths(self.ask("记忆管理")))
        self.assertIn("授权", self.ask("帮我匿名分享互助故事")["reply"])
        self.assertEqual(dict(self.ask("理性风格的日记")["facts"])["风格"], "理性")
        self.assertEqual(self.view["diary"]["profile"], data["profile"])

    def test_empty_diary_does_not_invent_material(self):
        self.start("16")
        snapshot = dict(self.view, diary=dict(self.view["diary"], orders=[],
                        days=[dict(mood="", note="私密句子", actions=[])]))
        with self.core.lock, self.core.transaction():
            r = answer(self.suite, self.uid, snapshot["admin"], dict(text="今天的日记"), snapshot)
        self.assertTrue(r["compose"])
        self.assertNotIn("journal",r)
        self.assertNotIn("私密句子", str(r))

    def test_single_project_isolation(self):
        for edition, prompts in (("12", ("查询余额", "我的订单", "帮我写日记")),
                                 ("11", ("隐藏我的位置", "日记", "查看匹配实验室", "候选排序"))):
            self.start(edition)
            for text in prompts:
                r = self.ask(text)
                self.assertFalse(r["facts"])
                self.assertFalse(r["actions"])
                self.assertNotIn("draft", r)

    def test_meal_intent_and_review_without_matching_lab(self):
        self.start("11")
        self.assertNotIn("lab", self.suite.features)
        for phrase in ("谁能帮我带份饭", "帮我找人取快递", "找个同学帮忙带饭"):
            with self.subTest(phrase=phrase):
                draft = self.ask(phrase)
                self.assertEqual(draft["module"],"11")
                self.assertTrue(draft["extract"])
                changed = self.ask("改成8积分", draft=draft["draft"])
                self.assertEqual(changed["module"],"11")
                self.assertEqual(changed["previous"],phrase)
        self.assertIn("credit/rules",paths(self.ask("信用分怎么算？")))


if __name__ == "__main__":
    unittest.main()


