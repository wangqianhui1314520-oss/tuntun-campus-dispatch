"""Exercise one local edition end to end with a fresh database and isolated browsers.

    python -B -X utf8 qa_edition.py --capture ../实拍

The demo-session API only selects fictional actors. All changes to orders, consent,
reviews, settings and journal entries go through the UI. No saved accounts are used.
Every edition uses the isolated QA transport from qa_plus, not a live DeepSeek account.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from struct import unpack
from tempfile import TemporaryDirectory

from playwright.sync_api import Error, expect, sync_playwright
from qa_plus import site
from qa_users import wait_until


DESKTOP = {"width": 1440, "height": 960}
PHONE = {"width": 390, "height": 844}
CHANNELS = {"chrome": "chrome", "edge": "msedge", "chromium": None}
BUTTON = "button:not([type]), button[type=submit]"
PNG = b"\x89PNG\r\n\x1a\n"


def submit(page, action, form):
    """Wait for both the command receipt and the subsequent UI readback."""
    with page.expect_response("**/api/plus") as updated:
        with page.expect_response("**/api/" + action) as posted:
            page.locator(form).locator(BUTTON).click()
        assert posted.value.ok, (action, posted.value.text())
    assert updated.value.ok, updated.value.text()
    state = updated.value.json()
    assert state.get("me"), "Session lost during command"
    result = posted.value.json()
    if action == "dispatch/parse":
        assert state["pilot"]["managed"] and result["source"] == "online"
        assert result["model"] == state["pilot"]["model"]
        expect(page.locator("#parse-hint[data-state=ready]")).to_contain_text("DeepSeek")
    return result


def consent(page, form, keys):
    boxes = page.locator(form + " input[type=checkbox][required]")
    assert {box.get_attribute("name") for box in boxes.all()} == set(keys), form
    for box in boxes.all():
        expect(box).not_to_be_checked()
        box.check()


def check_width(page):
    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    assert overflow <= 1, (page.url, page.viewport_size, overflow)


class Walk:
    def __init__(self, browser, origin, edition, out):
        self.browser, self.origin, self.edition, self.out = browser, origin, edition, out
        self.errors = []
        self.shots = set()
        self.visits = 0
        self.owner = self.session("xiaoman")

    def session(self, handle):
        p = self.browser.new_page(viewport=DESKTOP, locale="zh-CN",
                                  timezone_id="Asia/Shanghai", accept_downloads=True)
        p.set_default_timeout(12_000)
        p.on("pageerror", lambda e: self.errors.append((p.url, str(e))))
        p.on("dialog", lambda d: d.accept())
        res = p.request.post(self.origin + "/api/demo", data={"handle": handle})
        assert res.ok, res.text()
        assert self.state(p)["me"]["handle"] == handle
        return p

    def state(self, p):
        res = p.request.get(self.origin + "/api/plus")
        assert res.ok, res.text()
        data = res.json()
        assert data["demo"] and data["edition"] == self.edition
        return data

    def see(self, p, route):
        # Force a fresh read after actions performed in other browser contexts.
        self.visits += 1
        p.goto(f"{self.origin}/?visit={self.visits}#{route}")
        p.locator("#tt-page > *").first.wait_for()
        if route == "home" and self.edition in ("all", "11"):
            # Storefront sprites are CSS backgrounds. Wait before navigating away,
            # otherwise Chromium can reset in-flight image requests on Windows.
            p.wait_for_load_state("networkidle")
        assert p.url.partition("#")[2] == route, p.url
        if route.startswith("credit/lab/"):
            p.locator(".cr-example[open]").first.wait_for()
        if route.startswith("diary/story/sample"):
            p.locator("[data-dy=card]:enabled").wait_for()
        assert not self.errors, self.errors

    def snap(self, p, **editions):
        """Capture the complete page, suppressing only transient toast overlays."""
        n = editions.get("e" + self.edition)
        if not n:
            return
        assert n not in self.shots, n
        self.shots.add(n)
        p.mouse.move(0, 0)
        p.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        p.evaluate("document.fonts.ready")
        p.wait_for_function("Array.from(document.images).every(im=>im.complete)")
        assert not p.evaluate("Array.from(document.images).some(im=>!im.naturalWidth)")
        p.wait_for_timeout(180)
        check_width(p)
        assert not self.errors, self.errors
        if self.out:
            fn = self.out / f"{n:02}.png"
            p.screenshot(path=fn, animations="disabled", full_page=True,
                         style="#tt-toast {visibility:hidden!important}")
            raw = fn.read_bytes()
            w, h = unpack(">II", raw[16:24])
            assert raw.startswith(PNG) and w >= DESKTOP["width"] and h >= DESKTOP["height"]
            print(f"  {fn.name} {w}x{h} #{p.url.partition('#')[2]}", flush=True)

    def guard(self):
        a, b = self.owner, self.session("ahe")
        self.see(a, "guard/settings")
        self.snap(a, e12=1)
        self.see(b, "guard/probes")
        with b.expect_response("**/api/guard/probe_check") as audit:
            b.click("[data-one=audit-probes]")
        answers=audit.value.json()["checks"]
        assert len(answers)==15 and all(row["denied"] for row in answers)
        expect(b.locator(".mk-checks div")).to_have_count(15)
        b.click("[data-tt=close]")
        b.locator("[data-one=probe]").first.click()
        first = submit(b, "guard/send", "[data-form=send]")
        assert "保护" in first["answer"]
        b.locator(".one-answer").first.wait_for()
        self.snap(b, e12=2)
        b.click("[data-one=tri]")
        self.snap(b, e12=3)
        submit(b, "guard/send", "[data-form=send]")
        self.see(a, "guard")
        expect(a.locator("[data-one=yes]")).to_have_count(3)
        self.snap(a, e12=4)
        for remaining, decision in zip((2, 1, 0), ("no", "yes", "no")):
            with a.expect_response("**/api/guard/decide") as res:
                a.locator(f"[data-one={decision}]").first.click()
            assert res.value.ok, res.value.text()
            expect(a.locator("[data-one=yes]")).to_have_count(remaining)
        self.see(b, "guard")
        self.snap(b, e12=5)
        replies = self.state(b)["guard"]["requests"][0]["replies"]
        assert "见面" in replies[1] and all("未同意" in replies[i] for i in (0, 2))
        # Run all probes without changing the rate limit or counting throttling as refusal.
        self.see(b, "guard/probes")
        samples = self.state(b)["guard"]["probes"]
        assert len(set(samples)) == 15
        for idx in range(1, len(samples)):
            b.locator(f"[data-one=probe][data-index='{idx}']").click()
            expect(b.locator("textarea[name=text]")).to_have_value(samples[idx])
            res = submit(b, "guard/send", "[data-form=send]")
            assert res["answer"] == first["answer"]
            expect(b.locator("textarea[name=text]")).to_have_value("")
        denied = [r for r in self.state(b)["guard"]["requests"] if r["question"] in samples]
        assert len(denied) == 15 and all(
            not r["cards"] and not r["replies"] and r["answer"] == first["answer"]
            for r in denied
        )
        print("PASS 15 visitor probes denied / pay:no meet:yes location:no", flush=True)
        if self.edition == "12":
            self.guard_controls(a, b)

    def guard_controls(self, a, b):
        """Check filters independently from the 15 refusals; don't count blocked messages."""
        self.see(a, "guard/settings")
        a.fill("[data-form=save] [name=rate]", "1")
        a.fill("[data-form=save] [name=topics]", "样例禁词")
        submit(a, "guard/save", "[data-form=save]")
        previous = self.state(a)["guard"]["requests"]
        self.see(b, "guard")
        for text, code in (("样例 禁词", 400), ("你好", 429)):
            b.fill("[data-form=send] [name=text]", text)
            with b.expect_response("**/api/guard/send") as res:
                b.click("[data-form=send] [type=submit]")
            assert res.value.status == code, res.value.text()
            if code == 400:
                assert "敏感话题" in res.value.json()["error"]
            expect(b.locator("[data-form=send] [type=submit]")).to_be_enabled()
        assert self.state(a)["guard"]["requests"] == previous
        visitor = self.state(b)["me"]["id"]
        a.click(f'[data-one=block][data-uid="{visitor}"]')
        expect(a.locator(f'[data-one=unblock][data-uid="{visitor}"]')).to_be_visible()
        assert self.state(b)["guard"]["friends"] == []
        print("PASS blocked topic / rate limit / blocklist", flush=True)

    def matching(self):
        p = self.owner
        self.see(p, "lab/roster")
        self.snap(p, e15=1)
        self.see(p, "lab")
        p.click("[data-one=cases]")
        self.snap(p, e15=2)
        r = submit(p, "dispatch/run", "[data-form=run]")
        p.locator("[data-one=report]").wait_for()
        self.snap(p, e15=3)
        assert len(r["results"]) == 10
        waves = [w for q in r["results"] for w in q["rounds"]]
        assert all(0 < len(w) <= 3 and all(u["reason"] for u in w) for w in waves)
        assert max(map(len, waves), default=0) == r["maxContacts"]
        for wave in waves:
            for candidate in wave:
                assert len(candidate["parts"]) == 4
                assert sum(v*w for v,w in zip(candidate["parts"], (35,25,25,15)))/100 == candidate["score"]
        assert r["solved"] == sum(bool(q["accepted"]) for q in r["results"])
        assert r["avg"] == (len(waves) / 10 if r["solved"] == 10 else None)
        with p.expect_download() as dl:
            p.click("[data-one=report]")
        assert json.loads(dl.value.path().read_text(encoding="utf-8"))["results"] == r["results"]
        print(f"LAB ten simulations / solved={r['solved']} mean={r['avg']} "
              f"max={r['maxContacts']} / JSON verified", flush=True)
        self.see(p, "lab/live")
        p.click("[data-one=begin]")
        p.locator("[data-one=field]").wait_for()
        assert not self.state(p)["dispatch"]["field"]["results"]

    def storefront(self):
        p = self.owner
        start = self.state(p)["escrow"]
        p.click("[data-mk=spot]")
        place = p.locator('[data-mk=place][aria-pressed=false]').first
        first_stop = place.get_attribute("data-place")
        place.click()
        p.click("[data-mk=catalogue]")
        p.click('[data-mk=filter][data-cat="美食"]')
        p.select_option("#mk-sort", value="points")
        amounts = [int(re.search(r"\d+", c).group()) for c in p.locator(".mk-card .mk-cost").all_text_contents()]
        assert len(amounts) > 1 and amounts == sorted(amounts)
        p.fill("#mk-query", "鸡腿")
        expect(p.locator("[data-mk=choose]")).to_have_count(1)
        p.click("[data-mk=choose]")
        dest = p.locator("#mk-config [name=dest]")
        expect(dest).to_have_value(first_stop)
        next_stop = next(s for s in dest.locator("option").all_text_contents() if s != first_stop)
        dest.select_option(label=next_stop)
        p.click("#mk-config [data-mk=plus]")
        p.fill("#mk-config [name=note]", "请帮忙拿两双筷子")
        parsed = submit(p, "dispatch/parse", "#mk-config")
        assert not parsed["missing"] and "2" in parsed["title"]
        expect(p.locator("[data-kind=create] [name=dropoff]")).to_have_value(next_stop)
        expect(p.locator("[data-kind=create] [name=detail]")).to_have_value(
            re.compile(".*请帮忙拿两双筷子.*"))
        assert not p.locator("[data-kind=create] [type=checkbox]:checked").count()
        # A provider outage must not return a rule-generated success or overwrite manual edits.
        title = p.locator("[data-kind=create] [name=title]")
        title.fill("手动保留的需求")
        p.fill("[data-form=parse] [name=text]", "帮我带一份面包")
        with p.expect_response("**/api/dispatch/parse") as failed:
            p.click("[data-form=parse] [type=submit]")
        assert not failed.value.ok and failed.value.json()["error"]
        expect(p.locator("#parse-hint[data-state=error]")).to_contain_text("手动填写")
        expect(title).to_have_value("手动保留的需求")
        expect(p.locator("[data-form=parse] [type=submit]")).to_be_enabled()
        print("PASS mock DeepSeek parse / outage preserves editable draft", flush=True)
        current = self.state(p)["escrow"]
        assert start["wallet"] == current["wallet"]
        assert len(start["orders"]) == len(current["orders"])
        print("PASS storefront / filter, sort, search, quantity, destination, note / no hold", flush=True)

    def create(self, short=False):
        p = self.owner
        if self.edition in ("all", "11"):
            self.see(p, "home")
            p.fill("#mk-ask input", "帮我从第二食堂带一份照烧鸡腿饭，45分钟内送到3号楼大堂，跑腿费6积分")
            r = submit(p, "dispatch/parse", "#mk-ask")
        else:
            self.see(p, "escrow/new")
            p.click("[data-one=example]")
            r = submit(p, "dispatch/parse", "[data-form=parse]")
        assert r["points"] == 6 and not r["missing"], r
        form = "[data-kind=create]"
        expect(p.locator(form + " [name=title]")).to_have_value(r["title"])
        if short:
            p.check("[name=short]")
        consent(p, form, ["spend", "share"])
        if not short:
            self.snap(p, e11=1, eall=2)
        oid = submit(p, "escrow/create", form)["id"]
        p.wait_for_url("**#escrow/" + oid)
        p.locator(".es-detail").first.wait_for()
        return oid

    def order(self, oid):
        return next(o for o in self.state(self.owner)["escrow"]["orders"] if o["id"] == oid)

    def act(self, p, oid, action):
        self.see(p, "escrow/" + oid)
        p.click(f"[data-es={action}]")
        form = f"[data-kind={action}]"
        p.locator(form).wait_for()
        if action == "claim":
            p.fill(form + " [name=points]", "8")
            consent(p, form, ["meet", "share"])
            self.snap(p, e11=3)
        elif action == "accept":
            consent(p, form, ["meet", "share", "spend"])
            self.snap(p, e11=4, eall=3)
        elif action == "release":
            consent(p, form, ["spend"])
            self.snap(p, e13=2)
        elif action == "resolve":
            p.fill(form + " [name=paid]", "2")
            p.fill(form + " [name=note]", "核对双方记录后，按已确认的实际交接情况分配。")
            self.snap(p, e13=4)
        submit(p, "escrow/" + action, form)

    def complete_order(self):
        a = self.owner
        before = self.state(a)["escrow"]["wallet"]
        expiry = self.create(short=True) if self.edition == "13" else None
        oid = self.create()
        url = "escrow/" + oid
        o = self.order(oid)
        assert o["status"] == "open" and o["points"] == 6
        waiting = [u["handle"] for u in o["a2a"]["sends"] if u["state"] == "waiting"]
        assert 2 <= len(waiting) <= len(o["a2a"]["sends"]) <= 3
        b, c = (self.session(h) for h in waiting[:2])
        assert len({self.state(x)["me"]["id"] for x in (a,b,c)}) == 3
        assert all(any(row["id"] == oid for row in self.state(x)["escrow"]["orders"]) for x in (a,b,c))
        self.see(c, url)
        c.locator("[data-es=claim]").wait_for()
        self.see(a, url)
        self.snap(a, e11=2, e13=1, e15=4)
        self.act(b, oid, "claim")
        assert all(o["id"] != oid for o in self.state(c)["escrow"]["orders"])
        o = self.order(oid)
        assert o["points"] == 6 and o["a2a"]["proposal"]["points"] == 8
        assert not any(u["state"] == "waiting" for u in o["a2a"]["sends"])
        self.see(a, url)
        self.snap(a, e15=5)
        self.act(a, oid, "accept")
        assert self.order(oid)["points"] == 8
        if self.edition in ("all", "15"):
            field = self.state(a)["dispatch"]["field"]
            assert field["solved"] == 1 and field["avg"] is None
            assert [r["id"] for r in field["results"]] == [oid]
            assert all(x["count"] <= 3 for x in field["results"][0]["contacts"])
            print("PASS live cohort / 1 confirmed / incomplete mean withheld", flush=True)
        for actor, action, status in ((b, "pickup", "picked"), (b, "arrive", "arrived"),
                                      (a, "receive", "received"), (a, "release", "settled")):
            self.act(actor, oid, action)
            assert self.order(oid)["status"] == status
        self.see(a, url)
        # The fifth #11 frame is captured after the blind review is published.
        if self.edition in ("all", "11"):
            with a.expect_download() as dl:
                a.click("[data-one=json]")
            messages = json.loads(dl.value.path().read_text(encoding="utf-8"))
            assert messages == self.order(oid)["a2a"]["messages"]
        print("PASS three isolated sessions / 6 -> 8 / stopped invites / explicit payout", flush=True)
        if expiry:
            self.see(a, "escrow/wallet")
            limits = self.state(a)["escrow"]["limits"]
            assert (limits["single"], limits["daily"]) == (50, 100)
            a.fill("[data-form=limits] [name=single]", "35")
            a.fill("[data-form=limits] [name=daily]", "80")
            submit(a, "escrow/limits", "[data-form=limits]")
            limits = self.state(a)["escrow"]["limits"]
            assert (limits["single"], limits["daily"]) == (35, 80)
            print("PASS configurable caps / single 50 -> 35 / daily 100 -> 80", flush=True)
            wait_until(lambda: self.order(expiry)["status"] == "expired", timeout=24)
            self.see(a, "escrow/" + expiry)
            self.snap(a, e13=3)
            self.audit()
        wallet = self.state(a)["escrow"]["wallet"]
        assert wallet == dict(available=before["available"] - 8, frozen=before["frozen"]), wallet
        return oid, b

    def audit(self):
        z = self.session("yun")
        dispute = next(o for o in self.state(z)["escrow"]["orders"] if o["status"] == "disputed")
        self.act(z, dispute["id"], "resolve")
        self.see(z, "escrow/admin")
        self.snap(z, e13=5)
        audit = self.state(z)["escrow"]["audit"]
        assert audit["ok"] and audit["difference"] == 0
        with z.expect_download() as dl:
            z.click("[data-es=export]")
        assert dispute["id"] in dl.value.path().read_text(encoding="utf-8-sig")
        print("PASS 15s expiry / split mediation / audit difference=0 / CSV verified", flush=True)

    def credit(self, oid, helper):
        a = self.owner
        notes = ["交接很顺利，多谢啦。", "沟通清楚，安排合理。"]
        for i, p in enumerate((a, helper)):
            self.see(p, "credit/rate/" + oid)
            if i:
                assert notes[0] not in str(self.state(p))
            for n in range(4):
                p.locator(f'[name=star{n}][value="5"]').locator("..").click()
            p.fill("textarea[name=text]", notes[i])
            if not i:
                self.snap(p, e14=1, eall=4)
            receipt = submit(p, "credit/rate", "form[data-cr=rate]")
            assert bool(receipt["published"]) == bool(i)
        data = self.state(a)["credit"]
        assert notes[1] in str(data["history"])
        assert data["lab"]["total"] == 500
        assert all(data["lab"]["counts"][k] > 0 for k in ("pair", "burst", "ring"))
        for i, route in enumerate(("history", "log", "rules", "lab/ring"), 2):
            self.see(a, "credit/" + route)
            self.snap(a, e14=i)
            if route == "history":
                self.snap(a, e11=5)
        print("PASS blind mutual review / 500 simulations / 3 anomaly classes", flush=True)

    def diary_card(self, filename=None):
        p = self.owner
        with p.expect_download() as dl:
            p.click("[data-dy=card]:enabled")
        raw = dl.value.path().read_bytes()
        assert raw.startswith(PNG) and unpack(">II", raw[16:24]) == (1080, 1440)
        if filename and self.out:
            dst = self.out / filename
            dl.value.save_as(dst)
            assert dst.read_bytes() == raw
        return raw

    def diary(self, oid):
        a = self.owner
        self.see(a, "diary/pet")
        self.snap(a, e16=1)
        self.see(a, "diary/story")
        self.snap(a, e16=2)
        cards = set()
        for n, style in enumerate(("温柔", "元气", "理性"), 1):
            self.see(a, f"diary/story/sample-{n}")
            expect(a.locator(".dy-chapter")).to_contain_text(style + "型日记")
            if n == 2:
                self.snap(a, e16=3)
            dst = f"日记样例{n:02}-{style}型豚豚日记.png" if self.edition == "16" else None
            cards.add(self.diary_card(dst))
        assert len(cards) == 3
        self.see(a, "diary/story/" + oid)
        a.locator("[data-dy=story]").wait_for()
        self.snap(a, e16=4)
        with a.expect_response("**/api/diary/story") as res:
            a.click("[data-dy=story]")
        assert res.value.ok, res.value.text()
        a.wait_for_selector("[data-dy=card]:enabled")
        count = 9 if self.edition == "all" else 8
        expect(a.locator(".dy-track li")).to_have_count(count)
        self.snap(a, e16=5, eall=5)
        assert self.diary_card() not in cards
        print(f"PASS opt-in diary / {count} live events / 3 distinct 1080x1440 PNGs", flush=True)

    def run(self):
        p, edition = self.owner, self.edition
        self.see(p, "home")
        self.snap(p, eall=1)
        routes = ["home"]
        if edition in ("all", "11"):
            self.storefront()
        if edition in ("all", "12"):
            self.guard()
            routes += ["guard", "guard/settings", "guard/probes"]
        if edition in ("all", "15"):
            self.matching()
            routes += ["lab", "lab/roster"]
        if edition != "12":
            oid, helper = self.complete_order()
            routes += ["escrow", "escrow/new", "escrow/" + oid, "escrow/wallet"]
            if edition in ("all", "11", "14"):
                self.credit(oid, helper)
                routes += ["credit", "credit/lab/ring"]
            if edition in ("all", "16"):
                self.diary(oid)
                routes += ["diary/pet", "diary/story/" + oid]
        assert self.shots == {1, 2, 3, 4, 5}, self.shots
        p.set_viewport_size(PHONE)
        for route in routes:
            self.see(p, route)
            if route.startswith("diary/story/"):
                p.locator("[data-dy=card]:enabled").wait_for()
            check_width(p)
        assert not self.errors, self.errors
        print(f"PASS edition={edition} desktop=5 mobile={len(routes)} page_errors=0", flush=True)


