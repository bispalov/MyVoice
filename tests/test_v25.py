#!/usr/bin/env python3
"""MyVoice v25: первая настройка на языке телефона; страницы настроек на трёх языках при 240 px и очень крупном тексте;
вопрос на обычном экране выбирается сканированием и задержкой, а в настройках — обычным касанием; ⚙️ с удержанием; копия данных.
Запуск: как остальные тесты (сервер на 8765 в папке над репозиторием)."""
import json, sys, tempfile, os
from playwright.sync_api import sync_playwright
from common import *
URL = 'http://localhost:8765/MyVoice/index.html'; OK = FAIL = 0; errs = []
def check(n, c, x=''):
    global OK, FAIL
    if c: OK += 1
    else: FAIL += 1; print('FAIL:', n, x)
STUB = "window.webkitSpeechRecognition=function(){this.start=this.stop=this.abort=()=>{}};"
with sync_playwright() as p:
    b = p.chromium.launch()
    def page(st=None, lang=None, w=360, h=740, loc='uk-UA'):
        c = b.new_context(viewport={'width': w, 'height': h}, service_workers='block', locale=loc, accept_downloads=True)
        ls = {'mv.brw.seen': 'sr'}
        if lang: ls['mv.lang'] = lang
        if st is not None: ls['mv.settings'] = json.dumps({'profile': 'words', 'tourOffer': False, **st})
        c.add_init_script(STUB + "if(!sessionStorage.x){sessionStorage.x=1;const o=" + json.dumps(ls) + ";for(const k in o)localStorage.setItem(k,o[k])}")
        pg = c.new_page(); pg.set_default_timeout(6000); pg.on('pageerror', lambda e: errs.append(str(e))); pg.goto(URL); pg.wait_for_timeout(350); return c, pg
    for loc, want in (('ru-RU', 'ru'), ('en-US', 'en'), ('de-DE', 'uk')):
        c, pg = page(loc=loc); check(f'{loc}: first set-up in {want}', pg.is_visible('#setup') and pg.evaluate('lang') == want); c.close()
    # страницы
    for L in ('uk', 'ru', 'en'):
        c, pg = page({'txt': 'xl', 'level': 'L3', 'selMode': 'scan'}, L, 240, 480); bad = []
        pages = pg.evaluate("Object.keys(SB).filter(p=>p!=='taps').concat('view','about')")
        for q in pages:
            sopen(pg, q)
            if not pg.evaluate("(()=>{const s=document.querySelector('#sett');return s.querySelector('h2').textContent.length>2&&s.scrollWidth<=s.clientWidth&&!/undefined|null|NaN/.test(s.innerText)&&[...s.querySelectorAll('button')].every(b=>!b.offsetParent||b.scrollWidth<=b.clientWidth+1)})()"): bad.append(q)
        check(f'{L} 240 px +30 %: {len(pages)} pages fit', len(pages) > 17 and not bad, bad)
        pg.wait_for_timeout(1800); check(f'{L}: scanning is paused in settings', not pg.locator('.scanrow,.scanhi').count()); c.close()
    # вопрос поверх обычного экрана: сканирование доходит до его кнопок, основной экран не выбирается
    c, pg = page({'selMode': 'scan', 'scanKeys': 2, 'scanMs': 1000}, 'uk'); pg.evaluate("window.__a=null;askQ('f_cclear').then(x=>__a=x);0"); pg.wait_for_timeout(400)
    ids = pg.evaluate('scanRows().flat().map(e=>e.id)'); check('question: scanning goes over its buttons only', set(ids) == {'stYes', 'stNo'}, ids)
    for _ in range(6):
        if pg.evaluate("!!document.querySelector('#stNo.scanhi')||[...document.querySelectorAll('.scanrow')].some(e=>e.id==='stNo')&&document.querySelectorAll('.scanrow').length===1"): break
        pg.keyboard.press('Space'); pg.wait_for_timeout(120)
    pg.keyboard.press('Enter'); pg.wait_for_timeout(200)
    if pg.evaluate('__a') is None:
        for _ in range(3):
            if pg.locator('#stNo.scanhi').count(): break
            pg.keyboard.press('Space'); pg.wait_for_timeout(120)
        pg.keyboard.press('Enter'); pg.wait_for_timeout(200)
    check('question: answered with the switch', pg.evaluate('__a') is False, pg.evaluate('__a')); pg.wait_for_timeout(600)
    check('scanning goes on after the answer', pg.locator('.scanrow').count() > 0); c.close()
    # задержка: короткое касание вопроса на обычном экране не отвечает, удержание — отвечает; поверх настроек — обычное касание
    c, pg = page({'selMode': 'dwell', 'dwellMs': 800}, 'uk'); pg.evaluate("window.__a=null;askQ('f_cclear').then(x=>__a=x);0"); pg.wait_for_timeout(200)
    x = pg.locator('#stNo').bounding_box(); X, Y = x['x'] + 40, x['y'] + 25
    pg.mouse.move(X, Y); pg.mouse.down(); pg.wait_for_timeout(60); pg.mouse.up(); pg.mouse.move(5, 5); pg.wait_for_timeout(100); check('dwell: a short tap does not answer', pg.evaluate('__a') is None)
    pg.mouse.move(X, Y); pg.mouse.down(); pg.wait_for_timeout(1100); pg.mouse.up(); pg.wait_for_timeout(100); check('dwell: holding answers', pg.evaluate('__a') is False)
    sopen(pg, 'who'); pg.click('#setProfile [data-v=pics]'); pg.click('#stNo'); pg.wait_for_timeout(100); check('in settings a plain tap answers', not pg.locator('#stAsk').count() and pg.evaluate('settings.profile') == 'pics'); sclose(pg)
    # первая настройка: обычное касание при любом способе выбора
    pg.evaluate('SETT.wiz()'); pg.wait_for_timeout(80)
    for _ in range(5): pg.click('#suNext')
    pg.wait_for_timeout(100); check('set-up again: plain taps work with dwell', not pg.locator('#setup').count() and pg.evaluate('settings.selMode') == 'dwell'); c.close()
    # ⚙️ удержанием 3 секунды
    for mode in ('tap', 'hold', 'dwell'):
        c, pg = page({'selMode': mode, 'holdSel': mode == 'hold', 'dwellMs': 800}, 'ru'); pg.evaluate("localStorage.setItem('mv.lock','1')")
        x = pg.locator('#settingsBtn').bounding_box(); pg.mouse.move(x['x'] + 20, x['y'] + 20); pg.mouse.down(); pg.wait_for_timeout(1500); early = pg.evaluate('settIsOpen()'); pg.wait_for_timeout(1900); pg.mouse.up(); pg.wait_for_timeout(100)
        check(f'{mode}: locked ⚙️ opens only after 3 s', not early and pg.evaluate('settIsOpen()'), early); c.close()
    # копия данных
    c, pg = page({'quick': True}, 'ru'); sopen(pg, 'copy')
    with pg.expect_download() as d: pg.click('#backupBtn')
    f = os.path.join(tempfile.mkdtemp(), 'copy.json'); d.value.save_as(f); c.close()
    c, pg = page(loc='en-US')
    with pg.expect_file_chooser() as fc: pg.click('#setup .st-btn')
    fc.value.set_files(f); pg.wait_for_timeout(900); check('first step: copy loaded, set-up skipped', not pg.locator('#setup').count() and pg.evaluate('lang') == 'ru' and pg.evaluate('settings.quick') is True)
    c.close(); check('no page errors', not errs, errs[:3]); b.close()
print(f'OK {OK}  FAIL {FAIL}'); sys.exit(1 if FAIL else 0)
