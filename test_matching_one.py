"""离线解析、评分、独立主人回执和 TUNTUN/2.0 导出消息。仅用虚构数据。"""
import json
import time
import unittest
from unittest.mock import patch
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from jsonschema import Draft202012Validator, FormatChecker

import credit
import diary
import dispatch
import escrow
import match_one as m
from accounts import Core, defaults, dumps


def at(hour, minute=0, day=18):
    return int(datetime(2026, 12, day, hour, minute, tzinfo=m.SHANGHAI).timestamp())


class Language(unittest.TestCase):
    def test_meal(self):
        card = m.parse("给六个积分，中午十二点二十五前到图书馆东门，从第二食堂带两碗牛肉面，微辣，不要香菜", at(9))
        self.assertEqual(card["title"], "牛肉面 × 2（微辣、不要香菜）")
        self.assertEqual((card["pickup"], card["dropoff"]), ("二食堂", "图书馆东门"))
        self.assertEqual((card["points"], card["deadline"]), (6, at(12, 25)))
        self.assertFalse(card["missing"] or card["inferred"] or card["invalid"])

    def test_aliases_and_corrections(self):
        card = m.parse("给5积分，奶茶店带两杯奶茶去教学楼，明晚八点半，改成6积分", at(19))
        self.assertEqual((card["pickup"], card["dropoff"]), ("奶茶店", "教学楼"))
        self.assertEqual((card["points"], card["deadline"]), (6, at(20, 30, 19)))
        card = m.parse("带照烧鸡腿饭到三号楼，改成两份，换成少盐", at(8))
        self.assertEqual(card["inferred"], ["pickup"])
        self.assertEqual(card["title"], "照烧鸡腿饭 × 2（少盐）")
        self.assertEqual(card["dropoff"], "3号楼大堂")

    def test_relative_clocks(self):
        for period, minutes in [("半小时内", 30), ("半个小时", 30), ("一刻钟内", 15),
                                ("九十分钟后", 90), ("1个半小时", 90), ("1小时20分钟", 80),
                                ("３０分钟内", 30), ("40分之内", 40), ("２个小时", 120)]:
            with self.subTest(period):
                result = m.parse(f"从驿站送快递到5号楼，{period}，7积分", at(23, 47))
                self.assertEqual((result["deadline"], result["points"]), (at(23, 47) + minutes*60, 7))
                self.assertFalse(result["invalid"])
        self.assertTrue(m.parse("今天中午12:20", at(13))["expired"])
        self.assertFalse(m.parse("明天中午12:20", at(13))["expired"])
        self.assertEqual(m.parse("明早8点，8:30前送到", at(23))["deadline"], at(8, 30, 19))

    def test_no_raw_data_or_invented_values(self):
        card = m.parse("牛肉面，联系人：虚拟代号X，电话：00000000000，房间999", at(9))
        for token in ["虚拟代号X", "0000000", "999"]:
            self.assertNotIn(token, str(card))
        self.assertEqual(set(card["missing"]), {"pickup", "dropoff", "points", "deadline"})
        self.assertFalse(m.parse("13号楼，25:61送到", at(9))["dropoff"])
        self.assertTrue(m.parse("25:61送到", at(9))["invalid"])
        self.assertFalse(m.parse("10分钟内", at(9))["invalid"])

    def test_points_are_not_cash_or_minutes(self):
        for text in ("12点25分", "中午十二点五分送到", "12:25分", "6分钟", "六分熟"):
            self.assertEqual(m.parse(text, at(9))["points"], 0, text)
        for text in ("跑腿费6元", "人民币6元", "-6积分", "1.6积分", "51积分", "6积分或8积分"):
            self.assertTrue(m.parse(text, at(9))["invalid"], text)
            self.assertEqual(m.parse(text, at(9))["points"], 0, text)
        for text in ("50积分", "五十个积分", "跑腿费50"):
            self.assertEqual(m.parse(text, at(9))["points"], 50, text)


