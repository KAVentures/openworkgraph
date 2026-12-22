// Basic mode must say what is and is not being recorded.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const file = fileURLToPath(new URL('../../dashboard/basic_mode.js', import.meta.url));
const {captureHero, captureLimits, fmtDuration} = createRequire(import.meta.url)(file);

const LIVE = {state: 'recording', collector_alive: true, collector_heartbeat_age_seconds: 3, missing_permissions: [], away: false,
  settings_file: {state: 'ok', damaged: false}};
const X11 = {session_type: 'x11', desktop: 'x11', method: 'xdotool', available: true, reason: '', message: '', screenshots: 'available'};
const BLIND = {session_type: 'wayland', desktop: 'gnome', method: 'none', available: false, reason: 'wayland_backend_not_selected',
  message: 'GNOME on Wayland does not let apps read the active window. Start OpenWorkGraph with OWG_WAYLAND_BACKEND=gnome.', screenshots: 'unavailable'};
const READABLE_WAYLAND = {...BLIND, method: 'window-calls', available: true, reason: '', message: ''};
// The two shapes ConfigRead.status() in shared/config_file.py returns for a damaged file.
const LAST_SAVED = {state: 'damaged', damaged: true, reason: 'x', never_record_lists: 'last_saved_lists', message: 'The settings file config.json is damaged. The last lists are used.'};
const EXCLUDED = {...LAST_SAVED, never_record_lists: 'everything_excluded', message: 'The settings file config.json is damaged. Only active time is recorded.'};
const FULL = {mode: 'full'}, OFF = {mode: 'off'};
const hero = (capture, screen = OFF, more = {}) => captureHero({capture, screen, ...more});

test('a recorder that sees everything keeps the plain wording', () => {
  for (const capture of [LIVE, {...LIVE, foreground_capture: X11}]) {
    assert.equal(captureLimits(capture, FULL), null);
    const view = hero(capture, FULL, {tools: 2, aiOn: true});
    assert.deepEqual([view.title, view.sub, view.dot], ['Recording your work', '2 tools · AI apps can read it · nothing shared', 'rec']);
    assert.equal(view.privacy, 'On. Pause any time; nothing from a paused stretch is ever recorded.');
  }
  assert.equal(hero(LIVE, OFF, {engaged: 5400}).title, '1h 30m of work recorded so far');
});

test('unreadable window titles are stated with the recorder\'s own reason, also after work was recorded', () => {
  const view = hero({...LIVE, foreground_capture: BLIND}, OFF, {engaged: 5400});
  assert.equal(view.title, 'Recording without window titles');
  assert.equal(view.sub, BLIND.message);
  assert.equal(view.dot, 'paused');
  assert.ok(view.privacy.startsWith('On, with limits. GNOME on Wayland'));
});

test('missing screenshots are only a limit while full screen capture is on', () => {
  const capture = {...LIVE, foreground_capture: READABLE_WAYLAND};
  assert.equal(hero(capture, OFF).title, 'Recording your work');
  assert.equal(hero(capture, null).title, 'Recording your work');
  const view = hero(capture, FULL);
  assert.equal(view.title, 'Recording without screenshots');
  assert.match(view.sub, /Full screen capture is on.*X11.*Privacy/);
  assert.equal(hero({...LIVE, foreground_capture: BLIND}, FULL).title, 'Recording without window titles or screenshots');
  assert.match(hero({...LIVE, foreground_capture: {...BLIND, session_type: 'none'}}, FULL).sub, /no graphical desktop/);
});

test('a recorder that stopped reporting is not shown as recording, away or lacking permission', () => {
  const stale = {...LIVE, collector_alive: false, collector_heartbeat_age_seconds: 7200, away: true, missing_permissions: ['accessibility'], foreground_capture: BLIND};
  const view = hero(stale, FULL, {engaged: 5400});
  assert.equal(view.title, 'Waiting for the recorder');
  assert.match(view.sub, /last reported 2h 0m ago and nothing new is being recorded/);
  assert.equal(view.dot, 'paused');
  assert.doesNotMatch(view.privacy, /^On\. /);
  assert.match(view.privacy, /last reported 2h 0m ago/);
  assert.match(hero({...stale, collector_heartbeat_age_seconds: null}).sub, /has not reported/);
});

test('without a status nothing is claimed', () => {
  for (const capture of [null, undefined, {}]) {
    const view = hero(capture, FULL, {engaged: 5400});
    assert.equal(view.title, 'Checking the recorder…');
    assert.notEqual(view.dot, 'rec');
    assert.doesNotMatch(view.privacy, /^On/);
  }
});

test('a damaged settings file names the settings in force', () => {
  const saved = hero({...LIVE, settings_file: LAST_SAVED}, FULL);
  assert.deepEqual([saved.title, saved.sub, saved.dot], ['Recording with your last saved settings', LAST_SAVED.message, 'paused']);
  const both = hero({...LIVE, settings_file: LAST_SAVED, foreground_capture: BLIND}, FULL);
  assert.equal(both.title, 'Recording with your last saved settings, without window titles');
  assert.equal(both.sub, `${LAST_SAVED.message} ${BLIND.message}`);
  const none = hero({...LIVE, settings_file: EXCLUDED, foreground_capture: BLIND}, FULL);
  assert.deepEqual([none.title, none.sub], ['Recording active time only', EXCLUDED.message]);
  assert.ok(none.privacy.startsWith('On, with limits. '));
});

test('paused, stopped, demo, permission and away keep their own wording', () => {
  const limited = {...LIVE, collector_alive: false, foreground_capture: BLIND};
  assert.equal(hero({...limited, state: 'paused'}).title, 'Recording is paused');
  assert.equal(hero({...limited, state: 'stopped'}).title, 'Recording is stopped');
  assert.equal(hero({...limited, demo: true}).title, 'Showing demo data');
  const blocked = hero({...LIVE, missing_permissions: ['accessibility']});
  assert.equal(blocked.title, 'Recorder needs permission');
  assert.match(blocked.privacy, /^On, but .*permission/);
  assert.equal(hero({...LIVE, away: true}).title, 'Recorder is away');
});

test('durations are plain', () => {
  assert.deepEqual([fmtDuration(12), fmtDuration(125), fmtDuration(7200), fmtDuration('x')], ['12s', '2 min', '2h 0m', '0s']);
});

test('without a module system the functions are a browser global', () => {
  const context = vm.createContext({});
  vm.runInContext(fs.readFileSync(file, 'utf8'), context);
  assert.equal(typeof context.OWGBasicCaptureStatus.captureHero, 'function');
});
