const path = require('node:path');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '../..');
const templates = [{ id: 't1', name: 'hermes', sort_order: 0, leg_ids: ['L1'] }];
const catalog = { providers: [{ id: 'p1', name: 'OmniAi', status: 'active' }], legs: [{ id: 'L1', name: 'free', provider_id: 'p1', model_id: 'gpt-6.2-sol', enabled: true, capabilities: {}, error_script: {}, credentials: [{ id: 'cred-02814fdb8bde', label: 'free', status: 'active' }] }] };
(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 346, height: 829 }, colorScheme: 'light', hasTouch: true });
  await page.route('http://nh-router.test/**', async route => {
    const req = route.request(); const url = new URL(req.url()); const pathname = url.pathname;
    if (pathname === '/api/routing/catalog') return route.fulfill({ json: catalog });
    if (pathname.endsWith('/state')) return route.fulfill({ json: { version: 2, templates, clients: [] } });
    if (pathname === '/api/ui-users') return route.fulfill({ json: { version: 1, users: [], client_owners: {} } });
    if (pathname === '/health') return route.fulfill({ json: { status: 'ok', version: '0.9.39', routing_version: 2 } });
    if (pathname === '/api/events') return route.fulfill({ contentType: 'text/event-stream', body: ': mock\n\n' });
    if (pathname.startsWith('/api/')) return route.fulfill({ json: [] });
    const file = path.join(root, 'ui/dist', pathname === '/' ? 'index.html' : pathname);
    const types = { '.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css' };
    return route.fulfill({ path: file, contentType: types[path.extname(file)] || 'application/octet-stream' });
  });
  await page.goto('http://nh-router.test/#studio', { waitUntil: 'domcontentloaded' });
  await page.locator('nh-screen-studio nh-leg-card').first().waitFor();
  await page.evaluate(async () => { const el = document.querySelector('nh-screen-studio'); await el.whenReady; el.querySelector('nh-leg-card').dispatchEvent(new CustomEvent('nh-leg-select')); await el.updateComplete; });
  await page.locator('.nh-studio-inspector-dock').click();
  await page.locator('#nh-inspector-tab-diagnostics').click();
  await page.locator('nh-button[label="Kiểm tra tất cả model…"] button').click();
  await page.locator('.nh-studio-batch-check__setup').waitFor();
  const out = await page.locator('.nh-studio-batch-check__setup').evaluate(node => {
    const heading = node.querySelector('.nh-studio-batch-check__heading');
    const intro = heading.querySelector('p');
    const host = heading.querySelector('nh-button');
    const inner = host?.querySelector('button');
    const pick = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return { tag: el.tagName, cls: el.className, x:r.x,y:r.y,w:r.width,h:r.height, display:s.display, grid:s.gridTemplateColumns, minW:s.minWidth, maxW:s.maxWidth, padding:s.padding, margin:s.margin, font:s.font, position:s.position }; };
    return { setup: pick(node), heading: pick(heading), intro: pick(intro), host: pick(host), inner: pick(inner), children:[...heading.children].map(pick), css:[...document.styleSheets].flatMap(sheet => { try { return [...sheet.cssRules].filter(r => r.cssText.includes('nh-studio-batch-check__heading')).map(r => r.cssText); } catch { return []; } }) };
  });
  console.log(JSON.stringify(out, null, 2));
  await browser.close();
})().catch(e => { console.error(e); process.exitCode=1; });
