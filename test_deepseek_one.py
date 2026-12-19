"""Managed edition transport contracts. These tests never use a saved key."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from server import create_app
from user_model import UserModel


KEY = "test-only-provider-token"
QUERY = "请从二食堂带一份鸡腿饭，45分钟内到图书馆东门，6积分"
TASK = dict(title="鸡腿饭 × 1", pickup="二食堂", dropoff="图书馆东门", minutes=45, due="", points=6)


class ManagedDeepSeek(TestCase):
    def start(self, key=KEY, edition="all"):
        self.sent = []
        self.response = TASK
        def transport(secret, text, system, *, max_tokens):
            self.assertEqual(secret, KEY)
            self.sent.append(text)
            if isinstance(self.response, Exception):
                raise self.response
            if callable(self.response):
                return self.response()
            return json.dumps(self.response, ensure_ascii=False)
        app = create_app(":memory:", UserModel(key, transport=transport), demo=True, edition=edition)
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8130"))
        self.client.post("/api/demo", json={"handle":"xiaoman"}).raise_for_status()
        self.before = self.view()
        self.client.headers["X-Tuntun-User"] = self.before["me"]["id"]

    def view(self):
        response = self.client.get("/api/plus")
        self.assertNotIn(KEY, response.text)
        return response.json()

    def post(self, path, status=200, **body):
        response = self.client.post("/api/" + path, json=body)
        self.assertNotIn(KEY, response.text)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def test_draft_uses_provider_without_writing(self):
        self.start()
        with patch("match_one.parse", side_effect=AssertionError("unexpected offline parser")):
            task = self.post("dispatch/parse", text=QUERY, detail="备注不发送", mode="local",
                             task={"title":"伪造结果"}, spend=True, share=True)
        self.assertEqual(task["source"], "online")
        self.assertEqual(task["model"], "deepseek-flash")
        self.assertEqual(task["title"], TASK["title"])
        self.assertEqual(task["missing"], [])
        self.assertEqual(len(self.sent), 1)
        payload = json.loads(self.sent[0])
        self.assertEqual(set(payload), {"message", "now"})
        self.assertEqual(payload["message"], QUERY.replace("，", ","))
        for secret in ("云鲸楼","雾鲸广场北门","星河-506",self.before["me"]["id"],"备注不发送"):
            self.assertNotIn(secret, str(self.sent))
        for k in ("orders","wallet","ledger"):
            self.assertEqual(self.view()["escrow"][k], self.before["escrow"][k])

    def test_model_omissions_not_guessed_from_sentence(self):
        self.start(edition="11")
        self.response = dict(TASK, pickup="", points=0, minutes=0)
        task = self.post("dispatch/parse", text=QUERY)
        self.assertEqual(set(task["missing"]), {"pickup","points","deadline"})
        self.assertEqual([task["pickup"],task["points"],task["deadline"]], ["",0,0])
        self.assertEqual(task["inferred"], [])

    def test_privacy_edition_cannot_submit_task(self):
        self.start(edition="12")
        self.post("dispatch/parse", 403, text=QUERY)
        self.assertFalse(self.sent)

    def test_missing_key(self):
        self.start("")
        self.post("dispatch/parse", 400, text=QUERY)
        self.assertFalse(self.sent)

    def test_network_and_invalid_results_never_fall_back(self):
        self.start()
        self.response = OSError(KEY)
        self.post("dispatch/parse", 400, text=QUERY)
        self.assertEqual(len(self.sent),1)
        for bad in (dict(TASK,points=True), dict(TASK,points=100), dict(TASK,spend=True),
                    dict(TASK,dropoff="雾鲸广场北门"),dict(TASK,pickup="取件码5678"),
                    dict(TASK,title="已替你发布订单"), dict(TASK,due="2026-01-01 09:00"),
                    dict(TASK,minutes=43201), dict(TASK,minutes="45")):
            self.response = bad
            self.post("dispatch/parse", 400, text=QUERY)
        self.assertEqual(self.view()["escrow"]["wallet"], self.before["escrow"]["wallet"])

    def test_sensitivity_and_identity_before_transmission(self):
        self.start()
        for text in (KEY,"取件码 5678","宿舍号是314","送到雾鲸广场北门","电话 13800000000","改单 TTABCDEF123ABC",
                     "帮我带饭，我的信用分是92", "代取快递，互 助 信 用 87"):
            self.post("dispatch/parse",400,text=text)
        for actor in ("","other"):
            self.assertEqual(self.client.post("/api/dispatch/parse",headers={"X-Tuntun-User":actor},
                                              json={"text":QUERY}).status_code,409)
        self.assertFalse(self.sent)

    def test_identity_rechecked_after_network(self):
        self.start()
        started, release = threading.Event(), threading.Event()
        def slow():
            started.set()
            release.wait(3)
            return json.dumps(TASK)
        self.response = slow
        with ThreadPoolExecutor(1) as pool:
            request = pool.submit(self.client.post, "/api/dispatch/parse",json={"text":QUERY})
            self.assertTrue(started.wait(3))
            try:
                self.post("demo", handle="ahe")
            finally:
                release.set()
            self.assertEqual(request.result().status_code, 401)
