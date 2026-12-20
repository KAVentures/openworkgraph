import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8');

test('Connections rows say where each agent telemetry signal stands', () => {
  const js = read('dashboard/connections.js');
  assert.doesNotThrow(() => new Function(js));
  for (const needle of ['/v1/agent-telemetry/diagnostics', 'claude_code_hooks', 'claude_code_otel_logs', 'codex_otel',
    'nothing received since OpenWorkGraph started', 'diagnostics.checks', 'c.action']) assert.ok(js.includes(needle), needle);
});

test('the Recording pill does not hide a blind sensor', () => {
  const js = read('dashboard/gateway_panel.js');
  assert.doesNotThrow(() => new Function(js));
  assert.ok(js.includes('missing_permissions') && js.includes('macOS permission missing') && js.includes("' · away'"));
});

test('the Recording pill says when Linux window titles cannot be read', () => {
  const js = read('dashboard/gateway_panel.js');
  assert.ok(js.includes("s.foreground_capture?.available===false") && js.includes("' · window titles unavailable'"));
  assert.ok(js.includes('s.foreground_capture.message'));
});
