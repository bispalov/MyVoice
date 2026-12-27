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
  await step('update check', `NATIVE.updCheck(true).then(()=>new Promise(r=>setTimeout(()=>r((document.querySelector('#apkMsg,#apkUpd')||{}).textContent||''),300)))`, null, 30000);
  await step('update dialog closes', `(NATIVE.back(),document.querySelector('#apkUpd')===null)`, v => v);

  // тема «Як у системі»: нічний режим телефона вмикається й вимикається на ходу
  await step('theme: as in system', "(()=>{settings.theme='auto';applyTheme();return document.documentElement.dataset.theme})()", v => v === 'dark' || v === 'light');
  for (const [m, want] of [['yes', 'dark'], ['no', 'light'], ['yes', 'dark']]) { adb('cmd uimode night ' + m); await sleep(3000);
    await step('theme follows system: night ' + m, "[document.documentElement.dataset.theme,matchMedia('(prefers-color-scheme: dark)').matches]", v => v[0] === want) }
  await step('open settings', "(()=>{$('#settingsBtn').click();return document.querySelector('#sett').style.display==='block'})()", v => v === true); adb('input keyevent 4'); await sleep(1500);
  await step('Back closes settings, app stays', "[document.querySelector('#sett').style.display==='block',document.visibilityState]", v => v[0] === false && v[1] === 'visible');
  // після зміни теми система перемальовує й робочий стіл, тож згортання буває повільним: чекаємо до 20 с і пишемо, скільки тривало
  const top = () => { try { return String(require('child_process').execSync('adb shell dumpsys activity activities | grep -m1 -iE "topResumedActivity|ResumedActivity"')).trim().slice(0, 140) } catch (e) { return '?' } };
  await step('trace back', "(()=>{window.__hid=0;const b=NATIVE.back;window.__bk=[];NATIVE.back=(...a)=>{const r=b(...a);__bk.push([Date.now(),r]);return r};document.addEventListener('visibilitychange',()=>{if(document.hidden)__hid=Date.now()});return true})()", v => v === true);
  adb('input keyevent 4');
  for (let i = 0; i < 8; i++) { await sleep(2500); const h = await step('trace ' + (i + 1) * 2.5 + 's ' + top(), "[document.visibilityState,__bk.map(x=>x[1]).join(),__hid&&__bk[0]?__hid-__bk[0][0]:0]"); if (top().indexOf('bispalov') < 0 && i) break }
  await step('Back on home minimizes', `document.visibilityState`, v => v === 'hidden');
  log('DONE fails=' + fails); process.exit(fails ? 1 : 0);
})().catch(e => { log(' FAIL FATAL', e.message); process.exit(1) });
