import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const phase = process.argv[2];
const output = process.argv[3];
const secret = 'dashboard-hub-synthetic-only';
const origin = 'http://127.0.0.1:19090';
const panels = ['metacubexd', 'zashboard', 'yacd', 'razord'];
const external = JSON.parse(fs.readFileSync(new URL('./external-responses.json', import.meta.url), 'utf8'));
const browser = await chromium.launch({ headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] });
const results = [];
let activePage, activePanel, activeRequests;
try {
 const check = await browser.newContext();
 const selectedBefore = await check.request.get(origin + '/proxies/AGC-TEST', { headers: { Authorization: 'Bearer ' + secret } });
 assert.equal((await selectedBefore.json()).now, 'DIRECT');
 for (const panel of panels) assert.equal((await check.request.get(origin + '/ui/' + panel + '/')).status(), 200);
 await check.close();
 for (const panel of panels) {
  activePanel = panel;
  const context = await browser.newContext({ locale: 'en-US' });
  await context.route('https://api.github.com/**', async route => {
   const request = route.request();
   assert(!Object.values(request.headers()).some(value => value.includes(secret)), 'Nikki key sent to an external updater');
   const record = external[request.url()];
   assert(record, 'Unrecorded external updater request: ' + request.url());
   await route.fulfill(record);
  });
  const requests = [];
  activeRequests = requests;
  const responses = [];
  const errors = [];
  const negativeAuthentication = [];
  const reads = new Map();
  let reportFirstAttempt;
  const firstAttempt = new Promise(resolve => { reportFirstAttempt = resolve; });
  let baselineFirstAttempt;
  context.on('request', request => {
   const url = new URL(request.url());
   assert(!url.search.includes(secret), 'Secret appeared in HTTP query');
   if (phase === 'fixed') assert(!url.searchParams.has('token') && !url.searchParams.has('secret'), 'Credential parameter appeared in HTTP query');
   if (['/version', '/configs', '/proxies', '/rules'].includes(url.pathname)) reportFirstAttempt(request);
   if (!url.pathname.startsWith('/ui/') && url.port !== '18080')
    requests.push({ target: url.origin, path: url.pathname });
  });
  context.on('response', response => {
   const url = new URL(response.url());
   if (['/proxies', '/rules', '/configs', '/version'].includes(url.pathname)) {
    const record = { target: url.origin, path: url.pathname, status: response.status() };
    responses.push(record);
    reads.set(url.pathname, { response, record });
   }
  });
  function waitForRead(path) {
   if (reads.has(path)) return Promise.resolve(reads.get(path));
   return context.waitForEvent('response', { predicate: response => new URL(response.url()).pathname === path }).then(() => {
    assert(reads.has(path), 'Response collector missed ' + path);
    return reads.get(path);
   });
  }
  context.on('page', page => {
   page.on('pageerror', error => errors.push(error.message));
   page.on('websocket', socket => {
    assert(!socket.url().includes(secret), 'Secret appeared in WebSocket query');
    if (phase === 'fixed') assert(!new URL(socket.url()).searchParams.has('token'), 'WebSocket token query appeared');
   });
  });
  const page = await context.newPage();
  activePage = page;
  await page.goto('http://127.0.0.1:18080/cgi-bin/luci/admin/services/dashboard-hub');
  if (await page.locator('input[name="luci_password"]').count()) {
   await page.locator('input[name="luci_username"]').fill('root');
   await page.locator('input[name="luci_password"]').fill('DashboardTest2026');
   const [response] = await Promise.all([page.waitForNavigation({ waitUntil: 'domcontentloaded' }), page.locator('input[type="submit"],button[type="submit"]').first().click()]);
   assert.equal(response.status(), 200, panel + ': LuCI login failed');
  }
  const link = page.locator('a[href*="/' + panel + '/"]');
  await link.waitFor();
  const popupEvent = context.waitForEvent('page');
  await link.click();
  const popup = await popupEvent;
  activePage = popup;
  await popup.waitForLoadState('domcontentloaded');
  if (phase === 'fixed') {
   await popup.waitForFunction(() => !location.hash.startsWith('#dashboard-hub='));
   for (const route of ['proxies', 'rules']) {
    const menu = popup.locator('a');
    await popup.waitForFunction(route => [...document.querySelectorAll('a')].some(a => new RegExp('/' + route + '/?(?:$|[?#])').test(a.getAttribute('href') || '')), route);
    const matching = await menu.evaluateAll((links, route) => links.map(a => a.getAttribute('href')).find(href => new RegExp('/' + route + '/?(?:$|[?#])').test(href || '')), route);
    const observed = waitForRead('/' + route);
    await popup.locator('a[href="' + matching + '"]').first().click();
    const { response, record } = await observed;
    assert.equal(response.status(), 200);
    const data = await response.json();
    if (route === 'proxies') record.selected = data.proxies['AGC-TEST']?.now;
    else record.rules = data.rules.map(rule => ({ type: rule.type, proxy: rule.proxy }));
   }
   const config = await waitForRead('/configs');
   config.record.mode = (await config.response.json()).mode;
   assert(responses.some(r => r.path === '/proxies' && r.status === 200 && r.selected === 'DIRECT'), panel + ': missing selected group');
   assert(responses.some(r => r.path === '/rules' && r.status === 200 && r.rules.some(rule => rule.proxy === 'AGC-TEST')), panel + ': missing rules');
   assert(responses.every(r => r.target === origin && r.status === 200), panel + ': wrong target or failed API');
   assert(responses.some(r => r.path === '/configs' && r.mode === 'rule'), panel + ': wrong core mode');
   for (const token of [undefined, 'wrong-synthetic-key']) {
    const response = await context.request.get(origin + '/rules', { headers: token ? { Authorization: 'Bearer ' + token } : {} });
    negativeAuthentication.push(response.status());
   }
   assert.deepEqual(negativeAuthentication, [401, 401]);
   assert.equal(await popup.evaluate(() => window.opener), null);
   assert.equal(errors.length, 0, errors.join('; '));
  } else {
   const attempt = await firstAttempt;
   const response = await attempt.response();
   baselineFirstAttempt = { target: new URL(attempt.url()).origin, path: new URL(attempt.url()).pathname, status: response ? response.status() : null };
   assert(!responses.some(r => r.target === origin && r.status === 200), panel + ': baseline unexpectedly authenticated');
  }
  results.push({ panel, target: new URL(popup.url()).origin, firstRequests: requests.slice(0, 4), baselineFirstAttempt, responses, negativeAuthentication, errors });
  fs.writeFileSync(output, JSON.stringify({ phase, results }, null, 2));
  await context.close();
 }
 {
  const context = await browser.newContext();
  const api = context.request;
  const checks = [];
  for (const token of [undefined, 'wrong-synthetic-key', secret]) {
   const response = await api.get(origin + '/rules', { headers: token ? { Authorization: 'Bearer ' + token } : {} });
   checks.push(response.status());
  }
  assert.deepEqual(checks, [401, 401, 200]);
  const probe = await context.newPage();
  await probe.goto(origin + '/ui/razord/');
  const websocketAuth = await probe.evaluate(async () => {
   const token = 'mihomo.auth.' + btoa('dashboard-hub-synthetic-only').replace(/=+$/, '');
   const results = [];
   for (const protocol of [undefined, 'mihomo.auth.d3Jvbmc', token]) {
    results.push(await new Promise(resolve => {
     const socket = protocol ? new WebSocket('ws://127.0.0.1:19090/traffic', protocol) : new WebSocket('ws://127.0.0.1:19090/traffic');
     socket.onopen = () => { socket.close(); resolve(true); };
     socket.onerror = () => resolve(false);
    }));
   }
   return results;
  });
  assert.deepEqual(websocketAuth, phase === 'fixed' ? [false, false, true] : [false, false, false]);
  const selected = await api.get(origin + '/proxies/AGC-TEST', { headers: { Authorization: 'Bearer ' + secret } });
  assert.equal((await selected.json()).now, 'DIRECT');
  fs.writeFileSync(output, JSON.stringify({ phase, results, authentication: checks, websocketAuth, selectedBeforeAndAfter: 'DIRECT' }, null, 2));
  await context.close();
 }
} catch (error) {
 const diagnostic = { panel: activePanel, error: error.message, requests: activeRequests };
 if (activePage && !activePage.isClosed()) {
  diagnostic.path = new URL(activePage.url()).pathname;
 }
 fs.writeFileSync(output + '.failure.json', JSON.stringify(diagnostic, null, 2));
 console.error(JSON.stringify(diagnostic));
 throw error;
} finally {
 await browser.close();
}
console.log(phase + ': ' + results.length + ' dashboards checked');
