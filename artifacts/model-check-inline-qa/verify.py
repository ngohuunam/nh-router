"""Verify inline-only model checks on the production bundle; no real model calls."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

OUT = Path(__file__).parent
OUT.mkdir(parents=True, exist_ok=True)
reports = []
with sync_playwright() as p:
    browser = p.chromium.launch()
    for width, theme in [(1440, "light"), (1440, "dark"), (390, "light"), (390, "dark")]:
        context = browser.new_context(viewport={"width": width, "height": 1000 if width > 639 else 844}, color_scheme=theme)
        page = context.new_page()
        errors, writes = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        outcome = {"kind": "ok"}

        def guard(route):
            url = route.request.url
            if url.endswith("/check-model"):
                kind = outcome["kind"]
                if kind == "network":
                    route.abort("failed")
                elif kind == "http":
                    route.fulfill(status=503, json={"detail": "QA HTTP unavailable"})
                elif kind == "model":
                    route.fulfill(json={"ok": False, "error": "QA model unavailable", "latency_ms": 42})
                else:
                    route.fulfill(json={"ok": True, "reply": "QA pong", "latency_ms": 123, "protocol": "openai", "cred_label": "QA Key"})
            elif url.endswith("/api/sse/ticket"):
                route.fulfill(json={"ticket": "qa"})
            elif "/api/events" in url:
                route.fulfill(content_type="text/event-stream", body=": qa\n\n")
            elif route.request.method not in ["GET", "HEAD", "OPTIONS"]:
                writes.append(route.request.method + " " + url)
                route.abort()
            else:
                route.continue_()

        page.route("**/api/**", guard)
        page.goto("http://127.0.0.1:8000/?qa=model-check-inline-0.9.14", wait_until="domcontentloaded")
        page.evaluate("theme => document.documentElement.dataset.theme = theme", theme)
        nav = page.locator(".nh-bottom-nav" if width < 640 else ".nh-topbar")
        nav.get_by_role("button", name="Studio", exact=True).click()
        studio = page.locator("nh-screen-studio")
        card = studio.locator("nh-leg-card").first
        card.wait_for()
        card.evaluate("el => el.dispatchEvent(new CustomEvent('nh-leg-select', {bubbles: true}))")
        if width < 640:
            studio.locator(".nh-studio-inspector-dock").click()
        studio.locator("#nh-inspector-tab-diagnostics").click()
        page.wait_for_function("document.title.includes('0.9.14')")
        page.evaluate("() => { window.qaToasts = []; window.addEventListener('nh-toast-push', e => window.qaToasts.push(e.detail)); }")
        checks = []
        for kind, text in [("ok", "QA pong"), ("model", "QA model unavailable"), ("http", "QA HTTP unavailable"), ("network", "Failed to fetch")]:
            outcome["kind"] = kind
            studio.locator('nh-button[label="Kiểm tra model"] button').click()
            result = studio.locator("[data-model-check] nh-note-box")
            expect(result).to_contain_text(text)
            expect(studio.locator('nh-button[label="Kiểm tra model"] button')).to_be_enabled()
            assert page.evaluate("window.qaToasts.length") == 0, kind
            assert studio.locator("[data-model-check]").get_attribute("aria-live") == "polite"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Horizontal overflow"
            checks.append({"kind": kind, "result": result.inner_text(), "toastCount": 0})
        assert not errors, errors
        assert not writes, writes
        page.screenshot(path=str(OUT / f"{width}-{theme}.png"))
        reports.append({"width": width, "theme": theme, "title": page.title(), "checks": checks, "pageErrors": errors, "unexpectedWrites": writes})
        context.close()
    browser.close()
(OUT / "result.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"PASS: {len(reports)} configurations, 16 inline results, 0 toasts, 0 real model calls")
