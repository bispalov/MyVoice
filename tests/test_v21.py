#!/usr/bin/env python3
"""MyVoice v21: тёмная тема без светлых блоков под тёмным текстом — системные галочки и списки тёмные, подсветка слова тёмная,
контраст текста не ниже 4,5 : 1; светлая тема прежняя. Запуск: как остальные тесты (сервер на 8765 в папке над репозиторием)."""
import json, sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/MyVoice/'
OK = FAIL = 0
def check(n, c, x=''):
    global OK, FAIL
    if c: OK += 1
    else: FAIL += 1; print('FAIL:', n, x)
# элемент с заданными классами: [яркость фона, контраст текста]
PROBE = r"""(html=>{const d=document.createElement('div');d.innerHTML=html;document.body.append(d);const e=d.querySelector('.t');const s=document.createElement('style');s.textContent='*{animation:none!important;transition:none!important}';document.head.append(s);
const P=c=>c.match(/[\d.]+/g).map(Number),f=v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4},l=c=>.2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2]);let b=null;for(let x=e;x&&!b;x=x.parentElement){const c=P(getComputedStyle(x).backgroundColor);if(c.length<4||c[3]>0)b=c}
const a=l(b),t=l(P(getComputedStyle(e).color));d.remove();s.remove();return [a,(Math.max(a,t)+.05)/(Math.min(a,t)+.05)]})"""
ITEMS = {'showbox .hl': '<div class="showbox"><span class="hl t">А</span></div>', 'newest (кнопка)': '<div class="hbuild"><div class="ctl"><span class="newest t">А</span></div></div>',
         'newest (итог)': '<div class="hbuild"><div class="sum"><span class="newest t">А</span></div></div>', 'chip.pick': '<button class="chip pick t">А</button>', 'chip.pick.online': '<button class="chip pick online t">А</button>', 'wd.armed': '<button class="wd armed t">А</button>',
         'scb': '<button class="scb t" style="--c:hsl(60 70% 38%)">5</button>'}
SCREENS = {
    'home': '',
    'tiles': 'path=[tree.find(n=>n.c&&n.c.length)];render()',
    'said': "say('Я хочу пить воду',true)",
    'sos': 'helpMe()',
    'help': "$('#helpBtn').click()",
    'editor': "$('#gear').click()",
    'sett home': "$('#settingsBtn').click();settSet('home')",
    'sett voice': "$('#settingsBtn').click();settSet('voice')",
    'sett touch': "$('#settingsBtn').click();settSet('touch')",
    'type': "settings.tyFirst=false;tyText='Я хочу пи';tyOpen()",
    'spell': "$('#abcBtn').click()",
    'show': "$('#micBtn').click()",
    'yes/no': "ynOpen('yn')",
    'pain': "ynOpen('yn');[...document.querySelectorAll('.yntab')][1].click()",
    'feeling': "ynOpen('yn');[...document.querySelectorAll('.yntab')][2].click()"}
LIGHT = r"""()=>{const P=c=>(c.match(/^rgba?\(([^)]+)/)||[,'0,0,0,0'])[1].split(',').map(Number),f=v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4};
return [...document.body.querySelectorAll('*')].filter(e=>{const r=e.getBoundingClientRect(),c=P(getComputedStyle(e).backgroundColor);return r.width>9&&r.height>9&&e.checkVisibility()&&(c[3]===undefined||c[3]>.5)&&.2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])>.3}).map(e=>(e.id||e.className)+' '+getComputedStyle(e).backgroundColor).slice(0,5)}"""
errs = []
with sync_playwright() as p:
    b = p.chromium.launch()
    def page(theme, lang='ru'):
        c = b.new_context(viewport={'width': 360, 'height': 740}, service_workers='block', has_touch=True, is_mobile=True)
        st = json.dumps({**{'profile': 'words', 'level': 'L2', 'resume': False, 'resumeDef': 1}, 'theme': theme, 'uiLang': lang, 'tourOffer': False})
        c.add_init_script("localStorage.setItem('mv.lang','%s');localStorage.setItem('mv.brw.seen','sr');localStorage.setItem('mv.settings',JSON.stringify(%s));window.webkitSpeechRecognition=function(){this.start=this.stop=this.abort=()=>{}};" % (lang, st))
        pg = c.new_page(); pg.set_default_timeout(6000); pg.on('pageerror', lambda e: errs.append(str(e))); pg.goto(BASE + 'index.html'); pg.wait_for_timeout(300); return c, pg
    c, pg = page('dark')
    check('dark: system controls are dark', pg.evaluate("getComputedStyle(document.querySelector('input[type=checkbox]')).colorScheme") == 'dark')
    for n, h in ITEMS.items():
        r = pg.evaluate(PROBE + '(' + json.dumps(h) + ')'); check(f'dark {n}: dark background, contrast', r[0] < .2 and r[1] >= 4.5, r)
    c.close()
    for lang in ('uk', 'ru', 'en'):
        for n, js in SCREENS.items():
            c, pg = page('dark', lang); pg.evaluate('(()=>{' + js + '})()'); pg.wait_for_timeout(250); r = pg.evaluate(LIGHT); check(f'dark {lang} {n}: no light blocks', not r, r); c.close()
    c, pg = page('light')
    check('light: controls are light', pg.evaluate("getComputedStyle(document.querySelector('input[type=checkbox]')).colorScheme") == 'light')
    r = pg.evaluate(PROBE + '(' + json.dumps(ITEMS['showbox .hl']) + ')'); check('light: highlighted word is still yellow', .5 < r[0] < .56 and r[1] > 9, r)
    c.close(); check('no page errors', not errs, errs[:3]); b.close()
print(f'{OK} / {OK + FAIL} passed'); sys.exit(1 if FAIL else 0)
