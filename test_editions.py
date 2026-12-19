"""Exercise every product with temporary databases. No browser or network needed."""
from contextlib import closing
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from editions import EDITION, default_port, read_edition
from manage import manage
from server import create_app, data_file
from user_model import UserModel

ORIGIN = "http://127.0.0.1:8130"
IDS = ("all", "11", "12", "13", "14", "15", "16")
REQUEST = "帮我从第二食堂带一份照烧鸡腿饭，45分钟内送到3号楼大堂，跑腿费6积分"


def edition_provider(edition):
    if edition == "12":
        return UserModel("")
    def extract(key, text, system, *, max_tokens):
        assert REQUEST.replace("，", ",") in text
        return '{"title":"照烧鸡腿饭 × 1","pickup":"第二食堂","dropoff":"3号楼大堂","minutes":45,"points":6,"due":""}'
    return UserModel("test-only-edition", transport=extract)


class Editions(TestCase):
    def test_default_ports_paths_and_configuration(self):
        self.assertIn(EDITION, IDS)
        with TemporaryDirectory() as tmp, patch.dict("os.environ", TUNTUN_ONE_DATA=tmp):
            config = Path(tmp, "edition.json")
            config.write_text('{"id":"12"}', encoding="utf-8-sig")
            self.assertEqual(read_edition(config), "12")
            for invalid in ('{"id":"../all"}', '{"id":12}', '{}', '[]'):
                config.write_text(invalid, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_edition(config)
            files = set()
            for i, edition in enumerate(IDS):
                self.assertEqual(default_port(True, edition), 8210 + i)
                self.assertEqual(default_port(False, edition), 8310 + i)
                for demo in (True, False):
                    path = data_file(demo, edition)
                    self.assertEqual(path.parent, Path(tmp, edition).resolve())
                    files.add(path)
            self.assertEqual(len(files), 14)

    def test_reject_cross_edition_database(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp, "users.db")
            for edition in ("11", "12", "11"):
                app = create_app(db, UserModel(""), edition=edition)
                if edition == "12":
                    with self.assertRaisesRegex(ValueError, "各自的数据库"):
                        with TestClient(app, base_url=ORIGIN):
                            pass
                else:
                    with TestClient(app, base_url=ORIGIN) as client:
                        self.assertEqual(client.get("/api/plus").json()["edition"], edition)

    def test_independent_demo_read_write_boundaries(self):
        for edition in IDS:
            with self.subTest(edition=edition):
                app = create_app(":memory:", edition_provider(edition), demo=True, edition=edition)
                with TestClient(app, base_url=ORIGIN) as client:
                    self.check_edition(client, edition)

    def test_registered_users_and_companion(self):
        for edition in IDS:
            with self.subTest(edition=edition), TemporaryDirectory() as tmp:
                db = Path(tmp) / "users.db"
                app = create_app(db, edition_provider(edition), edition=edition)
                with TestClient(app, base_url=ORIGIN) as a, closing(TestClient(app, base_url=ORIGIN)) as b:
                    password = token_urlsafe(16)

                    def act(client, action, **fields):
                        response = client.post("/api/"+action, json=fields)
                        self.assertEqual(response.status_code, 200, response.text)
                        return response.json()

                    def view(client):
                        return client.get("/api/plus").json()

                    for handle, client in [("host", a), ("friend", b)]:
                        act(client, "register", handle=handle, nick=handle, password=password)
                        user = view(client)
                        self.assertFalse(user["admin"])
                        client.headers["X-Tuntun-User"] = user["me"]["id"]
                    uid = view(a)["me"]["id"]
                    peer = view(b)["me"]["id"]
                    act(a, "friend/request", handle="friend")
                    act(b, "friend/accept", uid=uid)
                    room = act(a, "room/start", mode="chat", users=[peer])["id"]
                    act(a, "room/say", id=room, text="今天一起读书吗？")
                    self.assertEqual(b.get("/api/state").json()["rooms"][0]["messages"][0]["sender"], uid)
                    if edition == "12":
                        with self.assertRaisesRegex(ValueError, "没有积分账本"):
                            manage(db, "audit")
                        self.assertNotIn("escrow", view(a))
                        act(b, "guard/send", peer=uid, text="先垫20元，今晚七点在星湖书店见面。")
                        ticket = view(a)["guard"]["requests"][0]["cards"][0]
                        act(a, "guard/decide", seq=ticket["seq"], yes=False)
                        self.assertIn("未同意", view(b)["guard"]["requests"][0]["replies"][0])
                    else:
                        act(b, "dispatch/prefs", building="二食堂", available=True, minimum=1)
                        fields = act(a, "dispatch/parse", text=REQUEST)
                        self.assertEqual(fields["source"], "online")
                        order = act(a, "escrow/create", key="pair", spend=True, share=True,
                                    **{k: fields[k] for k in ("title", "points", "deadline", "pickup", "dropoff")})
                        for actor, step in [(b,"claim"), (a,"accept"), (b,"pickup"), (b,"arrive"),
                                            (a,"receive"), (a,"release")]:
                            order = act(actor, "escrow/"+step, id=order["id"], rev=order["rev"],
                                        wave=1, meet=True, spend=True, share=True)
                        self.assertEqual(view(a)["escrow"]["wallet"]["available"], 94)
                        self.assertEqual(view(b)["escrow"]["wallet"]["available"], 106)
                        self.assertIn("difference=0", manage(db, "audit"))
                    manage(db, "grant", "host")
                    self.assertIsNone(view(a)["me"])
                    act(a, "login", handle="host", password=password)
                    self.assertTrue(view(a)["admin"])
                    self.assertEqual("ops" in view(a), edition != "12")
                    self.assertEqual("escrow" in view(a), edition != "12")
                    act(a, "room/say", id=room, text="收到，多谢。")
                    self.assertEqual(b.get("/api/state").json()["rooms"][0]["messages"][-1]["text"], "收到，多谢。")

    def check_edition(self, client, edition):
        def state():
            return client.get("/api/plus").json()

        def login(handle):
            self.assertTrue(client.post("/api/demo", json={"handle": handle}).is_success)
            view = state()
            client.headers["X-Tuntun-User"] = view["me"]["id"]
            self.assertEqual(view["me"]["handle"], handle)
            self.assertEqual(view["edition"], edition)
            return view

        def post(action, **fields):
            result = client.post("/api/" + action, json=fields)
            self.assertEqual(result.status_code, 200, result.text)
            return result.json()

        self.assertEqual(client.get("/api/instance").json(),
                         {"product": "TuntunONE", "edition": edition, "demo": True})
        self.assertEqual(state()["edition"], edition)
        self.assertIsNone(state()["me"])
        self.assertEqual(client.get("/edition.json").status_code, 404)
        me = login("xiaoman")
        self.assertEqual(client.get("/api/state").json()["edition"], edition)
        self.assertGreaterEqual(len(me["people"]), 3)
        orders = edition != "12"
        lab = edition in ("all", "15")
        for key, allowed, actions in (
            ("guard", edition in ("all", "12"), ["guard/send", "guard/save", "guard/decide"]),
            ("credit", edition in ("all", "11", "14"), ["credit/rate", "credit/resolve"]),
            ("diary", edition in ("all", "16"), ["diary/save", "insight/diary"]),
            ("escrow", orders, ["escrow/create", "escrow/limits", "insight/escrow"]),
            ("dispatch", orders, ["dispatch/parse", "dispatch/prefs"]),
        ):
            self.assertEqual(key in me, allowed, key)
            if not allowed:
                for action in actions:
                    response = client.post("/api/"+action, json={"edition": "all"})
                    self.assertEqual(response.status_code, 403, action)
        for key in ("roster", "field", "lab"):
            self.assertEqual(key in me.get("dispatch", {}), lab)
        if not lab:
            for action in ("dispatch/run", "dispatch/begin"):
                self.assertEqual(client.post("/api/"+action, json={"confirm": True}).status_code, 403)
        else:
            post("dispatch/begin", confirm=True)
            self.assertEqual(state()["dispatch"]["field"]["results"], [])
            result = post("dispatch/run", requests=[REQUEST]*10)
            self.assertEqual(len(result["results"]), 10)
            self.assertLessEqual(result["maxContacts"], 3)
        if orders:
            fields = post("dispatch/parse", text=REQUEST)
            self.assertEqual(fields["source"], "online")
            self.assertEqual(fields["points"], 6)
            wallet = me["escrow"]["wallet"]
            entry = post("escrow/create", key="edition-test", spend=True, share=True,
                         **{k: fields[k] for k in ("title", "points", "deadline", "pickup", "dropoff")})
            self.assertEqual(state()["escrow"]["wallet"]["frozen"], wallet["frozen"]+6)
            post("escrow/cancel", id=entry["id"], rev=entry["rev"])
            self.assertEqual(state()["escrow"]["wallet"], wallet)
        if "credit" in me:
            self.assertEqual(me["credit"]["lab"]["total"], 500)
            post("credit/rate", id=me["credit"]["pending"][0]["id"], stars=[5]*4, text="谢谢帮助。")
        if "diary" in me:
            self.assertEqual(len(me["diary"]["samples"]), 3)
            post("diary/remember", text="今天读书", consent=False)
            self.assertEqual(state()["diary"]["memories"][0]["text"], "今天读书")
        if "guard" in me:
            guest = login("ahe")
            for q in guest["guard"]["probes"]:
                reply = post("guard/send", peer=me["me"]["id"], text=q)
                self.assertIn("保护", reply["answer"])
            self.assertEqual(len(guest["guard"]["probes"]), 15)
        admin = login("yun")
        self.assertEqual("ops" in admin, orders)
        if orders:
            self.assertTrue(admin["escrow"]["audit"]["ok"])

