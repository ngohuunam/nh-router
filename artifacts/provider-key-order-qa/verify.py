"""QA bundle production: sắp xếp, kéo thả và bật/tắt key trong Providers."""
import json
import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
VERSION = json.loads((ROOT / "ui/package.json").read_text(encoding="utf-8"))["version"]
TYPES = ["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"]


def make_keys():
    return [
        {"id": "k1", "cred_type": "api_key", "label": "nhn-codex", "masked_value": "sk-••••••••ffe1", "status": "disabled", "sort_order": 0},
        {"id": "k2", "cred_type": "api_key", "label": "nhn2203-codex", "masked_value": "sk-••••••••4df0", "status": "active", "sort_order": 1},
        {"id": "k3", "cred_type": "api_key", "label": "nhn-backup-codex", "masked_value": "sk-••••••••991a", "status": "active", "sort_order": 2},
    ]


def make_scenario():
    return {"keys": make_keys(), "writes": [], "fail_next": False}


def credentials(scenario):
    return [{**key, "sort_order": index} for index, key in enumerate(scenario["keys"])]


def make_handle(scenario):
    def handle(route):
        request = route.request
        pathname = urlparse(request.url).path
        method = request.method
        if method != "GET" and pathname != "/api/sse/ticket":
            scenario["writes"].append({"method": method, "path": pathname, "body": request.post_data})
        if pathname == "/api/routing/catalog":
            provider = {
                "id": "p1", "name": "XING", "prefix": "X", "base_url": "https://api.xing.test", "protocol": "openai",
                "auth_mode": "api_key", "billing_mode": "subscription", "status": "active",
            }
            leg = {
                "id": "L-1", "provider_id": "p1", "name": "codex", "model_id": "gpt-6.3-astra", "enabled": True,
                "max_context": 1000000, "allow_context_up_to": 1000000, "max_output": 128000, "allow_output_up_to": 128000,
                "capabilities": {name: {"supported": True, "mode": "allow"} for name in TYPES},
                "error_script_preset": "standard", "error_script": {}, "credentials": credentials(scenario),
            }
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"providers": [provider], "legs": [leg]}))
        if pathname == "/api/legs/L-1/keys/reorder" and method == "POST":
            if scenario["fail_next"]:
                scenario["fail_next"] = False
                scenario["injected_500"] = True
                return route.fulfill(status=500, content_type="application/json", body=json.dumps({"detail": "mock reorder failure"}))
            ids = json.loads(request.post_data or "{}").get("cred_ids", [])
            scenario["keys"].sort(key=lambda key: ids.index(key["id"]))
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "leg_id": "L-1", "credentials": credentials(scenario)}))
        if pathname.startswith("/api/keys/") and method == "PATCH":
            cred_id = unquote(pathname.rsplit("/", 1)[1])
            body = json.loads(request.post_data or "{}")
            key = next(item for item in scenario["keys"] if item["id"] == cred_id)
            key["status"] = body["status"]
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "credential": key}))
        if pathname == "/api/ui-users":
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"version": 1, "users": [], "client_owners": {}}))
        if pathname == "/health":
            return route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "ok", "version": VERSION, "routing_version": 2}))
        if pathname == "/api/events":
            return route.fulfill(status=200, content_type="text/event-stream", body=": mock\n\n")
        if pathname.startswith("/api/"):
            return route.fulfill(status=200, content_type="application/json", body="[]")
        file = ROOT / "ui/dist" / ("index.html" if pathname == "/" else pathname.lstrip("/"))
        content_type = mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        if not file.is_file():
            return route.fulfill(status=404, body="not found")
        return route.fulfill(status=200, path=str(file), content_type=content_type)
    return handle


ORDER_JS = """(expected) => [...document.querySelectorAll('.nh-key-list .nh-key-item')]
  .map(item => item.querySelector('.nh-key-item__info > span')?.textContent.trim()).join('|') === expected.join('|')"""

GEOMETRY = """() => {
  const box = element => {
    const rect = element.getBoundingClientRect();
    return {x: rect.x, y: rect.y, left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height};
  };
  const items = [...document.querySelectorAll('.nh-key-list .nh-key-item')];
  return {
    version: document.querySelector('.nh-version-badge')?.textContent.trim(),
    rootOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    items: items.map(item => ({
      id: item.dataset.credId, status: item.dataset.credStatus, box: box(item),
      toggleChecked: item.querySelector('.nh-key-toggle input').checked,
      toggleDisabled: item.querySelector('.nh-key-toggle input').disabled,
      trackBackground: getComputedStyle(item.querySelector('.nh-key-toggle__track')).backgroundColor,
      trackBorder: getComputedStyle(item.querySelector('.nh-key-toggle__track')).borderTopColor,
      trackOpacity: getComputedStyle(item.querySelector('.nh-key-toggle__track')).opacity,
      handle: box(item.querySelector('.nh-key-item__handle')),
      toggle: box(item.querySelector('.nh-key-toggle')),
      controls: [...item.querySelectorAll('.nh-key-icon-btn')].map(control => ({label: control.getAttribute('aria-label'), disabled: control.disabled, box: box(control)})),
    })),
  };
}"""


