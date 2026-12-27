// The dashboard must notice when AI apps cannot use the person's work, and say what is missing.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const {aiSetup} = createRequire(import.meta.url)(fileURLToPath(new URL('../../dashboard/basic_mode.js', import.meta.url)));
const app = (id, on, more = {}) => ({id, label: id, detected: true, mcp: {installed: on, on, ...more}});
const setup = (more = {}) => ({answered: true, apps_asked_about: ['Claude', 'Cursor'], changes: [], read_this_run: false, ...more});
const ON = {enabled: true, resets_on_restart: false}, OFF = {enabled: false, resets_on_restart: false};
const see = (clients, access, answers = setup(), more = {}) => aiSetup({clients, access, setup: answers, ...more});

test('the question comes first, and only until it is answered', () => {
  assert.equal(see([app('Claude', false)], OFF, setup({answered: false})).state, 'ask');
  assert.equal(see([], OFF, setup({answered: false})).state, 'ask');
  const later = see([app('Claude', false)], OFF);
  assert.deepEqual([later.state, later.action], ['off', 'Turn on AI']);
});

test('each missing part is named', () => {
  assert.match(see([app('Claude', true)], OFF).text, /Claude can't use your work, because AI access is off/);
  assert.match(see([app('Claude', true)], {enabled: false, resets_on_restart: true}).text, /restarted, as you chose/);
  assert.deepEqual([see([app('Claude', false)], ON).state, see([app('Claude', false)], ON).action], ['finish', 'Connect an app']);
  assert.match(see([], ON).text, /no AI app was found/);
  assert.equal(see([], ON, setup(), {noAppHidden: true}).state, 'on');
  assert.match(see([app('Claude', true, {restart_needed: {}})], ON).text, /Quit and reopen Claude/);
});

test('a new app is offered once and can be declined', () => {
  const clients = [app('Claude', true), app('Codex', false)];
  const found = see(clients, ON);
  assert.deepEqual([found.state, found.fresh.map(c => c.id), found.skip], ['finish', ['Codex'], true]);
  assert.equal(see(clients, ON, setup({apps_asked_about: ['Claude', 'Codex']})).state, 'on');
});

test('nothing is asked when it works, also for an app set up by hand, or while it is unknown or a demo', () => {
  assert.equal(see([app('Claude', true)], ON).state, 'on');
  assert.equal(see([], ON, setup({read_this_run: true})).state, 'on');
  assert.equal(see(null, ON), null);
  assert.equal(see([app('Claude', false)], OFF, setup({answered: false}), {demo: true}), null);
});
