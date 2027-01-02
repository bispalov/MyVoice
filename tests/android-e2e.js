// Перевірка APK у справжньому Android WebView (емулятор у GitHub Actions) через Chrome DevTools Protocol, без Playwright.
// Рядки « OK » / « FAIL » / « INFO » workflow показує в анотаціях запуску; є FAIL — запуск червоний.
const { execSync } = require('child_process');
const T0 = Date.now(); let fails = 0;
const log = (...a) => console.log(((Date.now() - T0) / 1000).toFixed(0) + 's', ...a);
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function cdp() {
  let t; for (let k = 0; k < 20 && !t; k++) { try { t = (await (await fetch('http://localhost:9222/json')).json()).find(x => x.type === 'page' && /localhost/.test(x.url)) } catch (_) {} if (!t) await sleep(1500) }
  if (!t) throw new Error('no page');
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no });
  let id = 0; const wait = new Map();
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id) }
    else if (m.method === 'Runtime.exceptionThrown') { fails++; log(' FAIL PAGEERROR', JSON.stringify(m.params.exceptionDetails).slice(0, 400)) } };
  const send = (method, params) => new Promise(ok => { const k = ++id; wait.set(k, ok); ws.send(JSON.stringify({ id: k, method, params })) });
  await send('Runtime.enable', {});
  return async (code, ms) => { const r = await Promise.race([send('Runtime.evaluate', { expression: code, awaitPromise: true, returnByValue: true, userGesture: true }), sleep(ms || 20000).then(() => { throw new Error('TIMEOUT') })]);
    const x = r.result && r.result.exceptionDetails; if (x) throw new Error((x.exception && x.exception.description) || x.text); return r.result && r.result.result && r.result.result.value };
}
const adb = c => execSync('adb shell ' + c).toString();
(async () => {
  const ev = await cdp();
  const step = async (name, code, ok, ms) => { try { const v = await ev(code, ms); const g = !ok || ok(v); if (!g) fails++; log(!ok ? ' INFO ' : g ? ' OK ' : ' FAIL ', name, JSON.stringify(v).slice(0, 420)); return v } catch (e) { fails++; log(' FAIL ', name, e.message.slice(0, 300)) } };
  await ev(`(()=>{const d=${JSON.stringify({"mv.lang": "uk", "mv.settings": "{\"profile\":\"words\",\"size\":\"xl\",\"tourOffer\":false}", "mv.tour.seen": "{\"home\":1,\"tiles\":1,\"hear\":1,\"show\":1,\"abc\":1,\"type\":1,\"pb\":1,\"path\":1,\"say\":1}"})};for(const k in d)localStorage.setItem(k,d[k]);setTimeout(()=>location.reload(),50);return 1})()`); await sleep(5000);
  await step('env', `({ver:typeof APP_VERSION!=='undefined'&&APP_VERSION,native:!!window.NATIVE,iab:!!document.querySelector('#iab'),text:document.body.innerText.length,ua:navigator.userAgent})`, v => v.native && !v.iab && v.text > 20);
  await step('first set-up passes', `(async()=>{for(let i=0;i<9&&SETT.wizOn;i++){document.querySelector('#suNext').click();await new Promise(r=>setTimeout(r,250))}return SETT.wizOn})()`, v => v === false);
  await step('getInfo', `NATIVE.plugin.getInfo()`, v => v.versionCode > 0);
  await step('voices', `speechSynthesis.getVoices().slice(0,5).map(v=>v.name+'|'+v.lang)`);
  await step('files (fetch lex)', `fetch('lex/uk.txt').then(r=>r.text()).then(t=>t.length)`, v => v > 1000);
  await step('clipboard', `navigator.clipboard.writeText('перевірка').then(()=>navigator.clipboard.readText())`, v => v === 'перевірка');
  await step('saveFile', `NATIVE.plugin.saveFile({name:'e2e.json',mime:'application/json',data:btoa('{}')})`, v => /Download/.test(v.path));
  await step('wakeLock', `navigator.wakeLock.request('screen').then(l=>l.release().then(()=>l.released))`, v => v === true);
  // розпізнавання: мікрофон емулятора мовчить, тож важливо, що модуль відповідає подіями, а не зависає
  await step('speech one phrase', `new Promise(ok=>{const E=[],r=new webkitSpeechRecognition();r.lang='en-US';r.interimResults=true;for(const k of ['start','end','error','nomatch','result'])r['on'+k]=e=>{E.push(k+(e.error?':'+e.error:''));if(k==='end')ok(E)};r.start();setTimeout(()=>{E.push('stop()');r.stop()},9000);setTimeout(()=>ok(E.concat('NO END')),20000)})`, v => v.includes('end'), 25000);
  await step('speech abort', `new Promise(ok=>{const E=[],r=new webkitSpeechRecognition();r.continuous=true;for(const k of ['start','end','error'])r['on'+k]=e=>{E.push(k+(e.error?':'+e.error:''));if(k==='end')ok(E)};r.start();setTimeout(()=>r.abort(),1500);setTimeout(()=>ok(E.concat('NO END')),6000)})`, v => v[v.length - 1] === 'end');
  // «Слухати без зупинки»: справжній мікрофон і канал; за будь-якого результату слухання триває, а після зупинки мікрофон вимкнено
  await step('listen without stopping', `(async()=>{let n=0,ev=[];NATIVE.plugin.addListener('srLevel',()=>{n++});NATIVE.plugin.addListener('sr',e=>ev.push(e.type+(e.code||'')));hearTab='show';openHear();await new Promise(r=>setTimeout(r,400));contStart();await new Promise(r=>setTimeout(r,13000));const r={tv:NATIVE.tv,levels:n,ev:ev.slice(0,12).join(),on:!!cont,st:(document.querySelector('#showSt')||{}).textContent};contStop();const k=n;await new Promise(r=>setTimeout(r,1500));r.after=n-k;r.off=!cont&&!rec2;closeHear();return r})()`, v => v.tv && v.off && v.after <= 1 && (v.on || v.st), 30000);
  // Віджет «Слухати»: вікно ListenActivity поверх застосунку (знімки екрана — в Artifacts запуску)
  const shot = n => { try { execSync(`adb exec-out screencap -p > shot-${n}.png`) } catch (_) {} };
  const top = () => { try { return adb("dumpsys activity activities | grep -i topResumedActivity") } catch (_) { return '' } };
  const xml = () => { try { adb('uiautomator dump /sdcard/u.xml'); return adb('cat /sdcard/u.xml') } catch (_) { return '' } };
  const tap = (x, re) => { const a = (x.match(/<node [^>]*>/g) || []).find(n => re.test(n)), b = a && a.match(/bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"/); if (b) adb(`input tap ${(+b[1] + +b[3]) >> 1} ${(+b[2] + +b[4]) >> 1}`); return !!b };
  const chk = (name, ok, info) => { if (!ok) fails++; log(ok ? ' OK ' : ' FAIL ', name, String(info == null ? '' : info).replace(/\s+/g, ' ').slice(0, 300)) };
  const texts = x => [...x.matchAll(/ text="([^"]+)"/g)].map(m => m[1]).join(' | ');
  await step('widget window opens', `NATIVE.plugin.quickOpen().then(()=>1)`, v => v === 1);
  await sleep(1500); shot('listen'); chk('widget window is on top', /ListenActivity/.test(top()), top());
  let x = ''; const w0 = Date.now(); for (let i = 0; i < 20; i++) { await sleep(2500); x = xml(); if (/Говорити|Ще раз/.test(x)) break }   // мікрофон емулятора мовчить: дочекатися, поки перестане слухати
  shot('idle'); chk('silence: stops by itself within a minute', Date.now() - w0 < 60000, Math.round((Date.now() - w0) / 1000) + ' s'); chk('silence: explanation and the microphone button', /Говорити/.test(x) && /Закрити/.test(x), texts(x));
  chk('microphone button starts listening again', tap(x, /text="[^"]*Говорити"/)); await sleep(1500); shot('again');
  chk('Close', tap(xml() || x, /text="[^"]*Закрити"/) || tap(x, /text="[^"]*Закрити"/)); await sleep(1500); chk('back in the app', /MainActivity/.test(top()), top());
  await step('widget window with a phrase', `NATIVE.plugin.quickOpen({text:'Бабусю, завтра о десятій ми їдемо до лікаря'}).then(()=>1)`, v => v === 1); await sleep(4000); shot('text');
  x = xml(); chk('phrase, Say aloud and Again are shown', /Бабусю, завтра/.test(x) && /Озвучити/.test(x) && /Ще раз/.test(x), texts(x)); chk('Say aloud', tap(x, /text="[^"]*Озвучити"/)); await sleep(2000);
  adb('settings put system accelerometer_rotation 0'); adb('settings put system user_rotation 1'); await sleep(3000); shot('wide'); x = xml(); chk('on its side: the phrase and the buttons stay', /Бабусю, завтра/.test(x) && /Ще раз/.test(x), texts(x));
  adb('settings put system user_rotation 0'); await sleep(2000); adb('input keyevent 4'); await sleep(1000); chk('Back closes the window', /MainActivity/.test(top()), top());
  const wid = /content-desc="Слухати й показати текст"/;
  for (const [size, look] of [['small', 'dark'], ['medium', 'blue'], ['wide', 'light']]) {
    await step('widget: pin ' + size, `(settings.widgetLook='${look}',saveSettings(),NATIVE.plugin.widgetPin({size:'${size}'}))`, v => v.ok === true); await sleep(2500);
    x = xml(); if (!tap(x, /text="(Add to home screen|Add automatically|Add)"/i)) { log(' INFO ', 'pin dialog: no Add button', texts(x).slice(0, 300)); adb('input keyevent 4') }
    await sleep(2000); adb('input keyevent 3'); await sleep(2500); shot('home-' + look); x = xml(); chk('widget is on the home screen: ' + size, wid.test(x), (x.match(/content-desc="Слухати/g) || []).length);
    if (size === 'wide') { chk('tap on the widget', tap(x, wid)); await sleep(1500); chk('tap on the widget opens the window', /ListenActivity/.test(top()), top()); adb('input keyevent 4'); await sleep(1000) }
    else { adb('am start -n io.github.bispalov.myvoice/.MainActivity'); await sleep(2500) }
  }
  await step('widget look: dark for all', `(settings.widgetLook='dark',saveSettings(),1)`); adb('input keyevent 3'); await sleep(2500); shot('home-all');
  adb('am start -n io.github.bispalov.myvoice/.MainActivity'); await sleep(3000);
  await step('update page: check answers', `(async()=>{settOpen('upd');await NATIVE.upd.check(true);return (document.querySelector('#updMsg')||{}).textContent+'|'+!!document.querySelector('#updGo')})()`, v => v.length > 6, 30000);
  await step('Back: page → list → closed', `[NATIVE.back(),!!document.querySelector('#sett .st-gr'),NATIVE.back(),settIsOpen()]`, v => v.join() === 'true,true,true,false');

  // тема «Як у системі»: нічний режим телефона вмикається й вимикається на ходу
  await step('theme: as in system', "(()=>{settings.theme='auto';applyTheme();return document.documentElement.dataset.theme})()", v => v === 'dark' || v === 'light');
  for (const [m, want] of [['yes', 'dark'], ['no', 'light'], ['yes', 'dark']]) { adb('cmd uimode night ' + m); await sleep(3000);
    await step('theme follows system: night ' + m, "[document.documentElement.dataset.theme,matchMedia('(prefers-color-scheme: dark)').matches]", v => v[0] === want) }
  await step('open settings', "(()=>{$('#settingsBtn').click();return document.querySelector('#sett').style.display==='block'})()", v => v === true); adb('input keyevent 4'); await sleep(1500);
  await step('Back closes settings, app stays', "[document.querySelector('#sett').style.display==='block',document.visibilityState]", v => v[0] === false && v[1] === 'visible');
  adb('input keyevent 4'); await sleep(2500);
  await step('Back on home minimizes', `document.visibilityState`, v => v === 'hidden');
  log('DONE fails=' + fails); process.exit(fails ? 1 : 0);
})().catch(e => { log(' FAIL FATAL', e.message); process.exit(1) });
