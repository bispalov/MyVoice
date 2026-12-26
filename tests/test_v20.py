#!/usr/bin/env python3
"""Тесты «Мій голос» v20: единый стиль (DESIGN.md) — шапка в одну строку, «Размер текста», буквы клавиатур целиком в рамке,
«✕ Закрыть» в строке заголовка, узкие экраны; удержание, задержка и сканирование с новой шапкой. Запуск как test_v1.py."""
import json, sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/MyVoice/'
URL = BASE + 'index.html'
OK = FAIL = 0
def check(n, c, x=''):
    global OK, FAIL
    if c: OK += 1
    else: FAIL += 1; print('FAIL:', n, x)
INIT = ("localStorage.setItem('mv.tour.seen',JSON.stringify({home:1,tiles:1,show:1,abc:1,type:1,pb:1}));localStorage.setItem('mv.brw.seen','x');"
        "Object.defineProperty(window,'speechSynthesis',{value:{speak:u=>{},cancel(){},getVoices:()=>[],speaking:false,pending:false,paused:false}});")
errs = []
def page(b, L='ru', w=360, h=740, **extra):
    st = {'profile': 'words', 'level': 'L2', 'tyFirst': False, 'resume': False, 'resumeDef': 1}; st.update(extra)
    c = b.new_context(viewport={'width': w, 'height': h}, service_workers='block', has_touch=True, is_mobile=True)
    c.add_init_script(INIT + f"if(!sessionStorage.getItem('x')){{sessionStorage.setItem('x',1);localStorage.setItem('mv.settings',JSON.stringify({json.dumps(st)}));localStorage.setItem('mv.lang','{L}');}}")
    pg = c.new_page(); pg.set_default_timeout(6000); pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL); pg.wait_for_timeout(250); return pg
HEAD = "[...document.querySelectorAll('header button')].filter(b=>b.getClientRects().length).sort((a,b)=>{const p=a.getBoundingClientRect(),q=b.getBoundingClientRect();return Math.abs(p.top-q.top)>12?p.top-q.top:p.left-q.left}).map(b=>b.id).join()"
KEYS = """(()=>{const k=[...document.querySelectorAll('.letters .lt,.rows .lt,.pbl')].filter(b=>b.clientWidth);return {n:k.length,out:k.filter(b=>{const r=document.createRange();r.selectNodeContents(b.firstChild);const z=r.getBoundingClientRect(),q=b.getBoundingClientRect();return z.left<q.left+.9||z.right>q.right-.9||z.height*.75>q.height}).map(b=>b.textContent).join(''),max:Math.max(...k.map(b=>parseFloat(getComputedStyle(b).fontSize)))}})()"""
SIDE = "document.documentElement.scrollWidth>innerWidth||document.querySelector('#main').scrollWidth>document.querySelector('#main').clientWidth+1"
FS = "(q=>parseFloat(getComputedStyle(document.querySelector(q)).fontSize))"
ROWS = "new Set([...document.querySelectorAll('header button')].filter(b=>b.getClientRects().length).map(b=>Math.round(b.getBoundingClientRect().top))).size"

