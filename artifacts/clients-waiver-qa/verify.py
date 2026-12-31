"""QA production bundle cho Clients: waiver, cuộn ngang và cột nhận diện dính."""
import json
import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
VERSION = json.loads((ROOT / "ui/package.json").read_text(encoding="utf-8"))["version"]
TYPES = ["TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"]


def make_state():
    templates = [
        {"id": f"tpl-{i}", "name": f"Cụm điều phối {i} cho tác vụ phân tích dài", "sort_order": i, "leg_ids": ["L-1"]}
        for i in range(8)
    ]
    clients = []
    for i in range(20):
        name = "zcode" if i == 0 else "aider" if i == 1 else f"client-{i:02d}"
        waived = ["VISION"] if i == 0 else []
        vision = None if i == 0 else ("tpl-1" if i in (1, 2, 3, 4) else None)
        clients.append({
            "id": f"c{i + 1}", "name": name, "token": f"secret-{i}", "token_masked": f"sk-••{i:04d}",
            "enabled": True, "is_internal": False, "unused_capabilities": waived,
            "assignments": {"TEXT_TOOL": "tpl-0", "VISION": vision,
                            "IMAGE": "tpl-2" if i % 2 else None, "VIDEO": "tpl-3" if i % 3 == 0 else None},
            "session_continuity": {}, "route_policy": {},
        })
    return {"version": 2, "templates": templates, "clients": clients}


state = make_state()
writes = []
bundle = {"errors": [], "results": {}}


def handle(route):
    req = route.request
    parsed = urlparse(req.url)
    pathname = parsed.path
    if req.method != "GET" and pathname != "/api/sse/ticket":
        writes.append({"method": req.method, "path": pathname, "body": req.post_data})
    if pathname == "/api/clients" and req.method == "GET":
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"clients": state["clients"]}))
    if pathname.startswith("/api/clients/") and req.method == "PATCH":
        cid = unquote(pathname.rsplit("/", 1)[1])
        body = json.loads(req.post_data or "{}")
        for client in state["clients"]:
            if client["id"] == cid:
                client.update(body)
                break
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"client": {"id": cid}}))
    if pathname == "/api/routing/state":
        return route.fulfill(status=200, content_type="application/json",
                             body=json.dumps({"version": state["version"], "templates": state["templates"], "clients": state["clients"]}))
    if pathname == "/api/routing/catalog":
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({
            "providers": [{"id": "p1", "status": "active"}],
            "legs": [{"id": "L-1", "provider_id": "p1", "name": "Leg đầy đủ", "model_id": "model-a", "enabled": True,
                      "capabilities": {t: {"supported": True, "mode": "allow"} for t in TYPES},
                      "credentials": [{"status": "active"}]}],
        }))
    if pathname == "/api/ui-users":
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"version": 1, "users": [], "client_owners": {}}))
    if pathname == "/api/antigravity/status":
        return route.fulfill(status=200, content_type="application/json", body="null")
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


