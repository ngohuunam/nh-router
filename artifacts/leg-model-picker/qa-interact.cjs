const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("C:\\Users\\ngohu\\AppData\\Roaming\\npm\\node_modules\\playwright");

const root = __dirname;
const url = (file, query = "") => pathToFileURL(path.join(root, file)).href + query;
const errors = [];

function watch(page, label) {
  page.on("console", (msg) => { if (msg.type() === "error") errors.push(`${label}: ${msg.text()}`); });
  page.on("pageerror", (error) => errors.push(`${label}: ${error.message}`));
}

async function text(page, selector) {
  return (await page.locator(selector).innerText()).trim();
}

async function aTests(browser) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  watch(page, "A");
  await page.goto(url("huong-a-combobox.html"), { waitUntil: "load" });
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3");
  assert.equal(await page.locator("#modelPicker").isVisible(), false);
  assert.equal(await page.locator("#draftNotice").isVisible(), false);

  await page.locator("#modelTrigger").click();
  assert.equal(await page.locator("#modelPicker").isVisible(), true);
  assert.equal(await page.evaluate(() => document.activeElement.id), "modelSearch");
  assert.equal(await page.locator(".picker-option").count(), 12);

  await page.locator("#modelSearch").fill("muse");
  assert.equal(await page.locator(".picker-option").count(), 1);
  await page.keyboard.press("Enter");
  assert.equal(await text(page, "#currentModelName"), "Muse Ember 1.1");
  assert.equal(await text(page, "#currentModelId"), "meta/muse-ember-1.1:free");
  assert.equal(await page.locator("#modelPicker").isVisible(), false);
  assert.equal(await page.locator("#draftNotice").isVisible(), true);
  assert.equal(await page.evaluate(() => document.activeElement.id), "modelTrigger");
  assert.match(await text(page, "#toast"), /Muse Ember 1\.1.*mô phỏng/);

  await page.locator("#undoBtn").click();
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3");
  assert.equal(await page.locator("#draftNotice").isVisible(), false);
  assert.match(await text(page, "#toast"), /Đã hoàn tác/);

  await page.keyboard.press("/");
  assert.equal(await page.locator("#modelPicker").isVisible(), true);
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#modelPicker").isVisible(), false);
  assert.equal(await page.evaluate(() => document.activeElement.id), "modelTrigger");

  await page.locator("#modelTrigger").click();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  assert.equal(await text(page, "#currentModelName"), "GLM Latest");
  assert.equal(await text(page, "#currentModelId"), "~z-ai/glm-latest:free");
  await page.locator("#undoBtn").click();

  await page.locator("#modelTrigger").click();
  await page.locator("#modelSearch").fill("khong-co-model-nay");
  assert.equal(await page.locator(".picker-option").count(), 0);
  assert.match(await text(page, "#modelListbox"), /Không tìm thấy model/);
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("#modelPicker").isVisible(), true);
  await page.keyboard.press("Escape");

  await page.locator("#modelTrigger").click();
  await page.mouse.click(500, 600);
  assert.equal(await page.locator("#modelPicker").isVisible(), false);

  await page.locator("#tab-limits").click();
  assert.equal(await page.locator("#panel-limits").isVisible(), true);
  assert.equal(await page.locator("#panel-gates").isVisible(), false);
  await page.locator("#tab-limits").focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.evaluate(() => document.activeElement.id), "tab-diagnostics");
  await page.close();
  console.log("A: interactions PASS");
}

async function bTests(browser) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  watch(page, "B");
  await page.goto(url("huong-b-modal.html"), { waitUntil: "load" });
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3");
  await page.locator("#openModelDialog").click();
  await page.waitForTimeout(220);
  assert.equal(await page.locator("#modelDialog").evaluate((node) => node.open), true);
  assert.equal(await page.locator("#dialogApply").isDisabled(), true);
  assert.equal(await page.locator(".dialog-option").count(), 12);
  assert.equal(await text(page, "#detailName"), "GLM 5.3");

  await page.locator('.dialog-option[data-id="meta/muse-ember-1.1:free"]').click();
  assert.equal(await text(page, "#detailName"), "Muse Ember 1.1");
  assert.equal(await text(page, "#detailNewId"), "meta/muse-ember-1.1:free");
  assert.equal(await page.locator("#dialogApply").isDisabled(), false);
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3", "chưa áp dụng trước khi bấm Dùng model này");
  assert.match(await text(page, "#dialogHint"), /Chưa áp dụng/);
  await page.locator("#dialogCancel").click();
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#modelDialog").evaluate((node) => node.open), false);
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3");
  assert.equal(await page.locator("#draftNotice").isVisible(), false);

  await page.locator("#openModelDialog").click();
  await page.waitForTimeout(220);
  assert.equal(await text(page, "#detailName"), "GLM 5.3", "mở lại phải reset lựa chọn xem trước");
  assert.equal(await page.locator("#dialogApply").isDisabled(), true);
  await page.locator('.dialog-option[data-id="deepseek/deepseek-v4.1-flash:free"]').click();
  await page.locator("#dialogApply").click();
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#modelDialog").evaluate((node) => node.open), false);
  assert.equal(await text(page, "#currentModelName"), "DeepSeek V4.1 Flash");
  assert.equal(await text(page, "#currentModelId"), "deepseek/deepseek-v4.1-flash:free");
  assert.equal(await page.locator("#draftNotice").isVisible(), true);
  assert.match(await text(page, "#toast"), /DeepSeek V4\.1 Flash.*mô phỏng/);

  await page.locator("#undoBtn").click();
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3");
  await page.locator("#openModelDialog").click();
  await page.waitForTimeout(220);
  await page.locator("#dialogSearch").fill("qwen");
  assert.equal(await page.locator(".dialog-option").count(), 2);
  assert.match(await text(page, "#dialogCount"), /2\/12/);
  await page.locator('.dialog-option[data-id="qwen/qwen3.7-flash:free"]').click();
  assert.equal(await text(page, "#detailName"), "Qwen3.7 Flash");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#modelDialog").evaluate((node) => node.open), false);
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3", "Esc không áp dụng bản xem trước");

  await page.locator("#openModelDialog").click();
  await page.waitForTimeout(220);
  const first = page.locator(".dialog-option").first();
  await first.focus();
  await page.keyboard.press("ArrowDown");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.id), "~z-ai/glm-latest:free");
  await page.keyboard.press("Enter");
  assert.equal(await text(page, "#detailName"), "GLM Latest");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.id), "~z-ai/glm-latest:free", "focus giữ trên option sau khi render lại");
  await page.locator("#dialogCancel").click();
  await page.close();
  console.log("B: interactions PASS");
}

