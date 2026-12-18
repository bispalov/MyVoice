#!/usr/bin/env python3
"""Тесты «Мій голос» v15: масштаб двумя пальцами и двойным касанием выключен (viewport + touch-action),
прокрутка длинных экранов работает (колесо и настоящие касания через CDP). Запуск как test_v1.py."""
import json, sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/MyVoice/'
URL = BASE + 'index.html'
OK = FAIL = 0
def check(n, c, x=''):
    global OK, FAIL
    if c: OK += 1
    else: FAIL += 1; print('FAIL:', n, x)

INIT = ("localStorage.setItem('mv.tour.seen',JSON.stringify({home:1,tiles:1,show:1,abc:1,type:1,pb:1}));"
        "Object.defineProperty(window,'speechSynthesis',{value:{speak:u=>{},cancel(){},getVoices:()=>[],speaking:false,pending:false,paused:false}});"
        "localStorage.setItem('mv.settings',JSON.stringify({profile:'words',size:'xl'}));localStorage.setItem('mv.lang','uk');")
def swipe(pg, x, y, dy):
    cdp = pg.context.new_cdp_session(pg)
    pts = lambda yy: [{'x': x, 'y': yy}]
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': pts(y)})
    for i in range(1, 11):
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': pts(y - dy * i / 10)})
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    pg.wait_for_timeout(500)

with sync_playwright() as p:
    b = p.chromium.launch()
    for (w, hg) in [(360, 640), (277, 492)]:
        c = b.new_context(viewport={'width': w, 'height': hg}, service_workers='block', has_touch=True, is_mobile=True)
        c.add_init_script(INIT); pg = c.new_page(); pg.set_default_timeout(6000)
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(URL); pg.wait_for_timeout(400)
        vp = pg.get_attribute('meta[name=viewport]', 'content')
        for part in ['width=device-width', 'initial-scale=1', 'maximum-scale=1', 'user-scalable=no', 'viewport-fit=cover']:
            check(f'viewport has {part} {w}', part in vp, vp)
        check(f'html touch-action {w}', pg.evaluate("getComputedStyle(document.documentElement).touchAction") == 'pan-x pan-y',
              pg.evaluate("getComputedStyle(document.documentElement).touchAction"))
        check(f'overscroll kept {w}', pg.evaluate("getComputedStyle(document.documentElement).overscrollBehaviorY") == 'none')
        # прокрутка главного экрана пальцем (крупные плитки — экран длинный)
        check(f'home is long {w}', pg.evaluate("$('#main').scrollHeight>$('#main').clientHeight+100"))
        m = pg.evaluate("(()=>{const r=$('#main').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height*0.7]})()")
        swipe(pg, m[0], m[1], 200)
        check(f'finger scroll home {w}', pg.evaluate("$('#main').scrollTop") > 50, pg.evaluate("$('#main').scrollTop"))
        check(f'no zoom after swipe {w}', abs(pg.evaluate("visualViewport.scale") - 1) < 0.01)
        # настройки и справка прокручиваются колесом
        pg.click('#settingsBtn'); pg.mouse.move(w / 2, hg / 2); pg.mouse.wheel(0, 600); pg.wait_for_timeout(300)
        check(f'settings scroll {w}', pg.evaluate("$('#sett').scrollTop") > 0 or pg.evaluate("$('#sett .modal')&&$('#sett .modal').scrollTop>0"))
        pg.click('#closeSettBtn')
        pg.click('#helpBtn'); pg.mouse.move(w / 2, hg / 2); pg.mouse.wheel(0, 600); pg.wait_for_timeout(300)
        check(f'help scroll {w}', pg.evaluate("$('#help').scrollTop") > 0)
        check(f'no errors {w}', not errs, errs)
        c.close()
    b.close()
print(f'OK {OK}  FAIL {FAIL}')
sys.exit(1 if FAIL else 0)
