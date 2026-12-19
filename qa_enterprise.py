"""Admin portal, user portal, shared data and separate login slots in one browser.

python -B -X utf8 qa_enterprise.py [--preview <temporary-directory>]
Only a temporary database and an injected transport are used.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from playwright.sync_api import expect, sync_playwright

from editions import EDITION
from qa_edition import DESKTOP, PHONE, check_width, launch
from qa_plus import QA_KEY, mock_deepseek, site

OPS = {"X-Tuntun-Surface": "enterprise"}
NOTICE = dict(title="图书馆服务台", content="借阅凭条请在一楼服务台领取。")


def exercise(browser, origin, transport, out):
    errors = []
    with browser.new_context(viewport=DESKTOP, locale="zh-CN", timezone_id="Asia/Shanghai") as ctx:
        ctx.set_default_timeout(9000)
        ctx.on("page", lambda p: p.on("pageerror", lambda exc: errors.append(str(exc))))
        def same_site(route):
            if route.request.url.startswith(origin + "/"):
                route.continue_()
            else:
                errors.append("unexpected off-site request")
                route.abort()
        ctx.route("**/*", same_site)
        user, admin = ctx.new_page(), ctx.new_page()
        admin.on("dialog", lambda d: d.accept())

        def get(ops=False):
            res = ctx.request.get(origin + "/api/plus", headers=OPS if ops else {})
            assert res.ok and QA_KEY not in res.text()
            return res.json()

        def snap(label):
            check_width(admin)
            assert not errors, errors
            if out:
                admin.mouse.move(0, 0)
                admin.screenshot(path=out / f"enterprise-{EDITION}-{label}.png",
                                 animations="disabled", style="#tt-toast{display:none!important}")

        def tab(part, selector):
            admin.locator(f'#enterprise nav a[href="#ops{part}"]').click()
            admin.locator(selector).first.wait_for()
            check_width(admin)

        def ask(expected):
            with user.expect_response("**/api/pilot/ask") as reply:
                user.fill("#pilot-input", "你好")
                user.click("#pilot-send")
            assert reply.value.ok and reply.value.json()["source"] == "online"
            expect(user.locator("#pilot-input")).to_have_value("")
            data = json.loads(transport.call_args.args[1])
            assert data["kind"] == "chat"
            assert (NOTICE["content"] in data.get("knowledge", "")) == expected

        user.goto(origin + "/#home")
        if EDITION in ("all", "11"):
            user.locator('.tt-top [data-pilot=open]:visible, #pilot-launch:visible').click()
        user.locator("#pilot-input").wait_for()
        owner = get()
        assert not owner["admin"] and "enterprise" not in owner and owner["me"]["handle"] == "xiaoman"
        assert get(True)["me"] is None
        admin.goto(origin + "/enterprise#ops")
        admin.locator("#enterprise .en-user").wait_for()
        operator = get(True)
        assert operator["admin"] and operator["me"]["handle"] == "yun"
        assert operator["edition"] == EDITION and operator["enterprise"]["model"]["enabled"]
        assert get()["me"]["id"] == owner["me"]["id"]
        assert "enterprise" not in get()
        denied = ctx.request.post(origin + "/api/enterprise/publish", data=NOTICE,
                                  headers={"X-Tuntun-User": owner["me"]["id"]})
        assert denied.status == 403 and not get(True)["enterprise"]["knowledge"]
        snap("desktop")

        detail = None
        if "escrow" in operator:
            sample = operator["escrow"]["orders"][0]
            active = [o for o in operator["escrow"]["orders"] if o["closed"] is None]
            dispute = next(o for o in active if o["status"] == "disputed")
            cases = [q for q in operator.get("credit", {}).get("queue", []) if not q["result"]]
            expect(admin.locator(".en-entry")).to_have_count(len(active) + len(cases))
            expect(admin.locator("#en-focus")).to_contain_text(dispute["id"])
            expect(admin.locator("#en-focus .en-primary")).to_have_attribute("href", "#escrow/" + dispute["id"])
            admin.locator("[data-en-group=dispute]").click()
            admin.fill("#en-term", "没有这笔单")
            expect(admin.locator(".en-entry")).to_have_count(0)
            admin.fill("#en-term", dispute["id"])
            expect(admin.locator(".en-entry")).to_have_count(1)
            admin.fill("#en-term", "")
            if cases:
                admin.locator("[data-en-group=review]").click()
                expect(admin.locator(".en-entry")).to_have_count(len(cases))
                expect(admin.locator("#en-focus .en-primary")).to_have_attribute("href", "#credit/admin")
            admin.locator("[data-en-group=all]").click()
            admin.locator("[data-en-sort]").click()
            expect(admin.locator("[data-en-sort]")).to_have_attribute("aria-pressed", "true")
            admin.locator("[data-en-sort]").click()
            tab("/summary", ".en-trend")
            tab("/orders", "#en-query")
            admin.select_option("#en-status", sample["status"])
            admin.fill("#en-query", "未匹配的文本示例")
            expect(admin.locator(".en-order")).to_have_count(0)
            admin.fill("#en-query", sample["id"])
            expect(admin.locator(".en-order")).to_have_count(1)
            detail = "#ops/orders/" + sample["id"]
            admin.locator(f'.en-order a[href="{detail}"]').click()
            expect(admin.locator(".en-detail")).to_contain_text(sample["id"])
            expect(admin.locator(".en-events li")).to_have_count(len(sample["events"]))
            expect(admin.locator(".en-offer")).to_have_count(len(operator["enterprise"]["invites"].get(sample["id"], [])))
            snap("detail")
        else:
            expect(admin.locator('nav a[href="#ops/orders"]')).to_have_count(0)
        if "privacy" in operator["enterprise"]:
            tab("/privacy", ".en-kind")
            assert "雾鲸广场北门" not in admin.locator("#enterprise").inner_text()

        tab("/models", "[data-en-test]")
        with admin.expect_response("**/api/pilot/test") as probe:
            admin.click("[data-en-test]")
        assert probe.value.ok
        expect(admin.locator("#en-result")).to_contain_text("连接成功")
        assert get(True)["enterprise"]["model"]["success"] == 1
        assert transport.call_count == 1
        tab("/knowledge", "#en-publish")
        for name, value in NOTICE.items():
            admin.fill(f"#en-publish [name={name}]", value)
        with admin.expect_response("**/api/enterprise/publish") as write:
            admin.click("#en-publish [type=submit]")
        assert write.value.ok
        expect(admin.locator(".en-kb article")).to_contain_text(NOTICE["content"])
        snap("knowledge")
        ask(True)
        with admin.expect_response("**/api/enterprise/withdraw") as revoked:
            admin.click("[data-en-withdraw]")
        assert revoked.value.ok
        expect(admin.locator(".en-kb article")).to_have_count(0)
        expect(admin.locator(".en-audit")).to_have_count(2)
        ask(False)
        assert not get(True)["enterprise"]["knowledge"]

        for width in [PHONE["width"], 320]:
            admin.set_viewport_size(dict(width=width, height=PHONE["height"]))
            tab("", ".en-metrics")
            assert admin.locator("#enterprise nav").evaluate("n => n.scrollWidth <= n.clientWidth + 1")
            if width == PHONE["width"]:
                snap("mobile")
            if detail:
                expect(admin.locator("#en-focus")).to_be_hidden()
                admin.locator(".en-entry").first.click()
                expect(admin.locator("#en-focus")).to_be_visible()
                expect(admin.locator(".en-list")).to_be_hidden()
                expect(admin.locator("#en-focus")).to_contain_text(dispute["id"])
                check_width(admin)
                if width == PHONE["width"]:
                    snap("mobile-focus")
                admin.locator(".en-sheet .en-back").click()
                expect(admin.locator(".en-list")).to_be_visible()
                tab("/orders", "#en-query")
                admin.locator(f'.en-order a[href="{detail}"]').click()
                admin.locator(".en-detail").wait_for()
                check_width(admin)
            if "privacy" in operator["enterprise"]:
                tab("/privacy", ".en-kind")
            tab("/knowledge", "#en-publish")
            tab("/models", "[data-en-test]")
        admin.click(".en-return")
        admin.wait_for_url(origin + "/#home")
        admin.locator(".tt-user").wait_for()
        assert get()["me"]["id"] == owner["me"]["id"] and "enterprise" not in get()
        assert get(True)["me"]["id"] == operator["me"]["id"]
        assert not errors and transport.call_count == 3, errors
        print(f"PASS edition={EDITION} dual-session admin-only models knowledge publish/withdraw "
              f"order={bool(detail)} mobile=390,320 page_errors=0", flush=True)


def run(out=None):
    if out:
        out.mkdir(exist_ok=True, parents=True)
    mock = Mock(side_effect=mock_deepseek)
    with TemporaryDirectory() as tmp, sync_playwright() as pw, site(tmp, transport=mock) as origin:
        browser = launch(pw, "auto")
        try:
            exercise(browser, origin, mock, out)
        finally:
            browser.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preview", type=Path)
    run(p.parse_args().preview)
