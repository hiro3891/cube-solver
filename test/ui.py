import subprocess, time, os, sys
from playwright.sync_api import sync_playwright
srv = subprocess.Popen('gunicorn app:app --workers 1 --threads 4 --timeout 120 -b 127.0.0.1:5055', shell=True,
                       stdout=subprocess.DEVNULL, stderr=open('/tmp/g.log', 'w'), preexec_fn=os.setsid)
time.sleep(4)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1280, 'height': 900}, accept_downloads=True)
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: m.type == 'error' and errs.append(m.text))
        pg.goto('http://127.0.0.1:5055/'); pg.wait_for_selector('#cube[src]')
        def idle():
            pg.wait_for_timeout(150); pg.wait_for_function('pending === 0'); pg.wait_for_timeout(100)
        def act(sel): pg.click(sel); idle()
        def cells(): return pg.evaluate('info.cells.join()')
        solved = cells()
        pg.keyboard.press('r'); idle(); after = cells(); assert after != solved
        pg.keyboard.press('Shift+R'); idle(); assert cells() == solved
        act('[data-move="U2"]'); act('#undo'); assert cells() == solved
        # はじき: 正面の右列を上へ
        def pt(pos):
            x, y = pg.evaluate("1") and __import__('render')._camera(pos, -35, 28)[:2]
            bx = pg.locator('#cube').bounding_box(); k = bx['width'] / 1280
            (cx, cy), s = __import__('render').MAIN_AT
            return bx['x'] + (cx + x * s) * k, bx['y'] + (cy - y * s) * k
        def flick(a, c):
            pg.mouse.move(*a); pg.mouse.down(); pg.mouse.move(*c, steps=8); pg.mouse.up(); idle()
        flick(pt((1, 0, 1.5)), pt((1, 1.2, 1.5))); assert cells() == after, 'flick R'
        act('#undo')
        bx = pg.locator('#cube').bounding_box()
        v = pg.evaluate("document.querySelector('#cube').src")
        flick((bx['x'] + 30, bx['y'] + bx['height'] - 80), (bx['x'] + 230, bx['y'] + bx['height'] - 80))
        assert pg.evaluate("document.querySelector('#cube').src") != v and cells() == solved
        act('[data-act=reset_view]'); pg.screenshot(path='/tmp/w1.png', full_page=True)
        act('[data-act=random]'); start = cells()
        pg.click('[data-act=solve]'); idle(); total = pg.evaluate('info.total'); assert total > 0
        act('#next'); assert pg.evaluate('info.index') == 1
        act('#prev'); assert cells() == start
        pg.screenshot(path='/tmp/w2.png')
        pg.select_option('#speed', 'はやい'); idle()
        pg.click('#play'); pg.wait_for_function('info.index === info.total', timeout=60000); idle(); assert cells() == solved
        act('#rewind'); assert cells() == start
        pg.click('#openEditor'); pg.screenshot(path='/tmp/w3.png'); pg.click('#clearNet'); pg.click('#okNet'); idle()
        assert pg.inner_text('#editError'); pg.click('#closeNet')
        pg.click('#openEditor'); pg.click('#okNet'); idle(); assert not pg.locator('#editor').is_visible() and cells() == start
        with pg.expect_download(timeout=180000) as d:
            pg.click('#video')
        d.value.save_as('/tmp/web.mp4'); print('video', os.path.getsize('/tmp/web.mp4'))
        pg.set_viewport_size({'width': 390, 'height': 800}); pg.wait_for_timeout(300); pg.screenshot(path='/tmp/w4.png')
        print('errors', errs); b.close()
finally:
    os.killpg(srv.pid, 15)
