/* Drive a real headless-browser session against the SPA to catch runtime bugs. */
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const URL = 'http://localhost:8000/';
const PORT = 9334;

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

async function main() {
  const edge = spawn(EDGE, [
    '--headless=new', '--disable-gpu', '--no-first-run', '--disable-extensions',
    `--remote-debugging-port=${PORT}`, '--user-data-dir=C:\\temp\\tml-edge-profile2',
    'about:blank',
  ], { stdio: ['ignore', 'ignore', 'pipe'] });
  let edgeErr = '';
  edge.stderr.on('data', (d) => { edgeErr += d.toString(); });
  edge.on('exit', (code) => { console.log('EDGE EXITED:', code); });
  edge.on('error', (e) => { console.log('EDGE SPAWN ERROR:', e.message); });

  // wait for the debugging endpoint
  let targets = [];
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      if (res.ok) {
        targets = await res.json();
        if (targets.some((t) => t.type === 'page')) break;
      }
    } catch (_) {}
    await sleep(500);
  }
  const page = targets.find((t) => t.type === 'page');
  if (!page) { console.log('FAIL: no page target'); edge.kill(); return; }

  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let msgId = 0;
  const pending = new Map();
  const consoleErrors = [];

  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      pending.get(m.id)(m);
      pending.delete(m.id);
    }
    if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
      consoleErrors.push(m.params.args.map((a) => a.value || a.description).join(' '));
    }
    if (m.method === 'Runtime.exceptionThrown') {
      consoleErrors.push('EXCEPTION: ' + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text));
    }
  };
  await new Promise((r) => { ws.onopen = r; });

  const send = (method, params = {}) => new Promise((res) => {
    const id = ++msgId;
    pending.set(id, res);
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async (expr) => {
    const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
    return r.result?.result?.value;
  };

  await send('Runtime.enable');
  await send('Page.enable');
  await send('Page.navigate', { url: URL });
  await sleep(2500);

  console.log('1. auth visible:', await evalJs(`!document.querySelector('#view-auth').classList.contains('hidden')`));
  console.log('2. Chart available:', await evalJs(`typeof window.Chart`));

  // test demo chip fill
  await evalJs(`document.querySelector('[data-demo="dilnoza.rahimova@demo.uz"]').click()`);
  await sleep(500);
  console.log('2b. demo chip fills:', await evalJs(`document.querySelector('#login-email').value`));

  // fill demo low-risk account and submit
  const fillOk = await evalJs(`(() => {
    document.querySelector('#login-email').value = 'dilnoza.rahimova@demo.uz';
    document.querySelector('#login-password').value = 'Demo1234!';
    return true;
  })()`);
  console.log('3. filled creds:', fillOk);

  await evalJs(`document.querySelector('#login-form').requestSubmit()`);
  await sleep(4000);

  console.log('4. shell visible after login:', await evalJs(`!document.querySelector('#view-shell').classList.contains('hidden')`));
  console.log('5. page title:', await evalJs(`document.querySelector('#page-title').textContent`));
  console.log('6. stat-net:', await evalJs(`document.querySelector('#stat-net').textContent`));
  console.log('7. gauge score:', await evalJs(`document.querySelector('#gauge-score').textContent`));
  console.log('8. mini tx rows:', await evalJs(`document.querySelectorAll('#mini-transactions .mini-row').length`));
  console.log('9. errors:', consoleErrors.length ? JSON.stringify(consoleErrors, null, 2) : 'NONE');

  // try navigating to transactions view
  await evalJs(`document.querySelector('.nav-item[data-view="transactions"]').click()`);
  await sleep(2000);
  console.log('10. transactions view rows:', await evalJs(`document.querySelectorAll('#transactions-list .tx-row').length`));

  // try ML predict
  await evalJs(`document.querySelector('.nav-item[data-view="ml"]').click()`);
  await sleep(1500);
  await evalJs(`document.querySelector('#btn-predict-lg').click()`);
  await sleep(3000);
  console.log('11. prediction box:', (await evalJs(`document.querySelector('#ai-result-lg').innerText`)).replace(/\\s+/g, ' ').slice(0, 120));
  console.log('12. errors after actions:', consoleErrors.length ? JSON.stringify(consoleErrors, null, 2) : 'NONE');

  ws.close();
  edge.kill();
}

main().catch((e) => { console.log('FAIL:', e.message); process.exit(1); });
