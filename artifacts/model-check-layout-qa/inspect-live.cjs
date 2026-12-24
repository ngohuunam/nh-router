const { chromium } = require('playwright');
(async () => {
 const browser=await chromium.launch({headless:true});
 const page=await browser.newPage({viewport:{width:346,height:829}, colorScheme:'light', hasTouch:true});
 await page.goto('http://127.0.0.1:8000/#studio', {waitUntil:'domcontentloaded'});
 await page.locator('nh-screen-studio').waitFor({timeout:20000});
 await page.waitForTimeout(500);
 const card=page.locator('nh-screen-studio nh-leg-card').first(); await card.click();
 await page.locator('nh-button[label="Kiểm tra tất cả model…"]').click();
 await page.locator('.nh-studio-batch-check__setup').waitFor();
 const out=await page.locator('.nh-studio-batch-check__setup').evaluate(node=>{
 const h=node.querySelector('.nh-studio-batch-check__heading'), p=h.querySelector('p'), b=h.querySelector('nh-button'), s=node.querySelector('select');
 const f=e=>{const r=e.getBoundingClientRect(),c=getComputedStyle(e); return {tag:e.tagName,x:r.x,y:r.y,w:r.width,h:r.height,display:c.display,grid:c.gridTemplateColumns,flex:c.flexDirection,minW:c.minWidth,font:c.font}}; return {setup:f(node),heading:f(h),p:f(p),b:f(b),s:f(s), href:location.href, sheets:[...document.styleSheets].flatMap(x=>{try{return [...x.cssRules].filter(r=>r.cssText.includes('nh-studio-batch-check__heading')).map(r=>r.cssText)}catch{return[]}})};});
 console.log(JSON.stringify(out,null,2)); await page.screenshot({path:'artifacts/model-check-layout-qa/live-346.png',fullPage:true}); await browser.close();
})().catch(e=>{console.error(e);process.exitCode=1});
