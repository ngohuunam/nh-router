import json
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000/?qa=dir3-20261220"

def rects(locator):
    return locator.evaluate("el => { const r = el.getBoundingClientRect(); return {x:r.x,y:r.y,width:r.width,height:r.height}; }")

with sync_playwright() as p:
    browser = p.chromium.launch()
    reports = []
    for width, height, theme, mobile in [(1440, 1100, "light", False), (1440, 1100, "dark", False), (390, 844, "light", True), (390, 844, "dark", True)]:
        context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme, is_mobile=mobile, has_touch=mobile, locale="vi-VN")
        page = context.new_page()
        errors, console_errors, writes, http_errors = [], [], [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: http_errors.append(f"{r.status} {r.request.method} {r.url}") if r.status >= 400 else None)

        def guard(route):
            url = route.request.url
            if url.endswith("/api/sse/ticket"):
                route.fulfill(status=200, content_type="application/json", body='{"ticket":"qa-no-live-stream"}')
            elif "/api/events" in url:
                route.abort("failed")
            elif route.request.method not in ["GET", "HEAD", "OPTIONS"]:
                writes.append(route.request.method + " " + url)
                route.abort()
            else:
                route.continue_()

        page.route("**/api/**", guard)
        page.goto(BASE, wait_until="domcontentloaded")
        page.locator("nh-app").wait_for()
        page.evaluate("(theme) => { document.documentElement.dataset.theme = theme; }", theme)
        nav = page.get_by_role("button", name="Providers", exact=True)
        if nav.count():
            nav.click()
        page.locator("nh-screen-providers").wait_for()
        page.locator('nh-screen-providers nh-button[label="+ Leg"]').first.click()
        page.locator('#leg-dlg dialog[open]').wait_for()
        page.locator('nh-screen-providers nh-button[label="Sửa chi tiết từng lớp lỗi…"] button').click()
        editor = page.locator("nh-screen-providers nh-error-script-dialog")
        editor.locator("dialog[open]").wait_for()
        page.wait_for_function("document.querySelector('nh-screen-providers nh-error-script-dialog')._draftPreset === 'standard'")

        select = editor.locator(".nh-esd__library select")
        status = editor.locator(".nh-esd__library [role='status']")
        assert select.input_value() == "builtin:standard"
        select.select_option("builtin:fail_fast")
        page.wait_for_function("document.querySelector('nh-screen-providers nh-error-script-dialog')._draftPreset === 'fail_fast'")
        assert select.input_value() == "builtin:fail_fast"

        # Save a named snapshot; the native select must follow the new source and stay in sync.
        editor.get_by_label("Tên kịch bản riêng", exact=True).fill("QA riêng")
        editor.locator("[data-save-named]").click()
        page.wait_for_function("document.querySelector('nh-screen-providers nh-error-script-dialog')._source === 'saved:QA riêng'")
        assert select.input_value() == "saved:QA riêng", select.input_value()
        assert "Đã lưu kịch bản tên riêng" in status.inner_text()
        assert editor.locator(".nh-esd__library-state").inner_text() == "Đang dùng: QA riêng"
        assert not editor.locator("[data-delete-saved]").is_disabled()

        editor.locator("[data-set-default]").click()
        assert "Đã đặt mặc định cho leg mới" in status.inner_text()
        editor.locator("[data-save-named]").click()
        assert "đã tồn tại" in status.inner_text()
        assert editor.evaluate("(el) => el.open")

        # Editing a saved script is a draft; switching back or away requires explicit confirmation.
        auto = editor.locator(".nh-esd__autolock-toggle input")
        assert auto.is_checked()
        auto.evaluate("el => { el.checked = false; el.dispatchEvent(new Event('change', {bubbles:true})); }")
        page.wait_for_function("document.querySelector('nh-screen-providers nh-error-script-dialog')._source === 'draft'")
        assert select.input_value() == "draft"
        assert editor.locator("[data-delete-saved]").is_disabled()
        editor.locator("dialog").screenshot(path=str(OUT / f"{width}-{theme}-draft.png"))

        select.select_option("saved:QA riêng")
        confirm = editor.locator(".nh-esd__confirm-preset")
        confirm.wait_for()
        assert 'Chuyển sang kịch bản "QA riêng"' in confirm.inner_text()
        assert select.input_value() == "draft"
        confirm.locator('nh-button[label="Giữ lại"] button').click()
        page.wait_for_function("!document.querySelector('nh-screen-providers nh-error-script-dialog').querySelector('.nh-esd__confirm-preset')")
        assert select.input_value() == "draft"
        assert editor.evaluate("(el) => el._pendingSaved === null")

        select.select_option("saved:QA riêng")
        confirm.wait_for()
        confirm.locator('nh-button[label="Mở kịch bản"] button').click()
        page.wait_for_function("document.querySelector('nh-screen-providers nh-error-script-dialog')._source === 'saved:QA riêng'")
        assert select.input_value() == "saved:QA riêng"
        assert auto.is_checked()
        assert editor.locator(".nh-esd__confirm-preset").count() == 0
        assert status.inner_text() == "", "Lỗi lưu cũ không được dính sang kịch bản vừa mở"
        editor.locator("dialog").screenshot(path=str(OUT / f"{width}-{theme}-saved.png"))

        # Deletion is scoped to the library; cancel keeps it, confirm removes it and keeps the draft open.
        editor.locator("[data-delete-saved]").click()
        editor.locator("[data-delete-confirm]").wait_for()
        assert '"QA riêng"' in editor.locator("[data-delete-confirm]").inner_text()
        if width == 1440 and theme == "dark":
            editor.locator("dialog").screenshot(path=str(OUT / f"{width}-{theme}-delete-confirm.png"))
        editor.locator("[data-delete-confirm] button").filter(has_text="Giữ lại").click()
        page.wait_for_function("!document.querySelector('nh-screen-providers nh-error-script-dialog').querySelector('[data-delete-confirm]')")
        assert "saved:QA riêng" in select.locator("option").evaluate_all("els => els.map(e => e.value)")
        assert editor.evaluate("(el) => el._source === 'saved:QA riêng'")
        editor.locator("[data-delete-saved]").click()
        editor.locator("[data-confirm-delete]").click()
        page.wait_for_function("document.querySelector('nh-screen-providers nh-error-script-dialog')._source === 'draft'")
        assert "saved:QA riêng" not in select.locator("option").evaluate_all("els => els.map(e => e.value)")
        assert select.input_value() == "draft"
        assert 'Đã xóa kịch bản "QA riêng"' in status.inner_text()
        assert editor.evaluate("(el) => el.open")
        assert editor.evaluate("(el) => el._draftPreset === 'fail_fast'")
        assert editor.locator("[data-delete-saved]").is_disabled()
        assert editor.locator(".nh-esd__confirm-preset").count() == 0

        # Production layout and hit-target audit.
        layout = editor.locator("dialog").evaluate("el => ({scrollWidth:el.scrollWidth, clientWidth:el.clientWidth, scrollHeight:el.scrollHeight, clientHeight:el.clientHeight})")
        doc = page.evaluate("() => ({innerWidth: innerWidth, scrollWidth: document.documentElement.scrollWidth})")
        assert layout["scrollWidth"] <= layout["clientWidth"] + 1, layout
        assert doc["scrollWidth"] <= doc["innerWidth"] + 1, doc
        controls = editor.locator(".nh-esd__library button, .nh-esd__library input:not([type=checkbox]), .nh-esd__library select, .nh-esd__toolbar button, .nh-esd__row button, .nh-esd__custom button, .nh-esd__tester button").evaluate_all("els => els.filter(x => x.offsetParent !== null).map(x => { const r=x.getBoundingClientRect(); return {label:x.getAttribute('aria-label') || x.textContent.trim() || x.tagName, tag:x.tagName, width:r.width, height:r.height}; })")
        if mobile:
            violations = [x for x in controls if x["height"] < 43.5]
            assert not violations, violations
        main_display = editor.locator(".nh-esd__workspace").evaluate("el => getComputedStyle(el).display") if editor.locator(".nh-esd__workspace").count() else None
        # Keep only browser console errors that are not the expected pair of aborted QA writes.
        unexpected_console = [m for m in console_errors if "net::ERR_FAILED" not in m]
        assert not errors, errors
        assert not writes, writes
        report = {"width": width, "height": height, "theme": theme, "layout": layout, "document": doc, "mainDisplay": main_display, "controlCount": len(controls), "minTargetHeight": min([x["height"] for x in controls], default=None), "consoleErrors": unexpected_console, "httpErrors": http_errors, "writes": writes, "libraryAfterDelete": page.evaluate("localStorage.getItem('nh_error_script_library_v1')")}
        reports.append(report)
        print(json.dumps(report, ensure_ascii=False))
        context.close()
    browser.close()
    (OUT / "result.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