class Ranking(unittest.TestCase):
    def setUp(self):
        self.card = m.parse("从二食堂带一份鸡腿饭到3号楼大堂，45分钟内，6积分", at(10))
        self.person = dict(uid="A", nick="同学甲", building="二食堂", free="08:00-19:00",
                           credit=80, will=82, handle="alpha")

    def test_students_and_overnight(self):
        people = m.students()
        self.assertGreaterEqual(len(set(p["nick"] for p in people)), 24)
        self.assertTrue(all(p["style"] and p["building"] and p["free"] for p in people))
        people[0]["likes"].clear()
        self.assertTrue(m.students()[0]["likes"])
        for h in range(24):
            now = at(h, 55)
            rows = m.rank(dict(self.card, deadline=now+2700), m.students(), now)
            self.assertGreaterEqual(len(rows), 10)
        overnight = dict(self.person, free="22:30-02:00")
        self.assertTrue(m.rank(dict(self.card, deadline=at(1, 40)), [overnight], at(1)))

    def test_four_axes_and_stable_order(self):
        variants = [dict(uid="B", credit=20), dict(uid="C", will=45),
                    dict(uid="D", building="一食堂"), dict(uid="E", free="10:26-10:45")]
        people = [dict(self.person, **diff) for diff in variants] + [self.person, self.person.copy()]
        rows = m.rank(self.card, people, at(10))
        self.assertEqual(rows, m.rank(self.card, list(reversed(people)), at(10)))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["handle"], "alpha")
        self.assertEqual(rows[0]["uid"], "A")
        self.assertTrue(all(p["score"] < rows[0]["score"] for p in rows[1:]))
        self.assertEqual(rows[0]["parts"], [100, 89, 82, 80])
        self.assertEqual(rows[0]["score"], 89.75)
        for p in rows:
            self.assertTrue(all(x in p["reason"] for x in ["取点", "预计", "意愿", "信用"]))
        self.assertNotIn("score", self.person)

    def test_deadline_busy_block_and_owner(self):
        people = [self.person, dict(self.person, uid="B", busy=True),
                  dict(self.person, uid="C", online=False), dict(self.person, uid="D", free="11:00-13:00")]
        self.assertFalse(m.rank(dict(self.card, owner="A"), people, at(10)))
        self.assertFalse(m.rank(self.card, people, at(10, 44)))
        self.assertFalse(m.rank(self.card, people, at(11)))
        self.assertFalse(m.rank(dict(self.card, points=51), people, at(10)))

    def test_screening_and_owner_are_different(self):
        people = m.students()
        rows = m.rank(self.card, people, at(10))
        self.assertTrue(any(not p["willing"] for p in rows))
        for p in rows:
            if not p["willing"]:
                self.assertFalse(m.simulate_owner(self.card, p, at(10)))
        answers = {m.simulate_owner(self.card, p, at(10)) for p in rows if p["willing"]}
        self.assertEqual(answers, {False, True})
        for p in rows:
            again = m.rank(self.card, [p], at(10))[0]
            self.assertEqual(m.simulate_owner(self.card, p, at(10)), m.simulate_owner(self.card, again, at(10)))
        overloaded = dict(self.card, title="鸡腿饭 × 9")
        self.assertFalse(any(p["willing"] for p in m.rank(overloaded, people, at(10))))

    @staticmethod
    def cohort_requests():
        return [
            "从二食堂带份鸡腿饭到图书馆东门，40分钟内，6积分",
            "从菜鸟驿站取件送到三号宿舍，半小时内，5积分",
            "从打印店打印两份资料送到教学楼，40分钟内，6积分",
            "从三号宿舍借一把伞送到操场，30分钟内，6积分",
            "从一食堂带饭到一号宿舍，40分钟内，5积分",
            "帮我从菜鸟驿站取快递送到二号宿舍，45分钟内，4积分",
            "从图书馆帮忙送书到校门，50分钟内，6积分",
            "从一号宿舍借个充电宝送到图书馆，四十分钟内，6积分",
            "从打印店打印讲义带到三号宿舍，35分钟内，6积分",
            "从超市带些面包到二号宿舍，40分钟内，6积分",
        ]

    def test_ten_distinct_fictional_requests(self):
        total = 0
        for text in self.cohort_requests():
            task = m.parse(text, at(10))
            self.assertFalse(task["invalid"] or task["missing"], text)
            rows = m.rank(task, m.students()[1:], at(10))
            accepted = next((i for i,p in enumerate(rows) if m.simulate_owner(task, p, at(10))), None)
            self.assertIsNotNone(accepted, text)
            total += accepted // 3 + 1
        self.assertLessEqual(total, 30)

    @patch("time.time", return_value=at(10))
    def test_ten_confirmed_orders_in_edition_15(self, clock):
        """Fixed fixtures, not the judge's live trial. No simulated owner responses."""
        from suite import Suite
        core = Core(":memory:", SimpleNamespace(enabled=False))
        self.addCleanup(core.close)
        app = Suite(core, demo=True, edition="15")
        self.addCleanup(app.close)
        handles = dict(core.db.execute("SELECT handle,id FROM users"))
        sessions = {}
        owner = "xiaoman"

        def token(who):
            if who not in sessions:
                sessions[who] = app.switch_demo(None, dict(handle=who))
            return sessions[who]

        def post(who, action, **body):
            return app.command(token(who), handles[who], action, body)

        def snapshot():
            return app.view(token(owner), False)

        post(owner, "dispatch/begin", confirm=True)
        cohort = []
        for n, query in enumerate(self.cohort_requests()):
            # Fill the manual order fields from a fixed fixture; production
            # extraction and model transport are tested separately.
            task = m.parse(query, clock.return_value)
            ref = post(owner, "escrow/create", key=f"cohort-{n}", spend=True, share=True,
                       **{k: task[k] for k in ("title","points","deadline","pickup","dropoff")})
            cohort.append(ref["id"])
            for _ in range(3):
                order = next(o for o in snapshot()["escrow"]["orders"] if o["id"] == ref["id"])
                invites = order["a2a"]["sends"]
                self.assertTrue(all(i["reason"] for i in invites))
                waiting = [i for i in invites if i["state"] == "waiting"]
                if n == 0 and order["a2a"]["wave"] == 1:
                    # Force an expansion by declining the entire first wave.
                    for invitation in waiting:
                        post(invitation["handle"], "escrow/pass", **ref, wave=1)
                    continue
                if waiting:
                    break
            else:
                self.fail(f"No eligible invitee within three rounds: {query}")
            candidate = waiting[0]
            offer = post(candidate["handle"], "escrow/claim", **ref, wave=candidate["wave"],
                         meet=True, share=True)
            before = snapshot()["dispatch"]["field"]
            self.assertEqual(before["solved"], n)
            self.assertIsNone(before["avg"])
            post(owner, "escrow/accept", **offer, meet=True, share=True, spend=True)
        result = snapshot()["dispatch"]["field"]
        rows = result["results"]
        self.assertEqual([r["id"] for r in rows], cohort)
        self.assertEqual(result["solved"], 10)
        self.assertTrue(all(r["confirmed"] and r["status"] == "agreed" for r in rows))
        self.assertGreater(rows[0]["wave"], 1)
        self.assertTrue(all(len(r["contacts"]) == r["wave"] for r in rows))
        self.assertTrue(all(1 <= wave["count"] <= 3 for r in rows for wave in r["contacts"]))
        self.assertEqual(result["avg"], sum(r["wave"] for r in rows) / 10)
        self.assertLessEqual(result["avg"], 3)


