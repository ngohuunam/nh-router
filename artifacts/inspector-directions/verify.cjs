const fs = require('fs');
const path = require('path');
const { chromium } = require('C:/Users/ngohu/.dsh/profiles/desktop/node_modules/playwright');

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  });
  const report = [];

  for (const id of ['a', 'b', 'c']) {
    const fileUrl = `file:///${path.join(__dirname, `dir-${id}.html`).replaceAll('\\', '/')}`;
    for (const width of [320, 341, 360, 375, 1440]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const errors = [];
      page.on('pageerror', (error) => errors.push(error.message));
      await page.goto(fileUrl);
      const size = await page.evaluate(() => {
        const panel = document.querySelector('.inspector').getBoundingClientRect();
        return {
          height: Math.round(panel.height),
          width: Math.round(panel.width),
          overflow: document.documentElement.scrollWidth > innerWidth,
        };
      });
      if (size.overflow) throw new Error(`${id} horizontal overflow at ${width}px`);

      if (width === 360) {
        await page.locator('.specimen').screenshot({ path: path.join(__dirname, `dir-${id}.png`) });
        if (id === 'c') await page.locator('summary').filter({ hasText: 'Cổng năng lực' }).click();
        const selectedGate = page.locator('.seg button[data-value=block]').first();
        await selectedGate.click();
        if (await selectedGate.getAttribute('aria-pressed') !== 'true') throw new Error('gate');
        await page.locator('[data-chain]').click();
        if (await page.locator('.status').getAttribute('data-state') !== 'off') throw new Error('chain scope');
        await page.locator('[data-chain]').click();
        await page.locator('[data-global]').click();
        if (!await page.locator('[data-chain]').isDisabled()) throw new Error('scope');
        if (id === 'b') {
          const gates = page.getByRole('tab', { name: 'Cổng' });
          const limits = page.getByRole('tab', { name: 'Giới hạn' });
          await gates.focus();
          await page.keyboard.press('ArrowRight');
          if (await limits.getAttribute('aria-selected') !== 'true') throw new Error('tab keyboard');
          await page.getByRole('tab', { name: 'Chẩn đoán' }).click();
        }
        if (id === 'c') await page.locator('summary').filter({ hasText: 'Key & chẩn đoán' }).click();
        await page.locator('[data-check]').click();
        if (!await page.locator('.result').isVisible()) throw new Error('result');
        await page.locator('[data-script]').click();
        if (!await page.locator('dialog').isVisible()) throw new Error('dialog');
        await page.keyboard.press('Escape');
        if (await page.locator('dialog').isVisible()) throw new Error('escape');
      }

      report.push({ id, width, ...size, errors });
      await page.close();
    }

    const mobile = await browser.newPage({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    await mobile.goto(fileUrl);
    const mobileResult = await mobile.evaluate(() => {
      const selectors = ['.switch', '.chain select', '.seg button'];
      const controls = selectors.flatMap((selector) => [...document.querySelectorAll(selector)]);
      return {
        overflow: document.documentElement.scrollWidth > innerWidth,
        undersized: controls.filter((control) => {
          const rect = control.getBoundingClientRect();
          return rect.width < 44 || rect.height < 44;
        }).length,
      };
    });
    if (mobileResult.overflow || mobileResult.undersized) {
      throw new Error(`${id} touch target or overflow failure: ${JSON.stringify(mobileResult)}`);
    }
    report.push({ id, width: 390, touch: true, ...mobileResult });
    await mobile.close();

    const panel = await browser.newPage({ viewport: { width: 360, height: 900 } });
    await panel.goto(fileUrl);
    if (id === 'b') {
      await panel.getByRole('tab', { name: 'Giới hạn' }).click();
      await panel.locator('.specimen').screenshot({ path: path.join(__dirname, 'dir-b-limits.png') });
      await panel.getByRole('tab', { name: 'Chẩn đoán' }).click();
      await panel.locator('.specimen').screenshot({ path: path.join(__dirname, 'dir-b-diag.png') });
    }
    if (id === 'c') {
      for (const summary of await panel.locator('summary').all()) await summary.click();
      await panel.locator('.specimen').screenshot({ path: path.join(__dirname, 'dir-c-open.png') });
    }
    if (id === 'a') {
      await panel.locator('[data-check]').click();
      await panel.locator('[data-script]').click();
      await panel.locator('.script-dialog').screenshot({ path: path.join(__dirname, 'dir-a-dialog.png') });
    }
    await panel.close();
  }

  await browser.close();
  fs.writeFileSync(path.join(__dirname, 'verification.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
