#!/usr/bin/env python3
"""MyVoice v23: раскрытый раздел настроек начинается у верха окна (раньше оказывался за его пределами); короткий последний раздел виден целиком;
при открытии окна из режима заголовок нужного раздела виден; ширина 240 и 360, обычный и очень крупный текст, с подстройкой прокрутки браузером и без неё."""
import json, os, sys
URL = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/MyVoice/') + 'index.html'
from playwright.sync_api import sync_playwright
OK = FAIL = 0; errs = []
def check(n, c, x=''):
    global OK, FAIL
    if c: OK += 1; print('PASS', n)
    else: FAIL += 1; print('FAIL', n, x)
# раскрытая группа: заголовок виден под шапкой и не уехал за её край
POS = """i=>{const s=document.querySelector('#sett'),g=s.querySelectorAll('.st-gr')[i],r=g.getBoundingClientRect(),sr=s.getBoundingClientRect(),t=s.querySelector('.st-h').getBoundingClientRect().bottom;
 return {y:Math.round(r.top-t),in:r.top>=t-1&&r.bottom<=sr.bottom,open:g.getAttribute('aria-expanded')==='true'}}"""
with sync_playwright() as p:
    b = p.chromium.launch()
    def page(w, h, ts='1'):
        c = b.new_context(viewport={'width': w, 'height': h}, service_workers='block', has_touch=True, is_mobile=True)
        ls = {'mv.lang': 'uk', 'mv.brw.seen': 'sr', 'mv.settings': json.dumps({'profile': 'words', 'level': 'L2', 'resume': False, 'resumeDef': 1, 'uiLang': 'uk', 'tourOffer': False})}
        c.add_init_script("if(!sessionStorage.x){sessionStorage.x=1;const o=" + json.dumps(ls) + ";for(const k in o)localStorage.setItem(k,o[k])}window.webkitSpeechRecognition=function(){this.start=this.stop=this.abort=()=>{}};")
        pg = c.new_page(); pg.set_default_timeout(8000); pg.on('pageerror', lambda e: errs.append(str(e))); pg.goto(URL); pg.wait_for_timeout(400)
        pg.evaluate("t=>document.documentElement.style.setProperty('--ts',t)", ts); return c, pg
    for w, h, ts, anchor in ((360, 640, '1', True), (360, 640, '1', False), (240, 480, '1', False), (360, 640, '1.4', True)):
        c, pg = page(w, h, ts); tag = f'{w}x{h} text {ts}{"" if anchor else " no anchoring"}'
        if not anchor: pg.add_style_tag(content='*{overflow-anchor:none!important}')
        pg.evaluate("settOpen()"); pg.wait_for_timeout(250); n = pg.locator('#sett .st-gr').count(); bad = []
        gs = [i for i in range(n) if pg.locator('#sett .st-gr').nth(i).get_attribute('aria-expanded')]   # группа из одного пункта открывает сразу его страницу
        for i in gs[1:] + gs[-2::-1]:
            pg.locator('#sett .st-gr').nth(i).click(); pg.wait_for_timeout(120); r = pg.evaluate(POS, i)
            if not (r['open'] and r['in']): bad.append((i, r))
        check(f'{tag}: heading of an opened group stays in view ({len(gs)} groups, down and up)', len(gs) > 3 and not bad, bad)
        pg.locator('#sett .st-gr').nth(gs[0]).click(); pg.wait_for_timeout(100); r = pg.evaluate(POS, gs[0])
        check(f'{tag}: closing keeps the heading in view', r['in'] and not r['open'], r); c.close()
    for w, h in ((360, 640), (240, 400)):
        c, pg = page(w, h)
        pg.evaluate("typeOn=true;$('#settingsBtn').onclick();typeOn=false"); pg.wait_for_timeout(200)
        check(f'{w}x{h}: opened from «Писати» — its page, from the top', pg.evaluate("SETT.page==='type'&&document.querySelector('#sett').scrollTop===0"))
        c.close()
    b.close()
check('no js errors', not errs, errs[:3])
print('%d/%d passed' % (OK, OK + FAIL)); sys.exit(1 if FAIL else 0)