with sync_playwright() as p:
    b = p.chromium.launch()
    # шапка
    pg = page(b)
    check('home: logo, 🎤 ✏️ ⚙️ ❓, below «Писать» and «По буквам»', pg.evaluate(HEAD) == 'home,micBtn,gear,settingsBtn,helpBtn,typeBtn,abcBtn' and pg.is_visible('#home .logo') and not pg.is_visible('#ttl'), pg.evaluate(HEAD))
    pg.evaluate("say('Привет',true)"); check('phrase window over home: 🏠 is back', pg.is_visible('#home .ic'))
    pg.click('#home'); check('…and closes it', pg.evaluate("ov.style.display") == 'none' and pg.is_visible('#home .logo'))
    pg.evaluate("path=[tree.find(n=>n.c&&n.c.length)];render()")
    check('inside: one row 🏠 ⌨️ 👁 🎤 ⚙️ ❓', pg.evaluate(HEAD) == 'home,typeBtn,abcBtn,micBtn,settingsBtn,helpBtn' and pg.evaluate(ROWS) == 1, pg.evaluate(HEAD))
    check('section name at the top of the page', pg.inner_text('.crumb') == pg.evaluate("$('#ttl').textContent"))
    for q in ('#typeBtn', '#abcBtn', '#micBtn'):
        pg.click(q); pg.wait_for_timeout(200); check(f'{q}: one header row', pg.evaluate(ROWS) == 1)
    pg.click('#home')
    # размер текста
    check('text size: normal by default', pg.evaluate("settings.txt") == 'm' and pg.evaluate(FS + "('body')") == 20)
    pg.click('#settingsBtn'); pg.evaluate("settSet('home')"); pg.select_option('#setText', 'xl'); pg.wait_for_timeout(120)
    check('+30 %: applied at once and saved', abs(pg.evaluate(FS + "('body')") - 26) < .1 and pg.evaluate("JSON.parse(localStorage.getItem('mv.settings')).txt") == 'xl')
    pg.evaluate("settSet('main')"); check('shown in the group summary', 'Аа Очень крупный' in pg.inner_text('#sett .sg[data-g="home"]'))
    x = pg.locator('#sett .helphead button').bounding_box(); t = pg.locator('#sett .helphead h2').bounding_box()
    check('«✕ Закрыть» on the right, same row', pg.inner_text('#sett .helphead button') == '✕ Закрыть' and x['x'] >= t['x'] + t['width'] and x['y'] < t['y'] + t['height'])
    pg.click('#sett .helphead button'); pg.reload(); pg.wait_for_timeout(250)
    check('survives a restart', abs(pg.evaluate(FS + "('body')") - 26) < .1); pg.context.close()
    pg = page(b, txt='bad'); check('broken saved value → normal', pg.evaluate("settings.txt") == 'm'); pg.context.close()
    # буквы целиком в рамке; «Размер текста» на них не действует
    for w, h in ((240, 560), (277, 569), (360, 740), (740, 360)):
        for L in ('uk', 'en'):
            for lay, small, first in (('abc', False, False), ('abc', False, True), ('qw', False, False), ('abc', True, False), ('qw', True, False)):
                pg = page(b, L=L, w=w, h=h, kbLayout=lay, kbSmall=small, tyFirst=first); pg.evaluate("tyOpen()"); pg.wait_for_timeout(60); k = pg.evaluate(KEYS)
                pg.evaluate("settings.txt='xl';applyUI();render()"); pg.wait_for_timeout(60); k2 = pg.evaluate(KEYS)
                check(f'{w} {L} {lay} small={small} first={first}: letters inside keys', k['n'] > 20 and not k['out'] and not k2['out'], (k, k2))
                pg.context.close()
            pg = page(b, L=L, w=w, h=h); pg.click('#abcBtn'); k = pg.evaluate(KEYS)
            check(f'{w} {L} letter board: letters inside keys', k['n'] > 20 and not k['out'], k); pg.context.close()
    pg = page(b); pg.evaluate("tyOpen()"); k = pg.evaluate(KEYS)['max']; check('360: letters larger than before (20)', k > 21, k)
    pg.click('.tykb .lt >> nth=0'); pg.wait_for_timeout(60); check('…and stay so after a tap', pg.evaluate(KEYS)['max'] == k and pg.evaluate("tyText.length") == 1); pg.context.close()
    # узкие экраны, +30 %
    for w, h in ((240, 560), (277, 569), (360, 740)):
        for L in ('uk', 'ru', 'en'):
            pg = page(b, L=L, w=w, h=h, txt='xl'); bad = []
            for name, js in (('home', 'render()'), ('tiles', "path=[tree.find(n=>n.c&&n.c.length)];render()"), ('type', 'tyOpen()'), ('my', "tyMySave(['Привет']);tyOpen(true)"), ('pb', "$('#abcBtn').click()"), ('show', "$('#micBtn').click()")):
                pg.evaluate(js); pg.wait_for_timeout(50)
                if pg.evaluate(SIDE): bad.append(name)
                if not pg.evaluate("[...document.querySelectorAll('header button,#bar button')].every(b=>!b.getClientRects().length||(b.getBoundingClientRect().right<=innerWidth+.5&&b.scrollWidth<=b.clientWidth+1))"): bad.append(name + ' buttons')
                if not pg.evaluate("(()=>{const r=document.querySelector('#bar .hp').getBoundingClientRect(),e=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return r.bottom<=innerHeight+.5&&!!e.closest('.hp')})()"): bad.append(name + ' 🆘')
            pg.evaluate("$('#settingsBtn').click()"); pg.wait_for_timeout(80)
            if pg.evaluate("(()=>{const s=document.querySelector('#sett'),h=s.querySelector('h2');return s.scrollWidth>s.clientWidth+1||h.scrollWidth>h.clientWidth+1})()"): bad.append('settings')
            check(f'{w} {L} +30 %: nothing cut or sideways', not bad, bad); pg.context.close()
    # сканирование: шапка главного экрана — две строки кнопок слева направо; внутри — одна
    SC = "scanRows().slice(0,2).map(r=>r.map(e=>e.id).join())"
    pg = page(b, selMode='scan', scanKeys=2)
    check('scan rows at home', pg.evaluate(SC) == ['home,micBtn,gear,settingsBtn,helpBtn', 'typeBtn,abcBtn'], pg.evaluate(SC))
    pg.evaluate("tyOpen()"); check('scan row inside', pg.evaluate(SC)[0] == 'home,typeBtn,abcBtn,micBtn,settingsBtn,helpBtn', pg.evaluate(SC)); pg.context.close()
    # удержание (плитка; на кнопки шапки не действует, как и раньше) и задержка (кнопка шапки): короткое касание не срабатывает, долгое — срабатывает
    for mode, hold, sel, js in (('hold', 900, '#main .grid .tile', 'path.length>0'), ('dwell', 1100, '#typeBtn', 'typeOn')):
        c = b.new_context(viewport={'width': 360, 'height': 740}, service_workers='block')
        st = {'profile': 'words', 'level': 'L2', 'selMode': mode, 'holdSel': mode == 'hold', 'dwellMs': 800, 'resume': False, 'resumeDef': 1}
        c.add_init_script(INIT + f"localStorage.setItem('mv.settings',JSON.stringify({json.dumps(st)}));localStorage.setItem('mv.lang','ru')")
        pg = c.new_page(); pg.on('pageerror', lambda e: errs.append(str(e))); pg.goto(URL); pg.wait_for_timeout(300)
        q = pg.locator(sel).first.bounding_box(); x, y = q['x'] + q['width'] / 2, q['y'] + q['height'] / 2
        pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(60); pg.mouse.up(); pg.mouse.move(180, 5); pg.wait_for_timeout(100)
        check(f'{mode}: a short tap does nothing', not pg.evaluate(js))
        pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(hold); pg.mouse.up(); pg.wait_for_timeout(150)
        check(f'{mode}: holding works', pg.evaluate(js)); c.close()
    check('no page errors', not errs, errs[:5])
    b.close()
print(f'OK {OK}  FAIL {FAIL}')
sys.exit(1 if FAIL else 0)