async function cTests(browser) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  watch(page, "C");
  await page.goto(url("huong-c-gan-day.html"), { waitUntil: "load" });
  assert.equal(await page.locator(".quick-model").count(), 3);
  assert.deepEqual(await page.locator(".quick-model").allInnerTexts().then((items) => items.map((item) => item.replace(/\s+/g, " ").trim())), ["Z GLM Latest", "M Muse Ember", "D DeepSeek V4.1"]);
  assert.equal(await page.locator("#allModelsPanel").isVisible(), false);
  assert.equal(await page.locator("#toggleAllModels").getAttribute("aria-expanded"), "false");

  await page.locator(".quick-model").first().click();
  assert.equal(await text(page, "#currentModelName"), "GLM Latest");
  assert.equal(await page.locator("#draftNotice").isVisible(), true);
  assert.equal(await page.locator(".quick-model").count(), 2, "model hiện tại không lặp lại trong Gần đây");
  await page.locator("#undoBtn").click();
  assert.equal(await text(page, "#currentModelName"), "GLM 5.3");
  assert.equal(await page.locator(".quick-model").count(), 3);

  await page.locator("#toggleAllModels").click();
  assert.equal(await page.locator("#allModelsPanel").isVisible(), true);
  assert.equal(await page.locator("#toggleAllModels").getAttribute("aria-expanded"), "true");
  assert.equal(await page.locator(".c-option").count(), 12);
  await page.locator("#cSearch").fill("deep");
  assert.equal(await page.locator(".c-option").count(), 1);
  await page.locator(".c-option").first().click();
  assert.equal(await text(page, "#currentModelName"), "DeepSeek V4.1 Flash");
  assert.equal(await text(page, "#currentModelId"), "deepseek/deepseek-v4.1-flash:free");
  assert.equal(await page.locator("#allModelsPanel").isVisible(), false);
  assert.equal(await page.evaluate(() => document.activeElement.id), "toggleAllModels");
  await page.locator("#undoBtn").click();

  await page.locator("#toggleAllModels").click();
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#allModelsPanel").isVisible(), false);
  assert.equal(await page.evaluate(() => document.activeElement.id), "toggleAllModels");

  await page.locator("#toggleAllModels").click();
  await page.locator("#closeAllModels").click();
  assert.equal(await page.locator("#allModelsPanel").isVisible(), false);
  assert.equal(await page.evaluate(() => document.activeElement.id), "toggleAllModels");

  await page.locator("#toggleAllModels").click();
  await page.mouse.click(500, 600);
  assert.equal(await page.locator("#allModelsPanel").isVisible(), false);

  await page.locator("#toggleAllModels").click();
  await page.locator("#cSearch").fill("qwen");
  const options = page.locator(".c-option");
  assert.equal(await options.count(), 2);
  await options.first().focus();
  await page.keyboard.press("ArrowDown");
  assert.equal(await page.evaluate(() => document.activeElement.dataset.id), "qwen/qwen4-35b-a3b:free");
  await page.keyboard.press("Enter");
  assert.equal(await text(page, "#currentModelName"), "Qwen4 35B A3B");
  await page.close();
  console.log("C: interactions PASS");
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    await aTests(browser);
    await bTests(browser);
    await cTests(browser);
  } finally {
    await browser.close();
  }
  if (errors.length) {
    console.error("CONSOLE/PAGE ERRORS", JSON.stringify(errors, null, 2));
    process.exitCode = 1;
  } else {
    console.log("ALL INTERACTIONS PASS · NO CONSOLE/PAGE ERRORS");
  }
})();
