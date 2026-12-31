import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import fs from 'node:fs';

const source = fs.readFileSync(new URL('../../dashboard/gateway_panel.js', import.meta.url), 'utf8');
const PERSONAL = {sharing_destination: 'owg_cloud', enrolled: true, gateway_enabled: true, gateway_url: 'https://gateway.example'};

function node() {
  const classes = new Set(), attributes = {};
  return {textContent: '', disabled: true, dataset: {}, attributes,
    classList: {toggle: (name, on) => on ? classes.add(name) : classes.delete(name), contains: name => classes.has(name)},
    setAttribute: (name, value) => { attributes[name] = value; }};
}

function dashboard(status, {confirmed = true} = {}) {
  const chip = node(), line = node(), title = node(), text = node(), button = node();
  line.textContent = 'Stored only on this computer';
  const card = {querySelector: selector => ({'[data-cloud-title]': title, '[data-cloud-text]': text, '[data-cloud-switch]': button})[selector]};
  const posted = [], asked = [], tabs = [], modals = [], toasts = [];
  const state = {status};
  const window = {__owgAuthReady: Promise.resolve(), activateTab: tab => tabs.push(tab), toast: message => toasts.push(message)};
  const context = vm.createContext({window, Date, setTimeout, alert() {}, refreshGatewayPanel: () => window.refreshGatewayPanel(), openModal: (...args) => modals.push(args),
    confirm: question => { asked.push(question); return confirmed; },
    document: {addEventListener() {}, querySelectorAll: selector => selector === '[data-cloud]' ? [card] : [],
      querySelector: selector => ({'#gatewayStatusChip': chip, '.privacy-line': line, '#personalLinkStart': {}, '#personalLinkCancel': {}})[selector] || null},
    fetch: async (url, options) => {
      if (url === '/v1/gateway-sharing') {
        const {enabled} = JSON.parse(options.body); posted.push(enabled);
        state.status = {...state.status, mode: enabled ? 'connected' : 'connected_paused', sharing_paused: !enabled};
      }
      if (!state.status) throw new Error('down');
      return {ok: true, json: async () => state.status};
    }});
  vm.runInContext(source, context);
  return {window, chip, line, title, text, button, posted, asked, tabs, modals, toasts, state, refresh: () => window.refreshGatewayPanel()};
}

test('a computer that was never linked says local only, and the switch opens sign-in without sending anything', async () => {
  const d = dashboard({mode: 'local_only', sharing_destination: 'none'});
  await d.refresh();
  assert.equal(d.chip.textContent, 'Cloud: off · local only');
  assert.equal(d.chip.classList.contains('off'), false);
  assert.equal(d.button.attributes['aria-checked'], 'false');
  assert.equal(d.line.textContent, 'Stored only on this computer');
  await d.button.onclick();
  assert.match(d.modals[0][2], /Sign-in alone does not upload evidence/);
  assert.deepEqual(d.posted, []);
  assert.equal(d.button.attributes['aria-checked'], 'false');
});

test('cloud on is said everywhere, and off again takes one confirmed click', async () => {
  const d = dashboard({...PERSONAL, mode: 'connected'});
  await d.refresh();
  assert.equal(d.chip.textContent, 'Cloud: on');
  assert.ok(d.chip.classList.contains('on'));
  assert.equal(d.button.attributes['aria-checked'], 'true');
  assert.match(d.line.textContent, /sent to your OWG cloud account/);
  await d.button.onclick();
  assert.deepEqual(d.posted, [false]);
  assert.equal(d.chip.textContent, 'Cloud: off · local only');
  assert.match(d.text.textContent, /What you sent before stays in your OWG account/);
  assert.equal(d.line.textContent, 'Stored only on this computer');
  await d.button.onclick();
  assert.deepEqual(d.posted, [false, true]);
  assert.match(d.asked[1], /Turn cloud on\?/);
  assert.equal(d.button.disabled, false);
});

test('saying no to the question changes nothing', async () => {
  for (const mode of ['connected', 'connected_paused']) {
    const d = dashboard({...PERSONAL, mode}, {confirmed: false});
    await d.refresh();
    await d.button.onclick();
    assert.deepEqual(d.posted, []);
    assert.equal(d.button.attributes['aria-checked'], mode === 'connected' ? 'true' : 'false');
  }
});

test('a failing upload is not shown as working, and an unknown status is never shown as off', async () => {
  const failing = dashboard({...PERSONAL, mode: 'connected', last_error: 'timeout'});
  await failing.refresh();
  assert.equal(failing.chip.textContent, 'Cloud: on · not sending');
  assert.ok(failing.chip.classList.contains('off') && !failing.chip.classList.contains('on'));
  const down = dashboard(null);
  await down.refresh();
  assert.equal(down.chip.textContent, 'Cloud: status unavailable');
  assert.equal(down.button.disabled, true);
});

test('an organization is named as such, and the demo and a removed computer cannot be switched on', async () => {
  const org = dashboard({...PERSONAL, sharing_destination: 'organization', mode: 'connected'});
  await org.refresh();
  assert.equal(org.chip.textContent, 'Organization sharing: on');
  assert.match(org.text.textContent, /sent to your organization/);
  org.window.openCloudSettings();
  assert.deepEqual(org.tabs, ['organization']);
  const demo = dashboard({mode: 'demo_local_only', sharing_destination: 'none'});
  await demo.refresh();
  await demo.button.onclick();
  assert.equal(demo.toasts.length, 1);
  const removed = dashboard({...PERSONAL, mode: 'revoked'});
  await removed.refresh();
  await removed.button.onclick();
  assert.deepEqual(removed.tabs, ['organization']);
  assert.deepEqual([...demo.posted, ...demo.modals, ...removed.posted, ...removed.modals], []);
});