GEOMETRY = """() => {
  const scroll = document.querySelector('.nh-clients-table-shell .nh-table__scroll');
  const row = scroll.querySelector('tbody tr');
  const cells = [...row.querySelectorAll('th,td')];
  const header = scroll.querySelector('thead th');
  const box = el => { const r = el.getBoundingClientRect(); return {x:r.x, y:r.y, right:r.right, bottom:r.bottom, width:r.width, height:r.height}; };
  const s = box(scroll);
  return {
    rowCount: scroll.querySelectorAll('tbody tr').length,
    scroll: {left: scroll.scrollLeft, top: scroll.scrollTop, width: scroll.clientWidth, height: scroll.clientHeight,
             scrollWidth: scroll.scrollWidth, scrollHeight: scroll.scrollHeight},
    box: s, first: box(cells[0]), second: box(cells[1]), header: box(header),
    firstPosition: getComputedStyle(cells[0]).position, headerPosition: getComputedStyle(header).position,
    bodyOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    headers: [...scroll.querySelectorAll('thead th')].map(el => el.textContent.trim()),
    firstRow: [...cells].map(el => el.textContent.trim().replace(/\\s+/g, ' ').slice(0, 130)),
  };
}"""

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    for width, height, theme in [(1440, 900, "light"), (1440, 900, "dark"), (1024, 768, "light"), (390, 844, "light")]:
        name = f"{width}-{theme}"
        state = make_state()
        writes.clear()
        page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme, has_touch=width < 640)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.route("http://nh-router.test/**", handle)
        page.goto("http://nh-router.test/#clients", wait_until="domcontentloaded")
        page.locator(".nh-clients-table-shell tbody tr").first.wait_for(state="visible")
        page.wait_for_function("() => !!document.querySelector('nh-assign-cell[client-id=\"c1\"][request-type=\"VISION\"] select')")
        before = page.evaluate(GEOMETRY)
        assert before["rowCount"] == 20
        assert "token" not in [h.lower() for h in before["headers"]], before["headers"]
        assert before["firstPosition"] == "sticky", before["firstPosition"]
        assert before["headerPosition"] == "sticky", before["headerPosition"]
        needs_hscroll = width < 1440
        if needs_hscroll:
            assert before["scroll"]["scrollWidth"] > before["scroll"]["width"] + 100, before["scroll"]
        else:
            assert before["scroll"]["scrollWidth"] <= before["scroll"]["width"] + 1, before["scroll"]
        assert before["scroll"]["scrollHeight"] > before["scroll"]["height"] + 100, before["scroll"]
        assert before["bodyOverflow"] <= 1, before["bodyOverflow"]
        badge = page.locator(".nh-version-badge").inner_text()
        assert f"v{VERSION}" in badge, badge

        page.locator(".nh-clients-table-shell .nh-table__scroll").evaluate(
            "(el, left) => { el.scrollLeft = left; el.scrollTop = 240; }", 320 if needs_hscroll else 0)
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        after = page.evaluate(GEOMETRY)
        assert abs(after["first"]["x"] - before["first"]["x"]) <= 1, (before["first"], after["first"])
        if needs_hscroll:
            assert after["second"]["x"] < before["second"]["x"] - 150, (before["second"], after["second"])
        assert abs(after["header"]["y"] - before["header"]["y"]) <= 1, (before["header"], after["header"])
        assert abs(after["header"]["x"] - before["header"]["x"]) <= 1, (before["header"], after["header"])
        note = page.locator(".nh-clients-gate-note").inner_text()
        assert "Request thuộc loại chưa nối trả lỗi ngay" in note, note
        page.screenshot(path=str(OUT / f"{name}-scrolled.png"), full_page=False)

        waived = page.locator('nh-assign-cell[client-id="c1"][request-type="VISION"] select')
        assert waived.input_value() == "__unused__"
        c1_hint = page.locator('nh-assign-cell[client-id="c1"][request-type="VISION"]').locator("xpath=following-sibling::div[contains(@class,'nh-assign-hint')]")
        assert c1_hint.count() == 0, c1_hint.all_inner_texts()
        assigned = page.locator('nh-assign-cell[client-id="c2"][request-type="VISION"] select')
        assigned_values = assigned.evaluate("el => [...el.options].map(o => o.value)")
        assert "__unused__" not in assigned_values, assigned_values

        if width == 1440 and theme == "light":
            warning_text = "Leg đã mở VISION — client chưa nối"
            warnings_before = page.locator("nh-screen-clients").inner_text().count(warning_text)
            assert warnings_before == 15, warnings_before
            unassigned = page.locator('nh-assign-cell[client-id="c6"][request-type="VISION"] select')
            assert "__unused__" in unassigned.evaluate("el => [...el.options].map(o => o.value)")
            c6_hint = page.locator('nh-assign-cell[client-id="c6"][request-type="VISION"]').locator("xpath=following-sibling::div[contains(@class,'nh-assign-hint')]")
            assert c6_hint.count() > 0, page.locator('nh-assign-cell[client-id="c6"][request-type="VISION"]').evaluate("el => el.parentElement.textContent")
            unassigned.select_option("__unused__")
            page.wait_for_function(
                "() => {\n"
                "  const cell = document.querySelector('nh-assign-cell[client-id=\"c6\"][request-type=\"VISION\"]');\n"
                "  const select = cell && cell.querySelector('select');\n"
                "  return select && select.value === '__unused__' && !cell.parentElement.querySelector(':scope > .nh-assign-hint');\n"
                "}")
            assert any(w["method"] == "PATCH" and w["path"] == "/api/clients/c6"
                       and json.loads(w["body"]) == {"unused_capabilities": ["VISION"]} for w in writes), writes
            assert page.locator('nh-assign-cell[client-id="c6"][request-type="VISION"] select').input_value() == "__unused__"
            after_warning = page.locator("nh-screen-clients").inner_text().count(warning_text)
            assert after_warning == warnings_before - 1, (warnings_before, after_warning)
            # Trả lại đầu bảng để ảnh chụp đầu-nguồn rõ lỗi/không lỗi.
            page.locator(".nh-clients-table-shell .nh-table__scroll").evaluate("el => { el.scrollLeft = 0; el.scrollTop = 0; }")
            page.locator("nh-screen-clients h1, nh-screen-clients h2").first.scroll_into_view_if_needed()
            page.screenshot(path=str(OUT / f"{name}-top.png"), full_page=False)
        bundle["results"][name] = {"before": before, "after": after, "badge": badge,
                                   "warnings_before": warnings_before if width == 1440 and theme == "light" else None,
                                   "writes": len(writes), "console_errors": errors}
        assert not errors, errors
        page.close()
    browser.close()

(OUT / "results.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"version": VERSION, "writes": writes, "configs": list(bundle["results"])}, ensure_ascii=False))