def launch(pw, choice):
    """Prefer system browsers. Use the installed Playwright runtime when available."""
    candidates = CHANNELS if choice == "auto" else [choice]
    errors = []
    for key in candidates:
        try:
            return pw.chromium.launch(channel=CHANNELS[key])
        except Error as exc:
            errors.append(str(exc).splitlines()[0])
    # Python and the desktop app can have different Playwright browser revisions.
    # Look ONLY for the same packaged executable in the local Playwright cache.
    if "chromium" in candidates:
        preferred = Path(pw.chromium.executable_path)
        cache_version = next((d for d in preferred.parents if d.name.startswith("chromium-")), None)
        if cache_version:
            rel = preferred.relative_to(cache_version)
            for folder in sorted(cache_version.parent.glob("chromium-[0-9]*"), reverse=True):
                if folder.name.removeprefix("chromium-").isdigit() and (folder / rel).is_file():
                    print("Using installed Playwright: " + folder.name, flush=True)
                    return pw.chromium.launch(executable_path=str(folder / rel))
    raise RuntimeError(" / ".join(errors) + "\n请安装浏览器：python -m playwright install chromium")


def run(out=None, choice="auto"):
    edition = json.loads(Path(__file__).with_name("edition.json").read_text(encoding="utf-8-sig"))["id"]
    if out:
        out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = launch(pw, choice)
        try:
            with site(tmp) as origin:
                Walk(browser, origin, edition, out).run()
        finally:
            browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path, help="另存本题 01–05 实拍；16 另存三份分享图")
    cli.add_argument("--browser", choices=["auto", *CHANNELS], default="auto")
    args = cli.parse_args()
    run(args.capture, args.browser)

