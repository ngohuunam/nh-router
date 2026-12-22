"""QA production bundle: Routing Studio Inspector dock + drawer (0.9.13).

Only reads the live backend. Every API write is aborted and recorded; the SSE
endpoint is served a dummy ticket and aborted to keep the QA deterministic.
"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000/?qa=inspector-dock-0.9.13"
CONFIGS = [
    (390, 844, "light", True),
    (390, 844, "dark", True),
    (360, 800, "dark", True),
    (320, 640, "light", True),
    (1440, 1100, "light", False),
    (1440, 1100, "dark", False),
]


def rect(locator):
    box = locator.bounding_box()
    assert box, "Bounding box missing"
    return box


def style(locator, name):
    return locator.evaluate("(el, n) => getComputedStyle(el)[n]", name)


def main():
    reports = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, height, theme, mobile in CONFIGS:
            key = f"{width}-{theme}"
            context = browser.new_context(
                viewport={"width": width, "height": height}, color_scheme=theme,
                is_mobile=mobile, has_touch=mobile, locale="vi-VN",
            )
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
            nav_scope = page.locator(".nh-bottom-nav") if mobile and page.locator(".nh-bottom-nav").count() else page.locator(".nh-topbar")
            studio_nav = nav_scope.get_by_role("button", name="Studio", exact=True)
            if studio_nav.count() == 0:
                studio_nav = page.get_by_role("button", name="Studio", exact=True).first
            studio_nav.click()
            page.locator("nh-screen-studio nh-leg-card").first.wait_for()
            page.wait_for_function("() => { const s = document.querySelector('nh-screen-studio'); return s && s.shadowRoot === null && s.querySelectorAll('nh-leg-card').length > 0; }")
            studio = page.locator("nh-screen-studio")
            dock = studio.locator(".nh-studio-inspector-dock")
            panel = studio.locator("#nh-studio-inspector-panel")
            body = studio.locator(".nh-studio-inspector__body")
            quick_tpl = studio.locator("select[data-quick-template]")
            quick_leg = studio.locator("select[data-quick-leg]")
            page.wait_for_timeout(250)

            report = {"width": width, "height": height, "theme": theme, "mobile": mobile,
                      "bundleVersion": page.title(),
                      "badge": page.locator(".nh-version-badge").first.inner_text() if page.locator(".nh-version-badge").count() else ""}
            assert "0.9.13" in report["bundleVersion"], report["bundleVersion"]
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Horizontal overflow on load"
            assert panel.evaluate("el => el.shadowRoot === null")

            if mobile:
                bottom_nav = page.locator(".nh-bottom-nav")
                nav_box = rect(bottom_nav)
                assert dock.is_visible(), "Dock must always be visible on mobile"
                assert not panel.is_visible(), "Panel must be hidden behind the dock before opening"
                assert style(dock, "position") == "fixed"
                dock_box = rect(dock)
                assert dock_box["y"] + dock_box["height"] <= nav_box["y"] + 0.5, (dock_box, nav_box)
                assert dock_box["height"] >= 56
                assert abs((nav_box["y"] - (dock_box["y"] + dock_box["height"])) - 8) <= 1.5, "Dock must sit just above bottom nav"
                assert not quick_tpl.is_visible() and not quick_leg.is_visible()
                assert "Chưa chọn leg" in dock.inner_text()
                page.screenshot(path=str(OUT / f"{key}-mobile-closed.png"))

                # Open before selecting anything: the drawer is the entry point (quick leg picker).
                dock.click()
                page.wait_for_function("document.querySelector('nh-screen-studio #nh-studio-inspector-panel').classList.contains('is-open')")
                page.wait_for_timeout(280)
                assert panel.is_visible() and panel.get_attribute("role") == "dialog" and panel.get_attribute("aria-modal") == "true"
                assert page.evaluate("document.documentElement.style.overflow") == "hidden"
                assert page.evaluate("document.activeElement && document.activeElement.classList.contains('nh-studio-sheet-close')")
                panel_box = rect(panel)
                assert panel_box["y"] >= 0 and panel_box["y"] + panel_box["height"] <= nav_box["y"] + 0.5, (panel_box, nav_box)
                assert abs(panel_box["x"] - 8) <= 1 and abs((width - (panel_box["x"] + panel_box["width"])) - 8) <= 1
                assert panel_box["height"] <= height * 0.82 + 1.5, panel_box
                assert style(body, "overflowY") == "auto"
                assert quick_tpl.is_visible() and quick_leg.is_visible(), "Quick pickers must be visible atop the drawer"
                assert quick_leg.input_value() == "", "Empty selection must show placeholder"
                assert quick_leg.locator("option").first.inner_text().strip() == "Chọn leg…"
                assert rect(quick_leg).get("height", 0) >= 43.5 and rect(quick_tpl)["height"] >= 43.5
                assert float(style(quick_leg, "fontSize").replace("px", "")) >= 16
                # Pick a leg straight inside the drawer; it must not close.
                first_tpl = quick_tpl.input_value()
                option_values = quick_leg.locator("option").evaluate_all("els => els.map(e => e.value).filter(Boolean)")
                assert len(option_values) >= 2
                chosen_leg = option_values[0]
                quick_leg.select_option(chosen_leg)
                page.wait_for_function("(id) => !!document.querySelector(`nh-screen-studio nh-leg-card[leg-id=\"${id}\"][selected]`)", arg=chosen_leg)
                assert "is-open" in panel.get_attribute("class"), "Choosing a leg must keep the drawer open"
                assert quick_leg.input_value() == chosen_leg
                assert not quick_leg.locator("option[value='']").count(), "Placeholder must disappear once a leg is selected"
                page.wait_for_timeout(120)
                first_name = dock.locator("strong").inner_text()
                assert "Chưa chọn leg" not in first_name
                assert first_name in panel.inner_text(), "Inspector must show the chosen leg"
                page.screenshot(path=str(OUT / f"{key}-mobile-drawer-empty-to-leg.png"))

                # Close button restores focus to the dock and unlocks page scroll.
                studio.locator(".nh-studio-sheet-close").click()
                page.wait_for_function("!document.querySelector('nh-screen-studio #nh-studio-inspector-panel').classList.contains('is-open')")
                page.wait_for_function("document.activeElement && document.activeElement.classList.contains('nh-studio-inspector-dock')")
                panel.wait_for(state="hidden")
                assert not panel.is_visible()
                assert page.evaluate("document.documentElement.style.overflow") == ""
                assert dock.is_visible()

                # Select a different leg on the canvas: the dock copy updates, the drawer does not auto-open.
                cards = studio.locator(".nh-studio-lanes nh-leg-card:visible")
                visible_ids = cards.evaluate_all("els => els.map(e => e.getAttribute('leg-id'))")
                other = next((lid for lid in visible_ids if lid and lid != chosen_leg), None)
                assert other, ("No second visible leg card", visible_ids)
                # The component contract emits nh-leg-select; use the same
                # public event used by its tests (the outer card's click is not
                # a supported selection surface in all card variants).
                studio.locator(f'nh-leg-card[leg-id="{other}"]').first.evaluate("el => el.dispatchEvent(new CustomEvent('nh-leg-select', {bubbles: true}))")
                page.wait_for_function("(id) => !!document.querySelector(`nh-screen-studio nh-leg-card[leg-id=\"${id}\"][selected]`)", arg=other)
                second_name = dock.locator("strong").inner_text()
                assert second_name != first_name and "Chưa chọn leg" not in second_name
                assert "is-open" not in panel.get_attribute("class")
                report["dockStrong"] = second_name
                report["dockMeta"] = dock.locator("small").inner_text()

                # Scrolling far down keeps the dock fixed just above the bottom navigation.
                page.evaluate("window.scrollTo(0, 900)")
                page.wait_for_timeout(180)
                dock_box_scrolled = rect(dock)
                assert abs(dock_box_scrolled["y"] - dock_box["y"]) <= 0.6, (dock_box, dock_box_scrolled)
                assert dock.is_visible()
                page.screenshot(path=str(OUT / f"{key}-mobile-scrolled-dock.png"))

                # Reopen the drawer from the dock, now with a selected leg.
                dock.click()
                page.wait_for_function("document.querySelector('nh-screen-studio #nh-studio-inspector-panel').classList.contains('is-open')")
                page.wait_for_timeout(280)
                panel_box = rect(panel)
                assert panel_box["y"] >= 0
                assert rect(quick_leg)["y"] >= panel_box["y"]
                assert quick_leg.input_value() == other
                assert quick_tpl.input_value() == first_tpl
                assert style(quick_tpl, "display") != "none"

                # Change leg inside the drawer; focus stays in the panel and drawer stays open.
                leg_opts = quick_leg.locator("option").evaluate_all("els => els.map(e => e.value)")
                third = leg_opts[-1] if leg_opts[-1] != other else leg_opts[0]
                assert third != other
                quick_leg.select_option(third)
                page.wait_for_function("(id) => !!document.querySelector(`nh-screen-studio nh-leg-card[leg-id=\"${id}\"][selected]`)", arg=third)
                assert "is-open" in panel.get_attribute("class")
                assert quick_leg.input_value() == third
                third_name = dock.locator("strong").inner_text()
                assert third_name != second_name
                report["legChangedInDrawer"] = {"from": other, "to": third, "dockName": third_name}

                # Change template inside the drawer: leg switches to the first leg of the new template and drawer stays open.
                tpl_opts = quick_tpl.locator("option").evaluate_all("els => els.map(e => ({value: e.value, label: e.textContent.trim()}))")
                current_tpl = quick_tpl.input_value()
                target = next(o for o in tpl_opts if o["value"] != current_tpl)
                quick_tpl.select_option(target["value"])
                page.wait_for_function("(v) => document.querySelector('nh-screen-studio select[data-quick-template]').value === v", arg=target["value"])
                page.wait_for_function("() => { const o = document.querySelector('nh-screen-studio select[data-quick-leg]'); return o && o.value && [...o.options].some(item => item.value === o.value); }")
                page.wait_for_timeout(100)
                new_leg = quick_leg.input_value()
                assert new_leg != third, "Changing template must select a leg belonging to the new template"
                assert "is-open" in panel.get_attribute("class")
                assert quick_tpl.input_value() == target["value"]
                assert "Dây" in panel.inner_text() or target["label"] in panel.inner_text()
                # New template must be the one opened on the canvas behind the drawer.
                open_lanes = studio.locator(".nh-studio-lanes [data-tpl-id] nh-collapsible[open]").evaluate_all("els => els.map(e => e.closest('[data-tpl-id]').getAttribute('data-tpl-id'))")
                assert open_lanes == [target["value"]], (open_lanes, target["label"])
                report["templateChangedInDrawer"] = {"to": target["label"], "firstLeg": new_leg}

                # Diagnostics: shortened wrap-safe button labels, all interactive controls at least 44px tall.
                studio.locator("#nh-inspector-tab-diagnostics").click()
                page.wait_for_timeout(120)
                diag = studio.locator(".nh-inspector-actions")
                assert diag.locator('nh-button[label="Kịch bản lỗi 7 lớp…"]').count() == 1
                assert diag.locator('nh-button[label="Cấu hình kịch bản lỗi 7 lớp…"]').count() == 0
                assert diag.locator('nh-button[label="Xem Logs leg này →"]').count() == 1
                diag.scroll_into_view_if_needed()
                page.wait_for_timeout(100)
                metrics = diag.locator(".nh-button").evaluate_all("els => els.map(el => ({text: el.innerText, w: el.getBoundingClientRect().width, h: el.getBoundingClientRect().height, cw: el.clientWidth, ch: el.clientHeight, sw: el.scrollWidth, sh: el.scrollHeight, whiteSpace: getComputedStyle(el).whiteSpace}))")
                for m in metrics:
                    assert m["w"] > 0 and m["h"] >= 43.5, m
                    assert m["sw"] <= m["cw"] + 1, ("Horizontal clipping in Inspector action", m)
                    assert m["sh"] <= m["ch"] + 1, ("Vertical clipping in Inspector action", m)
                    assert m["whiteSpace"] == "normal", m
                report["actions"] = metrics
                log_btn = diag.locator('nh-button[label="Xem Logs leg này →"]')
                assert abs(rect(log_btn)["width"] - rect(diag)["width"]) <= 2, "Logs button should occupy a full row on mobile"
                # Real diagnostic controls: native selects, tabs and buttons >= 44 px.
                small = studio.locator("#nh-studio-inspector-panel button, #nh-studio-inspector-panel select, #nh-studio-inspector-panel input").evaluate_all("els => els.filter(el => el.getClientRects().length > 0 && !el.closest('[hidden]')).map(el => { const input = el.matches('input[type=checkbox], input[type=radio]'); const target = input ? el.closest('label') : el; const r = target.getBoundingClientRect(); return {id: el.id || el.className, target: input ? 'label' : el.tagName.toLowerCase(), h: r.height, w: r.width}; }).filter(x => x.h < 43.5 || x.w < 43.5)")
                assert not small, ("Mobile targets below 44px", small)
                page.screenshot(path=str(OUT / f"{key}-mobile-drawer-diagnostics.png"))

                # Backdrop click closes the drawer and returns focus to the dock.
                page.mouse.click(8, 8)
                page.wait_for_function("!document.querySelector('nh-screen-studio #nh-studio-inspector-panel').classList.contains('is-open')")
                page.wait_for_function("document.activeElement && document.activeElement.classList.contains('nh-studio-inspector-dock')")
                panel.wait_for(state="hidden")
                assert page.evaluate("document.documentElement.style.overflow") == ""

                # Reopen: Tab trapping and Escape.
                dock.click()
                page.wait_for_function("document.querySelector('nh-screen-studio #nh-studio-inspector-panel').classList.contains('is-open')")
                page.wait_for_timeout(320)
                page.keyboard.press("Shift+Tab")
                inside = page.evaluate("(() => { const p = document.querySelector('nh-screen-studio #nh-studio-inspector-panel'); return !!p && p.contains(document.activeElement); })()")
                assert inside, "Shift+Tab escaped the drawer"
                page.keyboard.press("Tab")
                inside = page.evaluate("(() => { const p = document.querySelector('nh-screen-studio #nh-studio-inspector-panel'); return !!p && p.contains(document.activeElement); })()")
                assert inside, "Tab escaped the drawer"
                page.keyboard.press("Escape")
                page.wait_for_function("!document.querySelector('nh-screen-studio #nh-studio-inspector-panel').classList.contains('is-open')")
                page.wait_for_function("document.activeElement && document.activeElement.classList.contains('nh-studio-inspector-dock')")
                panel.wait_for(state="hidden")
                assert page.evaluate("document.documentElement.style.overflow") == ""

                # Viewport change to desktop must reset drawer state and expose the shared aside without scroll lock.
                page.set_viewport_size({"width": 1024, "height": 900})
                page.wait_for_timeout(180)
                assert not dock.is_visible(), "Dock must be desktop-hidden after resize"
                assert panel.is_visible(), "Aside must return on desktop after resize"
                assert panel.get_attribute("role") is None and panel.get_attribute("aria-modal") is None
                assert "is-open" not in panel.get_attribute("class")
                assert page.evaluate("document.documentElement.style.overflow") == ""
                page.set_viewport_size({"width": width, "height": height})
                page.wait_for_timeout(180)
                panel.wait_for(state="hidden")
                assert dock.is_visible() and not panel.is_visible()

            else:
                nav_box = None
                assert not dock.is_visible(), "Dock must be hidden on desktop"
                assert panel.is_visible(), "Desktop keeps the Inspector column visible"
                assert panel.get_attribute("role") is None and panel.get_attribute("aria-modal") is None
                assert "is-open" not in panel.get_attribute("class")
                assert not studio.locator(".nh-studio-sheet-backdrop").is_visible()
                assert not studio.locator(".nh-inspector-quicknav").is_visible()
                cards = studio.locator(".nh-studio-lanes nh-leg-card:visible")
                cards.first.evaluate("el => el.dispatchEvent(new CustomEvent('nh-leg-select', {bubbles: true}))")
                page.wait_for_function("() => !!document.querySelector('nh-screen-studio nh-leg-card[selected]')")
                tplbar = studio.locator(".nh-inspector-tplbar")
                assert tplbar.is_visible()
                tpl_select = tplbar.locator(".nh-inspector-select")
                tpl_box = rect(tpl_select)
                panel_box = rect(panel)
                available = tplbar.evaluate("el => { const s = getComputedStyle(el); const r = el.getBoundingClientRect(); const label = el.querySelector('.nh-inspector-tplbar__label').getBoundingClientRect(); return r.width - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - parseFloat(s.borderLeftWidth) - parseFloat(s.borderRightWidth) - label.width - parseFloat(s.columnGap); }")
                assert abs(tpl_box["width"] - available) <= 1, ("Desktop Dây select must fill its grid track", tpl_box, available)
                assert tpl_box["width"] > 160, tpl_box
                assert tpl_select.input_value(), "Template select must have a value"
                assert tpl_select.evaluate("el => el.classList.contains('nh-select')") is False, "Native select must not reuse wrapper class .nh-select"
                assert style(panel, "position") != "fixed"
                # Select a leg and open Diagnostics tab.
                studio.locator("#nh-inspector-tab-diagnostics").click()
                page.wait_for_timeout(120)
                diag = studio.locator(".nh-inspector-actions")
                assert diag.locator('nh-button[label="Kịch bản lỗi 7 lớp…"]').count() == 1
                metrics = diag.locator(".nh-button").evaluate_all("els => els.map(el => ({text: el.innerText, w: el.getBoundingClientRect().width, h: el.getBoundingClientRect().height, cw: el.clientWidth, ch: el.clientHeight, sw: el.scrollWidth, sh: el.scrollHeight, whiteSpace: getComputedStyle(el).whiteSpace}))")
                for m in metrics:
                    assert m["w"] > 0
                    assert m["sw"] <= m["cw"] + 1, ("Desktop action clips text", m)
                    assert m["sh"] <= m["ch"] + 1, ("Desktop action clips vertically", m)
                    assert m["whiteSpace"] == "normal", m
                report["actions"] = metrics
                report["tplSelectWidth"] = tpl_box["width"]
                report["panelWidth"] = panel_box["width"]
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                studio.locator("#nh-inspector-tab-gates").click()
                page.wait_for_timeout(100)
                page.screenshot(path=str(OUT / f"{key}-desktop.png"))
                studio.locator("#nh-inspector-tab-diagnostics").click()
                page.wait_for_timeout(120)
                diag.scroll_into_view_if_needed()
                page.screenshot(path=str(OUT / f"{key}-desktop-diagnostics.png"))

            report.update({
                "pageErrors": errors,
                "consoleErrors": [x for x in console_errors if "Failed to load resource" not in x and "ERR_FAILED" not in x],
                "httpErrors": [x for x in http_errors if "/api/events" not in x],
                "writes": writes,
            })
            assert not errors, errors
            assert not report["consoleErrors"], report["consoleErrors"]
            assert not report["writes"], ("QA attempted an API write", writes)
            assert not report["httpErrors"], report["httpErrors"]
            reports.append(report)
            print("PASS", key, "mobile" if mobile else "desktop", "badge:", report["badge"], flush=True)
            context.close()
        browser.close()
    (OUT / "result.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ALL PASS", len(reports), "configurations")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
