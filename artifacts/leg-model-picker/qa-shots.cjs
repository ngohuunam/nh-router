const { chromium } = require("C:\\Users\\ngohu\\AppData\\Roaming\\npm\\node_modules\\playwright");
const path = require("node:path");
const fs = require("node:fs");
const { pathToFileURL } = require("node:url");

const root = __dirname;
const shots = path.join(root, "screens");
fs.mkdirSync(shots, { recursive: true });

const cases = [
  ["a", "huong-a-combobox.html"],
  ["b", "huong-b-modal.html"],
  ["c", "huong-c-gan-day.html"]
];

(async () => {
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  for (const [key, file] of cases) {
    const desktop = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
    desktop.on("console", (msg) => { if (msg.type() === "error") errors.push(`${key} desktop console: ${msg.text()}`); });
    desktop.on("pageerror", (err) => errors.push(`${key} desktop pageerror: ${err.message}`));
    const baseUrl = pathToFileURL(path.join(root, file)).href;
    await desktop.goto(baseUrl, { waitUntil: "load" });
    await desktop.screenshot({ path: path.join(shots, `${key}-desktop-base.png`) });
    const overflow = await desktop.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }));
    console.log(key, "desktop base overflow", JSON.stringify(overflow));
    await desktop.goto(`${baseUrl}?open=1`, { waitUntil: "load" });
    await desktop.waitForTimeout(250);
    await desktop.screenshot({ path: path.join(shots, `${key}-desktop-open.png`) });
    await desktop.close();

    const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    mobile.on("console", (msg) => { if (msg.type() === "error") errors.push(`${key} mobile console: ${msg.text()}`); });
    mobile.on("pageerror", (err) => errors.push(`${key} mobile pageerror: ${err.message}`));
    await mobile.goto(`${baseUrl}?open=1`, { waitUntil: "load" });
    await mobile.waitForTimeout(250);
    await mobile.screenshot({ path: path.join(shots, `${key}-mobile-open.png`) });
    const mobileOverflow = await mobile.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }));
    console.log(key, "mobile open overflow", JSON.stringify(mobileOverflow));
    await mobile.close();
  }
  await browser.close();
  if (errors.length) {
    console.log("ERRORS", JSON.stringify(errors, null, 2));
    process.exitCode = 1;
  } else {
    console.log("NO CONSOLE/PAGE ERRORS");
  }
})();