class Wire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = json.loads(Path(__file__).with_name("message.schema.json").read_text("utf-8"))
        Draft202012Validator.check_schema(spec)
        cls.validator = Draft202012Validator(spec, format_checker=FormatChecker())

    def test_all_dispatch_types_and_invalid_payloads(self):
        terms = dict(points=6, dropoff="图书馆", deadline=at(11))
        base = dict(text="核对一下！", style="理性")
        for internal, kind in dispatch.TYPES.items():
            packet = {"v":"2.0", "id":"m1", "taskId":"TTABCDEF123456", "from":"A", "to":"B",
                      "at":"2026-12-18T10:00:00+08:00", "type":kind}
            body = dict(base)
            if internal in ("invite", "proposal", "agree", "counter"):
                body.update(terms)
            if internal == "invite":
                body.update(round=1, title="带饭", pickup="一食堂")
            if internal == "counter":
                body.update(changes=["积分"])
            if internal == "screen":
                body.update(passed=True)
            self.validator.validate(dict(packet, body=body))
            self.assertFalse(self.validator.is_valid(dict(packet, body=dict(body, phone="x"))))
            self.assertFalse(self.validator.is_valid(dict(packet, body=dict(body, points=51))))
            if internal == "counter":
                for value in ([], ["时间", "时间"], ["位置"], ["积分", "时间", "私信"]):
                    self.assertFalse(self.validator.is_valid(dict(packet, body=dict(body, changes=value))))

    def test_actual_negotiation_through_release(self):
        c = Core(":memory:", SimpleNamespace(enabled=False))
        self.addCleanup(c.close)
        c.is_demo = False
        for module in (escrow, diary, credit, dispatch):
            module.setup(c)
        now = int(time.time())
        for uid in ("agentA", "agentB"):
            c.db.execute("INSERT INTO users VALUES (?,?,?,?,?,1,?)",
                         (uid, uid, b"", b"", dumps(defaults(dict(nick=uid))), now))
        with c.transaction():
            dispatch.provision(c)
            dispatch.act(c, "agentB", False, "prefs", dict(building="二食堂", minimum=1, available=True))
            card = dict(title="鸡腿饭 × 1", detail="", pickup="二食堂", dropoff="图书馆", points=6,
                        deadline=now+3600, spend=True, share=True, key="case")
            x = dispatch.order(c, "agentA", False, "create", card)
            x = dispatch.order(c, "agentB", False, "claim",
                              dict(x, wave=1, meet=True, share=True, points=8, dropoff="图书馆东门", deadline=now+4800))
            for uid,action in [("agentA","accept"), ("agentB","pickup"), ("agentB","arrive"),
                               ("agentA","receive"), ("agentA","release")]:
                x = dispatch.order(c, uid, False, action, dict(x, meet=True, share=True, spend=True))
            data = escrow.view(c, "agentA", False)
            dispatch.attach(c, "agentA", False, data)
            messages = data["orders"][0]["a2a"]["messages"]
            self.assertEqual([msg["type"] for msg in messages],
                             ["task.invite", "rule.check", "offer.counter", "deal.confirm",
                              "meal.picked", "meal.arrived", "meal.received", "points.settle"])
            self.assertEqual(messages[2]["body"]["changes"], ["积分", "时间", "交接点"])
            for msg in messages:
                self.validator.validate(msg)
