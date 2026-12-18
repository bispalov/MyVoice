#!/usr/bin/env python3
"""Тесты «Мій голос» v16: запрет масштаба жестом как в SeeColor. v15 ставил touch-action только на html —
на телефоне пользователя щипок всё равно масштабировал (у кнопок touch-action:manipulation разрешает щипок,
«Принудительное масштабирование» Chrome отменяет user-scalable=no). Теперь pan-x pan-y на всех элементах и
отмена самого жеста: touchmove с 2+ касаниями, gesturestart/gesturechange, Ctrl+колесо. Запуск как test_v1.py."""
import sys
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
TOUCH = """(([sel,n])=>{const el=document.querySelector(sel)||document.body,r=el.getBoundingClientRect();
  const t=i=>new Touch({identifier:i,target:el,clientX:r.left+10+i*40,clientY:r.top+10});
  const ts=[...Array(n)].map((_,i)=>t(i));
  const e=new TouchEvent('touchmove',{touches:ts,targetTouches:ts,changedTouches:ts,cancelable:true,bubbles:true});
  el.dispatchEvent(e);return e.defaultPrevented})"""
with sync_playwright() as p:
    b = p.chromium.launch()
    c = b.new_context(viewport={'width': 360, 'height': 640}, service_workers='block', has_touch=True, is_mobile=True)
    c.add_init_script(INIT); pg = c.new_page(); pg.set_default_timeout(6000)
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL); pg.wait_for_timeout(400)
    check('html class nozoom', pg.evaluate("document.documentElement.classList.contains('nozoom')"))
    for sel in ['html', 'body', '#main', '#main .tile', '#bar button', 'header button', '#quick button']:
        ta = pg.evaluate(f"(()=>{{const e=document.querySelector({sel!r});return e?getComputedStyle(e).touchAction:'none-el'}})()")
        check(f'touch-action {sel}', ta == 'pan-x pan-y', ta)
    for sel in ['#main', '#main .tile', '#bar button']:
        check(f'two-finger move cancelled on {sel}', pg.evaluate(TOUCH, [sel, 2]))
        check(f'one-finger move not cancelled on {sel}', not pg.evaluate(TOUCH, [sel, 1]))
    check('gesturestart cancelled', pg.evaluate("(()=>{const e=new Event('gesturestart',{cancelable:true,bubbles:true});document.body.dispatchEvent(e);return e.defaultPrevented})()"))
    check('gesturechange cancelled', pg.evaluate("(()=>{const e=new Event('gesturechange',{cancelable:true,bubbles:true});document.body.dispatchEvent(e);return e.defaultPrevented})()"))
    check('ctrl+wheel cancelled', pg.evaluate("(()=>{const e=new WheelEvent('wheel',{deltaY:100,ctrlKey:true,cancelable:true,bubbles:true});document.body.dispatchEvent(e);return e.defaultPrevented})()"))
    check('plain wheel not cancelled', not pg.evaluate("(()=>{const e=new WheelEvent('wheel',{deltaY:100,cancelable:true,bubbles:true});document.body.dispatchEvent(e);return e.defaultPrevented})()"))
    # окна и другие экраны: правило действует и там
    pg.evaluate("$('#typeBtn').click()"); pg.wait_for_timeout(200)
    check('touch-action keyboard key', pg.evaluate("getComputedStyle($('.tykb')).touchAction") == 'pan-x pan-y')
    pg.evaluate("typeOn=false;path=[];render();cardOpen()")
    check('touch-action card', pg.evaluate("getComputedStyle($('#card')).touchAction") == 'pan-x pan-y')
    check('two-finger on card cancelled', pg.evaluate(TOUCH, ['#card', 2]))
    check('no errors', not errs, errs)
    c.close()

    # Настоящий щипок двумя пальцами (CDP Input.dispatchTouchEvent; синтезированные жесты в headless не работают).
    # control — без всех трёх защит (должен увеличиться, иначе тест ничего не проверяет);
    # force — без ограничения в viewport, как при «Принудительном масштабировании» Chrome: защищают touch-action и touchmove;
    # nocss — дополнительно без touch-action: защищает только отмена touchmove.
    def strip(kind):
        def h(route):
            r = route.fetch(); t = r.text()
            t = t.replace('maximum-scale=1,user-scalable=no,', '')
            if kind in ('control', 'nocss'):
                t = t.replace('.nozoom,.nozoom *{touch-action:pan-x pan-y}', '')
            if kind == 'control':
                t = t.replace("document.addEventListener('touchmove',e=>{if(e.touches&&e.touches.length>1&&e.cancelable)e.preventDefault()},{passive:false});", '')
            route.fulfill(response=r, body=t, headers={**r.headers, 'content-type': 'text/html; charset=utf-8'})
        return h
    def pinch(pg, cx, cy):
        cdp = pg.context.new_cdp_session(pg)
        P = lambda d: [{'x': cx - d, 'y': cy, 'id': 0}, {'x': cx + d, 'y': cy, 'id': 1}]
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': P(20)})
        for i in range(1, 16):
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': P(20 + i * 8)}); pg.wait_for_timeout(16)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}); pg.wait_for_timeout(500)
        return pg.evaluate('visualViewport.scale')
    for kind in ['app', 'force', 'nocss', 'control']:
        for (w, hg) in [(360, 640), (277, 492)]:
            for (x, y, where) in [(w // 2, hg // 2, 'tiles'), (w // 2, hg - 30, 'bar')]:
                c = b.new_context(viewport={'width': w, 'height': hg}, service_workers='block', has_touch=True, is_mobile=True)
                c.add_init_script(INIT); pg = c.new_page(); pg.set_default_timeout(6000)
                if kind != 'app': pg.route('**/index.html', strip(kind))
                pg.goto(URL); pg.wait_for_timeout(400)
                sc = pinch(pg, x, y)
                if kind == 'control': check(f'control zooms {where} {w}', sc > 1.5, sc)
                else: check(f'no pinch zoom {kind} {where} {w}', abs(sc - 1) < 0.01, sc)
                c.close()
    b.close()
print(f'OK {OK}  FAIL {FAIL}')
sys.exit(1 if FAIL else 0)
