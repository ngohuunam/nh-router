"""Exercise the production bundle with Chromium. Fulfill every request locally; no live API."""
import io
import json
import mimetypes
import re
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from playwright.sync_api import expect, sync_playwright

OUT = Path(__file__).resolve().parent
DIST = OUT.parents[1] / "ui" / "dist"
ORIGIN = "http://127.0.0.1:49361"
REVISION = "sha256:" + "b" * 64
DIGEST = "a" * 64
TOKEN = "qa-preflight"


def archive():
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"entries": [], "coverage": {"server": "complete"}}))
    return buf.getvalue()


def run(browser, width, theme):
    mobile = width < 640
    context = browser.new_context(viewport={"width": width, "height": 844 if mobile else 1000},
                                  is_mobile=mobile, has_touch=mobile, color_scheme=theme,
                                  reduced_motion="reduce", service_workers="block")
    page = context.new_page()
    page.set_default_timeout(5000)
    page.add_init_script("localStorage.setItem('qa-excluded', 'not-for-backup');"
                         "sessionStorage.setItem('qa-session', 'not-for-backup');")
    errors, unexpected, backup_requests = [], [], []
    cache_controls = []
    page.on("response", lambda response: cache_controls.append(response.headers.get("cache-control"))
            if "/api/backup/" in response.url else None)
    page.on("pageerror", lambda err: errors.append(str(err)))
    test = {"failure": False, "disconnect": False}

    def route_request(route):
        request = route.request
        url = urlsplit(request.url)
        method, path = request.method, url.path
        headers = {"Cache-Control": "no-store"}
        if path.startswith("/api/backup/"):
            assert not url.query and not url.fragment
            assert all("not-for-backup" not in value for value in request.headers.values())
        def reply(data, status=200):
            route.fulfill(status=status, headers=headers, json=data)
        if f"{url.scheme}://{url.netloc}" != ORIGIN:
            unexpected.append("external request")
            route.abort()
        elif method == "GET" and (path == "/" or path.startswith("/assets/")):
            file = (DIST / (path.lstrip("/") or "index.html")).resolve()
            assert file.is_relative_to(DIST)
            route.fulfill(path=file, content_type=mimetypes.guess_type(file)[0])
        elif method == "GET" and path == "/health":
            reply({"version": "0.9.32", "routing_version": 42})
        elif method == "GET" and path == "/api/backup/export":
            backup_requests.append("export")
            route.fulfill(body=archive(), content_type="application/zip", headers=headers)
        elif method == "POST" and path == "/api/backup/preflight":
            backup_requests.append("preflight")
            assert request.headers["content-type"] == "application/zip"
            payload = request.post_data_buffer
            if payload == b"invalid":
                reply({"detail": "Backup archive is invalid"}, 400)
            elif payload == b"wrong-key":
                reply({"detail": "Archive ciphertext cannot be opened with supplied key"}, 400)
            else:
                with ZipFile(io.BytesIO(payload)) as z:
                    assert b"not-for-backup" not in z.read("browser/state.json")
                reply({"preflight_token": TOKEN, "archive_sha256": DIGEST, "target_revision": REVISION,
                       "expires_at": 9999999999, "coverage": {"server": "complete", "browser": "complete",
                                                             "tray_config": "absent", "ui_users": "complete"},
                       "diff": {"providers": {"added": 2, "removed": 1, "replaced": 3, "unchanged": 4}},
                       "warnings": ["requires_same_key", "destination_logs_preserved"],
                       "log_preserved": True, "browser": "absent", "requires_same_key": True})
        elif method == "POST" and path == "/api/backup/apply":
            assert request.post_data_json == {"preflight_token": TOKEN, "archive_sha256": DIGEST,
                                              "target_revision": REVISION, "confirm_digest": DIGEST}
            backup_requests.append("apply")
            if test["disconnect"]:
                route.abort("connectionreset")
                return
            reply({"operation_id": "qa-restore", "archive_sha256": DIGEST, "persisted": True,
                   "runtime_synced": not test["failure"], "recovery_required": False, "log_preserved": True,
                   "browser_pending": True, "browser_failed": False})
        elif path == "/api/sse/ticket":
            reply({"ticket": "qa"})
        elif path == "/api/events":
            route.fulfill(content_type="text/event-stream", body=": qa\n\n")
        elif method == "GET" and path == "/api/dashboard/metrics":
            reply({"kpis": {"cache_hit": {"total_requests": 0}, "cost_today": {}, "errors_24h": {},
                            "cost_per_turn": {"total_turns": 0}},
                   "token_summary": {}, "chart_series": [], "live_activity": {"requests": [], "turns": []}})
        elif method == "GET" and path.startswith("/api/"):
            reply({"items": [], "users": [], "client_owners": {}, "rows": [], "series": []})
        else:
            unexpected.append(f"{method} {path}")
            route.abort()

    def no_overflow():
        dimensions = page.evaluate("""() => {
          const root = document.documentElement;
          const panel = document.querySelector('.nh-backup');
          return [root.clientWidth, root.scrollWidth, panel.clientWidth, panel.scrollWidth];
        }""")
        assert dimensions[1] <= dimensions[0] and dimensions[3] <= dimensions[2], dimensions
        return dimensions

    context.route("**/*", route_request)
    page.goto(ORIGIN, wait_until="domcontentloaded")
    expect(page.locator(".nh-version-badge")).to_contain_text("0.9.32")
    nav = page.locator(".nh-bottom-nav" if mobile else ".nh-topbar")
    nav.get_by_role("button", name="Sao lưu", exact=True).click()
    panel = page.locator("nh-backup-panel")
    expect(panel.get_by_role("heading", name="Sao lưu và khôi phục")).to_be_visible()
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") in (theme, "light dark")
    expect(panel).to_contain_text("request logs")
    expect(panel).to_contain_text("cùng master key")
    if mobile:
        tabs = nav.locator(".nh-bottom-btn").evaluate_all("els => els.map(e => e.getBoundingClientRect().toJSON())")
        assert len(tabs) == 6 and max(t["top"] for t in tabs) - min(t["top"] for t in tabs) <= 1, tabs
        assert all(min(t["width"], t["height"]) >= 44 for t in tabs), tabs
    else:
        cards = panel.locator(".nh-backup__card").evaluate_all("els => els.map(e => e.getBoundingClientRect().top)")
        assert len(cards) == 2 and abs(cards[0] - cards[1]) <= 1, cards
    root_size = no_overflow()

    with page.expect_download() as event:
        panel.get_by_role("button", name="Tải bản sao lưu").press("Enter")
    download = event.value
    assert re.fullmatch(r"nh-router-backup-\d{4}-\d\d-\d\d\.zip", download.suggested_filename)
    blob = download.path().read_bytes()
    with ZipFile(io.BytesIO(blob)) as z:
        assert z.namelist() == ["manifest.json", "browser/state.json"]
        assert b"not-for-backup" not in z.read("browser/state.json")
    file_input = panel.get_by_label("Archive ZIP")

    def choose(data, name="qa.zip"):
        file_input.set_input_files({"name": name, "mimeType": "application/zip", "buffer": data})

    choose(b"invalid")
    expect(panel.get_by_role("alert")).to_contain_text("Tệp sao lưu không hợp lệ")
    expect(panel.get_by_role("alert")).to_be_focused()
    expect(panel.get_by_role("button", name="Khôi phục dữ liệu…")).to_have_count(0)
    choose(b"wrong-key")
    expect(panel.get_by_role("alert")).to_contain_text("cùng khóa mã hóa")
    expect(panel.get_by_role("button", name="Khôi phục dữ liệu…")).to_have_count(0)
    choose(blob, "qa-" + "x" * 140 + ".zip")
    preview = panel.locator(".nh-backup__preview")
    expect(preview).to_be_visible()
    expect(preview).to_contain_text("Cùng key")
    expect(preview).to_contain_text("Phiên bản dữ liệu đích: bbbbbbbbbbbb")
    expect(preview).to_contain_text("cùng khóa mã hóa với nguồn")
    expect(preview).to_contain_text("được giữ nguyên")
    expect(preview).to_contain_text("có thể không khớp catalog mới")
    expect(preview).to_contain_text("Trình duyệt: Đầy đủ")
    expect(preview).to_contain_text("Tray: Không có trong bản sao lưu")
    expect(preview).to_contain_text("Người dùng UI: Đầy đủ")
    expect(preview).not_to_contain_text(TOKEN)
    expect(preview).to_contain_text("Thêm 2 · Thay 3 · Xóa 1 · Giữ 4")
    expect(preview).to_contain_text("khởi động lại thủ công")
    expect(preview.get_by_role("heading", name=re.compile("Xem trước"))).to_be_focused()
    assert backup_requests == ["export", "preflight", "preflight", "preflight"]
    preview_size = no_overflow()
    page.screenshot(path=OUT / f"preview-{width}-{theme}.png")
    opener = preview.get_by_role("button", name="Khôi phục dữ liệu…")
    page.keyboard.press("Tab")
    expect(opener).to_be_focused()
    page.keyboard.press("Enter")
    dialog = panel.get_by_role("dialog", name="Xác nhận thay dữ liệu?")
    cancel = dialog.get_by_role("button", name="Hủy", exact=True)
    confirm = dialog.get_by_role("button", name="Xác nhận khôi phục")
    expect(dialog).to_contain_text("sẽ ghi đè thiết lập tương ứng")
    expect(cancel).to_be_focused()
    page.keyboard.press("Tab")
    expect(confirm).to_be_focused()
    page.keyboard.press("Escape")
    expect(opener).to_be_focused()
    expect(dialog).to_be_hidden()
    opener.press("Space")
    expect(cancel).to_be_focused()
    page.keyboard.press("Enter")
    expect(dialog).to_be_hidden()
    expect(opener).to_be_focused()
    assert "apply" not in backup_requests
    opener.press("Enter")
    expect(dialog).to_be_visible()
    dialog_box = dialog.bounding_box()
    assert dialog_box["x"] >= 0 and dialog_box["x"] + dialog_box["width"] <= width
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    expect(confirm).to_be_in_viewport(ratio=1)
    targets = [round(x.bounding_box()["height"], 2) for x in (file_input, opener, confirm)]
    if mobile:
        assert min(targets) >= 44, targets
    page.screenshot(path=OUT / f"confirm-{width}-{theme}.png")
    page.keyboard.press("Tab")
    page.keyboard.press("Space")
    expect(panel.get_by_role("status")).to_contain_text("Server đã lưu")
    expect(panel.get_by_role("status")).to_contain_text("browser đã khôi phục")
    expect(dialog).to_be_hidden()
    assert backup_requests.count("apply") == 1

    test["failure"] = True
    choose(blob)
    expect(opener).to_be_visible()
    # Fail the first local write once, allowing rollback. No server or browser profile outside this context.
    page.evaluate("""() => {
      const set = Storage.prototype.setItem, remove = Storage.prototype.removeItem;
      const fail = () => { Storage.prototype.setItem = set; Storage.prototype.removeItem = remove;
        throw new DOMException('QA storage failure', 'QuotaExceededError'); };
      Storage.prototype.setItem = function(...args) { if (this === localStorage) fail(); else set.apply(this, args); };
      Storage.prototype.removeItem = function(...args) { if (this === localStorage) fail(); else remove.apply(this, args); };
    }""")
    opener.press("Enter")
    expect(cancel).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    status = panel.get_by_role("status")
    expect(status).to_contain_text("Server đã lưu")
    expect(status).to_contain_text("Runtime chưa đồng bộ")
    expect(status).to_contain_text("browser khôi phục thất bại")
    panel.get_by_role("button", name="Thử lại chỉ phần trình duyệt").press("Enter")
    expect(status).to_contain_text("Không gửi lại hoặc sửa dữ liệu server")
    assert backup_requests.count("apply") == 2

    # Exercise the production panel's modal from an interactive table cell without editing Showcase.
    choose(blob)
    expect(opener).to_be_visible()
    await_table = page.evaluate("""async () => {
        const panel = document.querySelector('nh-backup-panel');
        const table = document.createElement('nh-table');
        const button = document.createElement('button');
        button.textContent = 'Mở xác nhận';
        button.type = 'button';
        button.onclick = () => panel.querySelector('.nh-backup__actions .nh-backup__danger').click();
        table.caption = 'QA'; table.clickable = true;
        table.columns = [{ key: 'name', label: 'Mục', emphasis: true },
                         { key: 'action', label: 'Thao tác', render: () => button }];
        table.rows = [{name:'ZIP'}]; table.id = 'qa-table';
        table.addEventListener('nh-row-click', () => table.dataset.clicked = 'yes');
        panel.before(table); await table.updateComplete;
        return table.scrollWidth <= table.clientWidth;
    }""")
    assert await_table
    trigger = page.locator('#qa-table').get_by_role('button', name='Mở xác nhận')
    trigger.press('Enter')
    expect(cancel).to_be_focused()
    page.keyboard.press('Escape')
    expect(trigger).to_be_focused()
    assert not page.locator('#qa-table').get_attribute('data-clicked')
    page.locator('#qa-table').evaluate('table => table.remove()')
    assert backup_requests.count("apply") == 2
    test["disconnect"] = True
    opener.press("Enter")
    expect(cancel).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(status).to_contain_text("Mất xác nhận kết quả")
    expect(file_input).to_be_disabled()
    page.reload(wait_until="domcontentloaded")
    nav.get_by_role("button", name="Sao lưu", exact=True).click()
    expect(file_input).to_be_disabled()
    expect(panel).to_contain_text("Chưa xác minh trạng thái khôi phục")
    assert backup_requests.count("apply") == 3
    assert cache_controls == ["no-store"] * (len(backup_requests) - 1), cache_controls
    assert not errors, errors
    assert not unexpected, unexpected
    no_overflow()
    context.close()
    return {"width": width, "theme": theme, "root": root_size, "preview": preview_size,
            "targets_css_px": targets, "backup_requests": backup_requests, "page_errors": errors,
            "no_store_responses": len(cache_controls), "table_trigger": "PASS"}


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        results = [run(browser, width, theme) for width in (1440, 390, 320) for theme in ("light", "dark")]
        browser.close()
    report = {"chromium": browser.version, "configurations": results, "live_requests": 0,
              "scenario_summary": ["download", "invalid archive", "same-key mismatch", "scope/key/log copy",
                                   "destructive confirmation", "keyboard/focus", "partial browser failure",
                                   "browser-only retry", "unknown restore result locks down repeat"]}
    (OUT / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PASS: 6 Chromium configurations; all HTTP requests served by fixtures.")
