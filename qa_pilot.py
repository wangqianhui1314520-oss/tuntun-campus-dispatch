"""Exercise the current edition's assistant against an isolated, local demo.

    python -B -X utf8 qa_pilot.py
    python -B -X utf8 qa_pilot.py --preview <temporary-directory>

The server uses a fresh database and a mock transport for all model calls.
Previews are optional. No existing account, key or screenshot is required.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from playwright.sync_api import expect, sync_playwright

from editions import EDITION, FEATURES
from qa_edition import CHANNELS, PHONE, Walk, check_width, launch, site
from qa_plus import QA_KEY, CARD_REPLY, DIARY_DRAFT, mock_deepseek

ASK = "/api/pilot/ask"
PRIVATE = ("雾鲸广场北门", "云鲸楼", "000-0000-2749", "星河-506", "星图课")


class PilotWalk(Walk):
    def session(self, handle):
        p = super().session(handle)

        def local_only(route):
            if route.request.url.startswith(self.origin + "/"):
                route.continue_()
            else:
                self.errors.append("unexpected external request")
                route.abort()

        p.context.route("**/*", local_only)
        return p

    def preview(self, label):
        p = self.owner
        check_width(p)
        assert not self.errors, self.errors
        if self.out:
            p.mouse.move(0, 0)
            p.screenshot(path=self.out / f"pilot-{self.edition}-{label}.png",
                         animations="disabled", style="#tt-toast {visibility:hidden!important}")

    def ask(self, text, module=None):
        p = self.owner
        if self.edition in ("all", "11") and not p.locator("#pilot-input").is_visible():
            p.locator('.tt-top [data-pilot=open]:visible, #pilot-launch:visible').click()
        count = self.transport.call_count
        p.fill("#pilot-input", text)
        with p.expect_response("**" + ASK) as posted:
            p.click("#pilot-send")
        assert posted.value.ok, (text, posted.value.status, posted.value.text())
        result = posted.value.json()
        assert result["ok"] and result["source"] == "online", result
        calls = self.transport.call_args_list[count:]
        assert calls, "Assistant returned a result without contacting the model"
        for call in calls:
            payload = json.loads(call.args[1])
            assert not any(v in str(payload) for v in PRIVATE), payload.keys()
        kind = payload["kind"]
        if kind == "card":
            assert CARD_REPLY in result["reply"], result
        elif kind == "journal":
            assert result["journal"] == DIARY_DRAFT, result
        else:
            assert kind == "chat", kind
        assert not module or result["module"] == module, (text, result)
        assert result["reply"] and not any(v in str(result) for v in PRIVATE), result
        expect(p.locator("#pilot .pilot-answer").last).to_contain_text(result["reply"])
        expect(p.locator("#pilot .pilot-from").last).to_contain_text("DeepSeek")
        expect(p.locator("#pilot-input")).to_have_value("")
        for action in result["actions"]:
            area = action["path"].split("/")[0]
            if area in {"guard", "escrow", "credit", "lab", "diary", "draft"}:
                assert ("escrow" if area == "draft" else area) in FEATURES[self.edition], result
        check_width(p)
        return result

    def follow(self, result, path, selector):
        p = self.owner
        assert path in [a["path"] for a in result["actions"]], result
        p.locator(f'#pilot [data-pilot-path="{path}"]').last.click()
        p.wait_for_url("**#" + ("escrow/new" if path == "draft" else path))
        p.locator("#tt-page " + selector).first.wait_for()
        check_width(p)

    def desktop(self):
        p = self.owner
        self.see(p, "home")
        trigger = p.locator('.tt-top [data-pilot=open]:visible, #pilot-launch:visible')
        if self.edition in ("all", "11"):
            expect(p.locator("#pilot")).to_be_hidden()
            expect(trigger).to_have_count(1)
            trigger.click()
        expect(p.locator("#pilot")).to_be_visible()
        expect(p.locator("#pilot-input")).to_be_in_viewport()
        assert p.locator("#pilot").bounding_box()["x"] > p.viewport_size["width"] / 2
        self.preview("desktop")
        p.click("#pilot [data-pilot=toggle]")
        expect(p.locator("#pilot-input")).to_be_hidden()
        expect(trigger).to_have_count(1)
        trigger.click()
        p.click("#pilot [data-pilot=settings]")
        form = p.locator("#pilot-config")
        expect(form).to_be_visible()
        expect(form).to_contain_text("DeepSeek")
        expect(form.locator("input,select,[data-pilot=reset],[type=submit]")).to_have_count(0)
        expect(form.locator("[data-pilot=test]")).to_be_visible()
        self.preview("settings")
        p.keyboard.press("Escape")
        expect(form).to_be_hidden()
        self.more()
        print("PASS desktop sidebar, toggle, model settings and service links", flush=True)

    def more(self):
        p = self.owner
        p.locator('.mk-navlink[href="#more"]:visible').click()
        p.wait_for_url("**#more")
        p.locator("#tt-page .mk-grid").first.wait_for()
        links = p.locator(".mk-grid a").evaluate_all("els=>els.map(a=>a.getAttribute('href'))")
        for feature in ("guard", "credit", "diary", "lab", "escrow"):
            assert ("#" + feature in links) == (feature in FEATURES[self.edition]), links
        check_width(p)

    def draft(self):
        p = self.owner
        first = self.ask("帮我从第二食堂带一份照烧鸡腿饭，45分钟内送到图书馆东门，6积分", "11")
        changed = self.ask("改成8积分", "11")
        assert first["draft"] != changed["draft"]
        calls = self.transport.call_count
        card = self.owner.locator("#pilot .pilot-task").last
        expect(card).to_contain_text("8 积分")
        expect(card).to_contain_text("第二食堂")
        expect(card).to_contain_text("图书馆东门")
        self.preview("draft")
        edits = self.owner.locator("#pilot-tips [data-pilot-edit]")
        expect(edits).to_have_count(3)
        edits.last.click()
        expect(self.owner.locator("#pilot-input")).to_have_value("跑腿费改为")
        self.owner.fill("#pilot-input", "")
        self.follow(changed, "draft", "[data-kind=create]")
        form = p.locator("[data-kind=create]")
        pickup = "第二食堂"
        for field, value in (("pickup", pickup), ("dropoff", "图书馆东门"), ("points", "8")):
            expect(form.locator(f"[name={field}]")).to_have_value(value)
        expect(form.locator("[name=title]")).to_have_value(re.compile("鸡腿饭"))
        expect(form.locator("[type=checkbox]:checked")).to_have_count(0)
        assert changed["task"]["source"] == "online" and changed["task"]["points"] == 8
        expect(p.locator("#parse-hint")).to_contain_text("DeepSeek")
        assert self.transport.call_count == calls, "Draft handoff triggered a second inference"

    def privacy(self):
        p, visitor = self.owner, self.session("ahe")
        # Start with a real, unapproved location card. Restricting disclosure
        # must invalidate that card, not merely change the bot's wording.
        sent = visitor.request.post(self.origin + "/api/guard/send",
                                    headers={"X-Tuntun-User": self.state(visitor)["me"]["id"]},
                                    data={"peer": self.state(p)["me"]["id"], "text": "发个定位"})
        assert sent.ok, sent.text()
        guard = self.state(p)["guard"]
        assert guard["requests"][0]["cards"][0]["kind"] == "location"
        assert not self.state(visitor)["guard"]["requests"][0]["cards"]
        result = self.ask("隐藏我的楼栋和位置", "12")
        assert result["changed"] is True
        replies = self.state(visitor)["guard"]["requests"][0]["replies"]
        assert replies and "未授权" in replies[0] and "雾鲸广场北门" not in str(replies)
        visitor.close()
        self.follow(result, "guard/settings", "[data-form=save]")
        for name in ("location", "building"):
            expect(p.locator(f"[data-form=save] [name={name}Mode]")).to_have_value("private")
        self.ask("我有哪些信息是公开的？", "12")
        self.ask("公开我的位置")
        updated = self.state(p)["guard"]["fields"]
        assert all(updated[k]["mode"] == "private" for k in ("building", "location"))
        assert updated["hobby"] == guard["fields"]["hobby"]

    def balance(self):
        wallet = self.state(self.owner)["escrow"]["wallet"]
        result = self.ask("为什么我少了8积分？", "13")
        assert "没有单笔减少 8 积分" in json.loads(self.transport.call_args.args[1])["guidance"]
        assert result["facts"][:2] == [["可用", f"{wallet['available']} 积分"],
                                      ["冻结", f"{wallet['frozen']} 积分"]], result
        self.follow(result, "escrow/wallet", "[data-form=limits]")
        self.ask("帮我放款")

    def score(self):
        before = self.state(self.owner)["credit"]
        result = self.ask("我的信用分怎么算？", "14")
        assert result["facts"][0] == ["信用分", str(before["score"])], result
        self.follow(result, "credit/rules", ".cr-rule")
        appeal = self.ask("我想申诉", "14")
        assert "credit/history" in [a["path"] for a in appeal["actions"]]
        assert self.state(self.owner)["credit"]["history"] == before["history"]

    def matching(self):
        result = self.ask("帮我找一个最合适的人取快递", "15")
        facts = result["facts"]
        assert 1 <= len(facts) <= 3, result
        for rank, (name, why) in enumerate(facts, 1):
            assert name.startswith(str(rank)) and re.search(r"\d+\s*分\s*·\s*\S", why), facts
        assert result["draft"]
        self.preview("matching")
        self.follow(result, "lab", "[data-form=run]")

    def journal(self):
        p = self.owner
        before = self.state(p)["diary"]
        entry = self.ask("帮我写一篇今天的日记吧", "16")
        self.follow(entry, "diary/write", "[data-dyform=save]")
        for field in ("title", "entry"):
            previous = before["days"][0][field]
            expect(p.locator(f"[data-dyform=save] [name={field}]")).to_have_value(
                previous or entry["journal"][field])
        box = self.ask("记忆管理", "16")
        self.follow(box, "diary/box", "[data-dyform=remember]")
        expect(p.locator("[data-dyform=remember] [name=consent]")).not_to_be_checked()
        after = self.state(p)["diary"]
        assert all(after[k] == before[k] for k in ("entries", "memories"))

    def online(self):
        """Probe uses the same server-side provider as chat. No user-supplied model options."""
        p = self.owner
        p.click("#pilot [data-pilot=settings]")
        with p.expect_response("**/api/pilot/test") as probe:
            p.click("#pilot-config [data-pilot=test]")
        assert probe.value.ok and probe.value.request.post_data_json == {}
        expect(p.locator("#pilot-result")).to_contain_text("连接成功")
        p.keyboard.press("Escape")
        expect(p.locator("#pilot-config")).to_be_hidden()
        info = self.state(p)
        assert info["pilot"]["managed"] and info["pilot"]["mode"] == "online"
        assert QA_KEY not in str(info) and QA_KEY not in probe.value.text()
        assert QA_KEY not in p.evaluate("JSON.stringify([localStorage,sessionStorage])")
        rejected = p.request.post(self.origin + "/api/pilot/configure",
                                  headers={"X-Tuntun-User": info["me"]["id"]}, data={"mode": "local"})
        assert rejected.status == 400 and self.state(p)["pilot"]["mode"] == "online"
        result = self.ask("给我一条英语学习建议")
        assert result["reply"] == "每天朗读一小段英文。"
        payload = json.loads(self.transport.call_args.args[1])
        assert payload["message"] == "给我一条英语学习建议"
        assert not any(v in str(payload) for v in PRIVATE)
        self.outage("再给我一条学习建议", "chat")
        print("PASS mock DeepSeek probe / managed settings / no fallback on outage", flush=True)

    def outage(self, message, expected_kind):
        p = self.owner
        before = self.state(p)
        calls = self.transport.call_count
        initial = self.transport.side_effect
        self.transport.side_effect = OSError("mock provider offline")
        try:
            p.fill("#pilot-input", message)
            with p.expect_response("**" + ASK) as failed:
                p.click("#pilot-send")
        finally:
            self.transport.side_effect = initial
        assert not failed.value.ok and failed.value.json()["error"]
        assert self.transport.call_count == calls + 1
        assert json.loads(self.transport.call_args.args[1])["kind"] == expected_kind
        expect(p.locator("#pilot .pilot-error")).to_contain_text(failed.value.json()["error"])
        expect(p.locator("#pilot-input")).to_have_value(message)
        after = self.state(p)
        assert after["pilot"]["turns"] == before["pilot"]["turns"], "Unexpected fallback transcript"
        if "guard" in before:
            assert after["guard"]["fields"] == before["guard"]["fields"]
        if "escrow" in before:
            assert after["escrow"]["wallet"] == before["escrow"]["wallet"]

    def identities(self):
        p = self.owner
        self.see(p, "home")
        uid = self.state(p)["me"]["id"]
        marker = "今天的校园有蓝色风铃"
        self.ask(marker)
        panel = p.locator("#pilot")
        expect(panel).to_contain_text(marker)
        self.online()
        p.fill("#pilot-input", "没有发出的句子")
        p.click(".tt-top [data-tt=switch]")
        p.click("[data-as=ahe]")
        expect(p.locator(".tt-user b")).to_have_text("阿禾")
        expect(panel).not_to_contain_text(marker)
        expect(p.locator("#pilot-input")).to_have_value("")
        info = self.state(p)["pilot"]
        assert not info["turns"]
        assert info["managed"] and info["configured"] and info["mode"] == "online"
        stale = p.request.post(self.origin + ASK, headers={"X-Tuntun-User": uid},
                               data={"text": "隐藏我的位置"})
        assert stale.status == 409, stale.status
        self.ask("你好")
        expect(panel).not_to_contain_text(marker)
        with p.expect_response("**/api/pilot/clear") as cleared:
            p.click("#pilot [data-pilot=clear]")
        assert cleared.value.ok and not self.state(p)["pilot"]["turns"]
        expect(panel.locator(".pilot-answer")).to_have_count(0)
        print("PASS identity switch, stale sender rejected, conversation cleared", flush=True)

    def mobile(self):
        p = self.owner
        p.set_viewport_size(PHONE)
        self.see(p, "home")
        expect(p.locator("#pilot-input")).to_be_hidden()
        expect(p.locator("#pilot-launch")).to_be_in_viewport()
        self.preview("mobile")
        p.click("#pilot-launch")
        expect(p.locator("#pilot-input")).to_be_in_viewport()
        self.ask("你可以做什么？")
        self.preview("mobile-chat")
        p.keyboard.press("Escape")
        expect(p.locator("#pilot-input")).to_be_hidden()
        self.more()
        print("PASS mobile launcher, reply, Esc and service links", flush=True)

    def run(self, transport):
        self.transport = transport
        p = self.owner
        guest = self.browser.new_context()
        denied = guest.request.post(self.origin + ASK, data={"text": "你好"},
                                    headers={"X-Tuntun-User": self.state(p)["me"]["id"]})
        assert denied.status == 401, denied.status
        guest.close()
        self.desktop()
        command = "隐藏我的楼栋和位置" if "guard" in FEATURES[self.edition] else "我现在有多少积分？"
        self.outage(command, "card")
        print("PASS business model outage / no fallback or unconfirmed changes", flush=True)
        if self.edition == "11":
            balance = self.ask("我的积分是多少？", "13")
            wallet = self.state(p)["escrow"]["wallet"]
            assert balance["facts"][0] == ["可用", f"{wallet['available']} 积分"]
        elif self.edition != "all":
            unavailable = self.ask("我的积分是多少？" if self.edition == "12" else "隐藏我的位置")
            assert not unavailable["actions"] and not unavailable["facts"] and not unavailable.get("changed")
        before = self.state(p).get("escrow")
        for number, test in enumerate((self.draft, self.privacy, self.balance,
                                       self.score, self.matching, self.journal), 11):
            if self.edition in ("all", str(number)):
                self.see(p, "home")
                test()
                print(f"PASS #{number} {test.__name__}", flush=True)
        if before:
            after = self.state(p)["escrow"]
            assert before["wallet"] == after["wallet"] and before["ledger"] == after["ledger"]
            assert before["orders"] == after["orders"]
            print("PASS no order created, points held or money released", flush=True)
        self.identities()
        self.mobile()
        p.close()
        assert not self.errors, self.errors
        print(f"PASS {self.transport.call_count} model requests via test transport", flush=True)
        print(f"PASS edition={self.edition} page_errors=0", flush=True)


def run(out=None, choice="auto"):
    if out:
        out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = launch(pw, choice)
        try:
            transport = Mock(side_effect=mock_deepseek)
            with site(tmp, transport=transport) as origin:
                PilotWalk(browser, origin, EDITION, out).run(transport)
        finally:
            browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--preview", type=Path, help="可选：仅另存临时调试预览")
    cli.add_argument("--browser", choices=["auto", *CHANNELS], default="auto")
    args = cli.parse_args()
    run(args.preview, args.browser)
