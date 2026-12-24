const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const { version } = require("../../ui/package.json");
const root = path.resolve(__dirname, "../..");
const phase = process.argv[2] || "after";
const templates = [{ id: "t1", name: "hermes", sort_order: 0, leg_ids: ["L1"] }];
const longId = "cred-7e4ca772e6e7-0123456789-abcdefghijklmnopqrstuvwxyz";
const credentials = [
  { id: longId, label: "dsh", status: "active" },
  { id: "cred-second", label: "Key phụ", status: "active" },
];
const catalog = { providers: [{ id: "p1", name: "OmniAi", status: "active" }], legs: [{
  id: "L1", name: "dsh", provider_id: "p1", model_id: "gpt-6.3-astra", enabled: true,
  capabilities: {}, error_script: {}, credentials,
}] };
const results = [];
(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    for (const width of [1440, 390, 320]) for (const theme of ["light", "dark"]) for (const draft of [false, true]) {
      const name = `${width}-${theme}-${draft ? "draft" : "live"}`;
      const page = await browser.newPage({ viewport: { width, height: 1000 }, colorScheme: theme, hasTouch: width < 640 });
      const errors = [], writes = [];
      page.on("pageerror", error => errors.push(error.message));
      page.on("console", msg => { if (msg.type() === "error") errors.push(msg.text()); });
      await page.route("http://nh-router.test/**", async route => {
        const req = route.request(), url = new URL(req.url());
        const pathname = url.pathname;
        // SSE ticket là bootstrap của app shell, không phải thao tác ghi từ Inspector.
        if (req.method() !== "GET" && pathname !== "/api/sse/ticket") writes.push({ pathname, body: req.postDataJSON() });
        if (pathname === "/api/routing/catalog") return route.fulfill({ json: catalog });
        if (pathname.endsWith("/state")) return route.fulfill({ json: { version: 2, templates, clients: [] } });
        if (pathname === "/api/ui-users") return route.fulfill({ json: { version: 1, users: [], client_owners: {} } });
        if (pathname === "/health") return route.fulfill({ json: { status: "ok", version, routing_version: 2 } });
        if (pathname === "/api/model-checks/preview") {
          const body = req.postDataJSON();
          return route.fulfill({ json: { preview_id: "preview-1", source: body.source, revision: draft ? 3 : 2,
            request_count: 1, items: [{ order: 1, leg_id: "L1", model_id: "model-a", status: "queued" }] } });
        }
        if (pathname === "/api/model-checks" && req.method() === "POST")
          return route.fulfill({ status: 202, json: { id: "job-1", status: "running", total: 1, items: [] } });
        if (pathname === "/api/model-checks/job-1")
          return route.fulfill({ json: { id: "job-1", status: "completed", total: 1, completed_count: 1, passed: 1, failed: 0,
            items: [{ order: 1, leg_id: "L1", model_id: "model-a", status: "passed", safe_reply: "OK" }] } });
        if (pathname === "/api/events") return route.fulfill({ contentType: "text/event-stream", body: ": mock\n\n" });
        if (pathname.startsWith("/api/")) return route.fulfill({ json: [] });
        const file = path.join(root, "ui/dist", pathname === "/" ? "index.html" : pathname);
        const types = { ".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml" };
        return route.fulfill({ path: file, contentType: types[path.extname(file)] || "application/octet-stream" });
      });
      await page.goto("http://nh-router.test/#studio", { waitUntil: "domcontentloaded" });
      await page.locator("nh-screen-studio nh-leg-card").first().waitFor();
      if (phase !== "before") {
        assert.equal(await page.locator(".nh-version-badge").innerText(), `v${version} · r2`);
        assert.ok((await page.title()).startsWith(`NH Router v${version} —`));
      }
      await page.evaluate(async ({ draft, templates }) => {
        const el = document.querySelector("nh-screen-studio");
        await el.whenReady;
        if (draft) el.draft = { draft_id: "draft-1", base_version: 2, draft_revision: 3,
          changes_count: 1, summary_lines: ["Model thay đổi"], is_destructive: false, state: { templates, leg_overrides: {}, client_assignments: {} } };
        el.querySelector("nh-leg-card").dispatchEvent(new CustomEvent("nh-leg-select"));
        await el.updateComplete;
      }, { draft, templates });
      if (width < 640) await page.locator(".nh-studio-inspector-dock").click();
      await page.locator("#nh-inspector-tab-diagnostics").click();
      await page.locator('nh-button[label="Kiểm tra tất cả model…"] button').click();
      const setup = page.locator(".nh-studio-batch-check__setup");
      await setup.waitFor({ state: "visible" });
      await setup.scrollIntoViewIfNeeded();
      if (phase !== "before") await setup.screenshot({ path: path.join(__dirname, phase + "-" + name + ".png") });
      const geometry = await setup.evaluate(node => {
        const rect = el => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, right: r.right, bottom: r.bottom, width: r.width, height: r.height }; };
        const children = [...node.children].map(rect);
        const field = node.querySelector("label"), select = field.querySelector("select");
        return { box: rect(node), children, field: rect(field), select: rect(select), selectMin: getComputedStyle(select).minWidth };
      });
      const layout = await setup.evaluate(node => {
        const intro = node.querySelector('.nh-studio-batch-check__heading p');
         const close = node.querySelector(':scope > nh-button .nh-button');
        const heading = intro.parentElement;
        const introBox = intro.getBoundingClientRect(), closeBox = close.getBoundingClientRect();
        const font = el => {
          const style = getComputedStyle(el);
          return [style.fontFamily, style.fontSize, style.fontWeight, style.lineHeight];
        };
        const range = document.createRange();
        range.selectNodeContents(intro);
        const select = node.querySelector('select');
        return {
          introLines: range.getClientRects().length,
          introFullWidth: introBox.width >= heading.clientWidth - 1,
             closeOnOwnRow: Boolean(close) && closeBox.top >= introBox.bottom - 1 && closeBox.bottom <= node.getBoundingClientRect().bottom + 1,
          closeHeight: closeBox.height,
          chainFont: font(document.querySelector('.nh-inspector-select')),
          selectFonts: [...node.querySelectorAll('select, option')].map(font),
        };
      });
      if (width === 1440 && theme === "light" && !draft) {
        await page.locator("#nh-studio-inspector-panel").screenshot({ path: path.join(__dirname, phase + "-inspector.png") });
      }
      const faults = [];
      for (let i = 1; i < geometry.children.length; i++) {
        if (geometry.children[i].y < geometry.children[i - 1].bottom - 1) faults.push("Các trường/hướng dẫn chồng hàng");
      }
      if (geometry.select.right > geometry.field.right + 1) faults.push("Select tràn khỏi trường Credential");
      for (const child of geometry.children) {
        if (child.right > geometry.box.right + 1) faults.push("Nội dung tràn khỏi setup");
      }
      results.push({ name, geometry, layout, faults });
      if (faults.length) {
        if (phase === "before") { console.log(JSON.stringify(results, null, 2)); assert.fail(faults.join("; ")); }
        assert.fail(name + ": " + faults.join("; "));
      }
      if (phase !== "before") {
        const problems = [];
        if (!layout.introFullWidth || !layout.closeOnOwnRow || layout.introLines > 2) problems.push('Phần hướng dẫn bị nút đóng ép bẻ dòng');
        if (layout.selectFonts.some(font => JSON.stringify(font) !== JSON.stringify(layout.chainFont))) problems.push('Font của select hoặc option khác dropdown Dây');
        assert.deepEqual(problems, [], name + ': ' + JSON.stringify(layout));
        if (width < 640) assert.ok(layout.closeHeight >= 44, 'Vùng chạm nút Đóng phải cao ít nhất 44px');
        await setup.getByRole('button', { name: /Đóng thiết lập kiểm tra/ }).click();
        await setup.waitFor({ state: 'detached' });
        await page.locator('nh-button[label="Kiểm tra tất cả model…"] button').click();
      }
      const credential = setup.getByLabel("Credential");
      await credential.selectOption("cred-second");
      await credential.focus();
      await page.keyboard.press("Tab");
      if (draft) {
        assert.equal(await setup.getByLabel("Cấu hình kiểm tra").evaluate(el => el === document.activeElement), true);
        await page.keyboard.press("Tab");
      }
      assert.equal(await setup.locator('nh-button[label="Xem trước tất cả model"] button').evaluate(el => el === document.activeElement), true);
      assert.equal(writes.length, 0, "Không gọi API khi chỉ đổi select: " + JSON.stringify(writes));
      await page.keyboard.press("Enter");
      await page.locator('nh-button[label="Bắt đầu kiểm tra 1 mục"] button').waitFor();
      assert.equal(writes[0].body.cred_id, "cred-second");
      assert.equal(writes[0].body.source, draft ? "draft" : "live");
      await page.locator('nh-button[label="Bắt đầu kiểm tra 1 mục"] button').click();
      await page.getByText(/Đã xong 1\/1/).waitFor();
      assert.equal(writes.length, 2);
      assert.equal(errors.length, 0, errors.join("\n"));
      assert.equal(await page.locator("nh-toast .nh-toast").count(), 0);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      await page.close();
    }
  } finally {
    fs.writeFileSync(path.join(__dirname, phase + "-results.json"), JSON.stringify(results, null, 2));
    await browser.close();
  }
  console.log("PASS: " + results.length + " cấu hình; bố cục, keyboard, preview và job không lỗi.");
})().catch(error => { console.error(error); process.exitCode = 1; });
