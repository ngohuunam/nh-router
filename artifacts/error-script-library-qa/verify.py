import json
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent
with sync_playwright() as p:
    browser = p.chromium.launch()
    reports = []
    for width, theme in [(1440, 'light'), (1440, 'dark'), (390, 'light'), (390, 'dark')]:
        context = browser.new_context(viewport={'width': width, 'height': 1000}, color_scheme=theme, is_mobile=width == 390, has_touch=width == 390)
        page = context.new_page()
        errors, writes = [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        def guard(route):
            if route.request.url.endswith('/api/sse/ticket'):
                route.fulfill(status=200, content_type='application/json', body='{"ticket":"qa-no-live-stream"}')
            elif route.request.method not in ['GET', 'HEAD', 'OPTIONS']:
                writes.append(route.request.method + ' ' + route.request.url)
                route.abort()
            else:
                route.continue_()
        page.route('**/api/**', guard)
        page.goto('http://127.0.0.1:8000', wait_until='domcontentloaded')
        page.evaluate("document.documentElement.dataset.theme = '" + theme + "'")
        page.evaluate("document.querySelector('nh-app')._tab = 'providers'; document.querySelector('nh-app').requestUpdate()")
        # Navigation via the actual topbar works regardless of internal tab field naming.
        page.locator('nh-app').wait_for()
        nav = page.get_by_role('button', name='Providers', exact=True)
        if nav.count(): nav.click()
        page.wait_for_function("!!document.querySelector('nh-screen-providers')")
        page.locator('nh-screen-providers nh-button[label="+ Leg"]').first.click()
        page.locator('#leg-dlg dialog[open]').wait_for()
        page.evaluate("""() => {
          const screen = document.querySelector('nh-screen-providers');
          screen.legScriptDlgOpen = true;
          screen.requestUpdate();
        }""")
        editor = page.locator('nh-screen-providers nh-error-script-dialog')
        editor.locator('dialog[open]').wait_for()
        editor.locator('nh-segmented').first.get_by_role('radio').nth(2).click()
        page.wait_for_function("document.querySelector('nh-screen-providers nh-error-script-dialog')._draftPreset === 'fail_fast'")
        editor.get_by_label('Tên kịch bản riêng', exact=True).fill('QA riêng')
        editor.locator('[data-save-named]').click()
        assert 'Đã lưu' in editor.locator('.nh-esd__library [role="status"]').inner_text()
        editor.locator('[data-set-default]').click()
        assert 'Đã đặt mặc định' in editor.locator('.nh-esd__library [role="status"]').inner_text()
        assert editor.evaluate('(el) => el.open')
        editor.locator('[data-save-named]').click()
        assert 'đã tồn tại' in editor.locator('.nh-esd__library [role="status"]').inner_text()
        editor.get_by_label('Chọn kịch bản tên riêng', exact=True).select_option('0')
        assert editor.evaluate('(el) => el._draftPreset') == 'fail_fast'
        controls = editor.locator('.nh-esd__library').evaluate("""el => [...el.querySelectorAll('button,input,select')].map(x=>({tag:x.tagName,width:x.getBoundingClientRect().width,height:x.getBoundingClientRect().height}))""")
        overflow = editor.locator('dialog').evaluate('(el) => ({scroll: el.scrollWidth, width: el.clientWidth})')
        assert overflow['scroll'] <= overflow['width'] + 1, overflow
        if width == 390: assert all(x['height'] >= 44 for x in controls), controls
        editor.get_by_label('Tên kịch bản riêng', exact=True).focus()
        page.keyboard.press('Tab')
        assert page.evaluate("document.activeElement.matches('[data-save-named]')")
        editor.locator('dialog').screenshot(path=str(OUT / f'{width}-{theme}.png'))
        page.keyboard.press('Escape')
        assert editor.evaluate('(el) => el.open')  # closedby=none intentionally protects edits.
        editor.locator('nh-button[label="Hủy bỏ"]').click()
        page.wait_for_function("!document.querySelector('nh-screen-providers nh-error-script-dialog').open")
        page.keyboard.press('Escape')
        page.locator('nh-screen-providers nh-button[label="+ Leg"]').first.click()
        page.wait_for_function("document.querySelector('nh-screen-providers').legForm.error_script_preset === 'fail_fast'")
        before = page.evaluate("JSON.stringify(document.querySelector('nh-screen-providers').legForm.error_script)")
        page.reload(wait_until='domcontentloaded')
        nav = page.get_by_role('button', name='Providers', exact=True)
        if nav.count(): nav.click()
        page.locator('nh-screen-providers nh-button[label="+ Leg"]').first.click()
        page.wait_for_function("document.querySelector('nh-screen-providers').legForm.error_script_preset === 'fail_fast'")
        assert before == page.evaluate("JSON.stringify(document.querySelector('nh-screen-providers').legForm.error_script)")
        assert not errors, errors
        assert not writes, writes
        reports.append({'width': width, 'theme': theme, 'controls': controls, 'overflow': overflow, 'errors': errors, 'writes': writes})
        context.close()
    browser.close()
    (OUT / 'result.json').write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(reports, ensure_ascii=False))