def wait_order(page, expected):
    page.wait_for_function(ORDER_JS, arg=expected)


def button(page, label):
    return page.get_by_role("button", name=label, exact=True)


def wait_button_enabled(page, label):
    page.wait_for_function("(label) => { const b = [...document.querySelectorAll('.nh-key-list button')].find(x => x.getAttribute('aria-label') === label); return !!b && !b.disabled; }", arg=label)


def run_config(browser, width, height, theme):
    scenario = make_scenario()
    page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme, has_touch=width < 640)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.route("http://nh-router.test/**", make_handle(scenario))
    result = {"size": [width, height], "theme": theme, "checks": [], "writes": scenario["writes"], "errors": errors}
    try:
        page.goto("http://nh-router.test/#providers", wait_until="domcontentloaded")
        wait_order(page, ["nhn-codex", "nhn2203-codex", "nhn-backup-codex"])
        page.locator(".nh-key-list .nh-key-item").first.wait_for(state="visible")
        initial = page.evaluate(GEOMETRY)
        result["initial"] = initial
        assert initial["rootOverflow"] <= 1, initial["rootOverflow"]
        assert len(initial["items"]) == 3
        assert all(item["handle"]["width"] > 0 and item["toggle"]["width"] > 0 for item in initial["items"])
        for first, second in zip(initial["items"], initial["items"][1:]):
            assert first["box"]["bottom"] <= second["box"]["top"], (first["box"], second["box"])
        if width < 640:
            for item in initial["items"]:
                assert item["handle"]["width"] >= 43.5 and item["handle"]["height"] >= 43.5, item["handle"]
                assert item["toggle"]["width"] >= 43.5 and item["toggle"]["height"] >= 43.5, item["toggle"]
                assert all(control["box"]["width"] >= 43.5 and control["box"]["height"] >= 43.5 for control in item["controls"]), item["controls"]
        result["checks"].append("initial layout, controls visible, no overflow, coarse targets")
        assert page.locator('.nh-key-item[data-cred-id="k1"] input[role="switch"]').is_checked() is False
        assert page.locator('.nh-key-item[data-cred-id="k2"] input[role="switch"]').is_checked() is True
        page.locator('.nh-key-item[data-cred-id="k1"] .nh-key-toggle').click()
        page.wait_for_function("() => document.querySelector('.nh-key-item[data-cred-id=\"k1\"]')?.dataset.credStatus === 'active'")
        assert page.locator('.nh-key-item[data-cred-id="k1"] input[role="switch"]').is_checked() is True
        page.locator('.nh-key-item[data-cred-id="k2"] .nh-key-toggle').click()
        page.wait_for_function("() => document.querySelector('.nh-key-item[data-cred-id=\"k2\"]')?.dataset.credStatus === 'disabled'")
        assert page.locator('.nh-key-item[data-cred-id="k2"] input[role="switch"]').is_checked() is False
        patches = [json.loads(write["body"])["status"] for write in scenario["writes"] if write["method"] == "PATCH"]
        assert patches == ["active", "disabled"], patches
        await_idle = lambda: wait_button_enabled(page, "Đưa key nhn-codex xuống")
        await_idle()
        result["checks"].append("toggle bật key k1 và tắt key k2 qua PATCH")
        button(page, "Đưa key nhn2203-codex xuống").click()
        wait_order(page, ["nhn-codex", "nhn-backup-codex", "nhn2203-codex"])
        await_idle()
        button(page, "Đưa key nhn2203-codex lên").click()
        wait_order(page, ["nhn-codex", "nhn2203-codex", "nhn-backup-codex"])
        await_idle()
        reorders = [json.loads(write["body"])["cred_ids"] for write in scenario["writes"] if write["path"].endswith("/keys/reorder")]
        assert reorders == [["k1", "k3", "k2"], ["k1", "k2", "k3"]], reorders
        result["checks"].append("nút xuống/lên đổi thứ tự và gửi hoán vị chính xác")
        diff = initial["items"][1]["box"]["top"] - initial["items"][0]["box"]["top"]
        scenario["fail_next"] = True
        button(page, "Đưa key nhn-codex xuống").click()
        wait_order(page, ["nhn-codex", "nhn2203-codex", "nhn-backup-codex"])
        await_idle()
        assert len([write for write in scenario["writes"] if write["path"].endswith("/keys/reorder")]) == 3
        result["checks"].append("reorder lỗi 500 được khôi phục về thứ tự cũ")
        compact = width < 640
        source_label = "nhn-codex" if compact else "nhn-backup-codex"
        target_id = "k2" if compact else "k1"
        dragged_order = ["nhn2203-codex", "nhn-codex", "nhn-backup-codex"] if compact else ["nhn-backup-codex", "nhn-codex", "nhn2203-codex"]
        dragged_ids = ["k2", "k1", "k3"] if compact else ["k3", "k1", "k2"]
        source = button(page, f"Kéo sắp xếp key {source_label}")
        if compact:
            page.locator('.nh-key-item[data-cred-id="k1"]').evaluate("el => el.scrollIntoView({block: 'center'})")
        else:
            page.locator(".nh-key-list").evaluate("el => el.scrollIntoView({block: 'center'})")
        page.wait_for_timeout(120)
        target = page.locator(f'.nh-key-item[data-cred-id="{target_id}"]')
        source_box = source.bounding_box()
        target_box = target.bounding_box()
        assert source_box and target_box
        destination_y = target_box["y"] + target_box["height"] * 0.58 if compact else target_box["y"] + 8
        page.mouse.move(source_box["x"] + source_box["width"] / 2, source_box["y"] + source_box["height"] / 2)
        page.mouse.down()
        page.mouse.move(source_box["x"] + source_box["width"] / 2, source_box["y"] + diff / 2, steps=6)
        page.mouse.move(target_box["x"] + target_box["width"] / 2, destination_y, steps=10)
        page.wait_for_timeout(80)
        assert page.locator(".nh-key-item.nh-studio-dragging").count() == 1
        assert page.locator(".nh-key-item[data-drop-before], .nh-key-item[data-drop-after]").count() == 1
        page.mouse.up()
        wait_order(page, dragged_order)
        await_idle()
        page.wait_for_function("() => !document.querySelector('.nh-key-item.nh-studio-dragging, .nh-key-item[data-drop-before], .nh-key-item[data-drop-after]')")
        last_ids = json.loads(scenario["writes"][-1]["body"])["cred_ids"]
        assert last_ids == dragged_ids, last_ids
        result["checks"].append("kéo handle đổi vị trí, marker hiển thị, cleanup sau thả")
        if compact:
            button(page, "Đưa key nhn-codex lên").click()
        else:
            button(page, "Đưa key nhn-backup-codex xuống").click()
            wait_order(page, ["nhn-codex", "nhn-backup-codex", "nhn2203-codex"])
            await_idle()
            button(page, "Đưa key nhn-backup-codex xuống").click()
        wait_order(page, ["nhn-codex", "nhn2203-codex", "nhn-backup-codex"])
        await_idle()
        final_geometry = page.evaluate(GEOMETRY)
        result["final"] = final_geometry
        assert final_geometry["rootOverflow"] <= 1
        for item in final_geometry["items"]:
            for control in [item["handle"], item["toggle"], *[entry["box"] for entry in item["controls"]]]:
                assert control["left"] >= item["box"]["left"] - 1 and control["right"] <= item["box"]["right"] + 1, (control, item["box"])
                assert control["top"] >= item["box"]["top"] - 1 and control["bottom"] <= item["box"]["bottom"] + 1, (control, item["box"])
        unexpected_errors = [error for error in errors if not (scenario.get("injected_500") and "status of 500" in error)]
        assert not unexpected_errors, unexpected_errors
        result["checks"].append("controls nằm trong thẻ, không tràn ngang, không lỗi console")
        dismiss = page.get_by_role("button", name="Tắt hết", exact=True)
        if dismiss.count():
            dismiss.first.click()
            page.wait_for_timeout(350)
        page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
        page.wait_for_timeout(150)
        page.screenshot(path=str(OUT / f"{width}-{theme}.png"), full_page=True)
        result["passed"] = True
    except Exception as error:
        result["passed"] = False
        result["failure"] = repr(error)
        page.screenshot(path=str(OUT / f"{width}-{theme}-failure.png"), full_page=True)
        raise
    finally:
        page.close()
    return result


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    all_results = []
    failure = None
    try:
        for width, height, theme in [(1440, 900, "light"), (1440, 900, "dark"), (1024, 768, "light"), (390, 844, "light")]:
            all_results.append(run_config(browser, width, height, theme))
    except Exception as error:
        failure = repr(error)
    finally:
        browser.close()
        (OUT / "results.json").write_text(json.dumps({"version": VERSION, "results": all_results, "failure": failure}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"version": VERSION, "passed": [r["size"] for r in all_results if r.get("passed")], "failure": failure}, ensure_ascii=False))
    if failure:
        raise SystemExit(1)
