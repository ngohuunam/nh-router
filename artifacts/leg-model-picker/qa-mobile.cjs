const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("C:\\Users\\ngohu\\AppData\\Roaming\\npm\\node_modules\\playwright");

const root = __dirname;
const fileUrl = (file) => pathToFileURL(path.join(root, file)).href;

(async () => {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 375, height: 812 },
    isMobile: true,
    hasTouch: true,
    deviceScaleFactor: 1
  });
  const cases = [
    ["A", "huong-a-combobox.html", ".picker-option"],
    ["B", "huong-b-modal.html", ".dialog-option"],
    ["C", "huong-c-gan-day.html", ".quick-model"]
  ];
  const problems = [];
  for (const [name, file, target] of cases) {
    const page = await context.newPage();
    page.on("console", (msg) => { if (msg.type() === "error") problems.push(`${name}: ${msg.text()}`); });
    page.on("pageerror", (error) => problems.push(`${name}: ${error.message}`));
    await page.goto(`${fileUrl(file)}?open=1`, { waitUntil: "load" });
    await page.waitForTimeout(220);
    const result = await page.evaluate((selector) => {
      const node = document.querySelector(selector);
      const rect = node ? node.getBoundingClientRect() : null;
      return {
        innerWidth: window.innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
        innerHeight: window.innerHeight,
        targetHeight: rect ? Math.round(rect.height) : 0,
        coarse: window.matchMedia("(pointer: coarse)").matches
      };
    }, target);
    console.log(name, JSON.stringify(result));
    assert.equal(result.scrollWidth, result.innerWidth, `${name}: tràn ngang 375px`);
    assert.ok(result.targetHeight >= 44, `${name}: vùng chạm ${target} dưới 44px`);
    await page.screenshot({ path: path.join(root, "screens", `${name.toLowerCase()}-mobile-375-open.png`) });
    await page.close();
  }
  await context.close();
  await browser.close();
  assert.deepEqual(problems, [], "console/page errors");
  console.log("MOBILE 375px PASS");
})();
