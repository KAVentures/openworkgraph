import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const KEY = "openworkgraph_work_text_exclusions_v1";
const LOCAL = "openworkgraph_browser_site_exclusions_v1";
const source = readFileSync(new URL("../../browser_extension/browser_capture_exclusions.js", import.meta.url), "utf8");

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return {promise, resolve, reject};
}

function sensor() {
  const server = deferred(), local = deferred();
  let listener;
  const context = vm.createContext({chrome: {storage: {
    local: {get: key => (key === KEY ? server : local).promise},
    onChanged: {addListener: callback => { listener = callback; }},
  }}});
  vm.runInContext(source, context);
  return {
    api: context.OWGBrowserExclusions, server, local,
    change: (key, value, area = "local") => listener({[key]: {newValue: value}}, area),
  };
}

test("unloaded or failed policies prevent capture", async () => {
  const s = sensor();
  assert.equal(s.api.isExcluded("allowed.example", "Work"), true);
  s.server.resolve({});
  s.local.reject(new Error("storage unavailable"));
  await s.api.ready;
  assert.equal(s.api.isExcluded("allowed.example", "Work"), true);
  s.change(LOCAL, {hosts: []});
  assert.equal(s.api.isExcluded("allowed.example", "Work"), false);
});

test("new server exclusions supersede delayed startup read", async () => {
  const s = sensor();
  s.change(KEY, {hosts: ["private.example"], titles: ["confidential"]});
  s.server.resolve({[KEY]: {hosts: [], titles: []}});
  s.local.resolve({});
  await s.api.ready;
  assert.equal(s.api.isExcluded("sub.private.example", "Work"), true);
  assert.equal(s.api.isExcluded("allowed.example", "CONFIDENTIAL"), true);
  assert.equal(s.api.isExcluded("allowed.example", "Work"), false);
});

test("new local exclusions supersede delayed startup read independently", async () => {
  const s = sensor();
  s.change(LOCAL, {hosts: ["*.local.example"]});
  s.local.resolve({[LOCAL]: {hosts: ["old.example"]}});
  s.server.resolve({[KEY]: {hosts: ["server.example"], titles: []}});
  await s.api.ready;
  assert.equal(s.api.isExcluded("sub.local.example", "Work"), true);
  assert.equal(s.api.isExcluded("server.example", "Work"), true);
  assert.equal(s.api.isExcluded("old.example", "Work"), false);
  assert.equal(s.api.isExcluded("notlocal.example", "Work"), false);
});

test("live server refresh supersedes a rejected startup read", async () => {
  const s = sensor();
  s.api.setPolicy({hosts: ["protected.example"], titles: []});
  s.server.reject(new Error("stale read failed"));
  s.local.resolve({});
  await s.api.ready;
  assert.equal(s.api.isExcluded("protected.example", "Work"), true);
  assert.equal(s.api.isExcluded("allowed.example", "Work"), false);
});

test("local update survives rejected startup read", async () => {
  const s = sensor();
  s.change(LOCAL, {hosts: ["local.example"]});
  s.local.reject(new Error("stale read failed"));
  s.server.resolve({});
  await s.api.ready;
  assert.equal(s.api.isExcluded("local.example", "Work"), true);
  assert.equal(s.api.isExcluded("allowed.example", "Work"), false);
});

test("deleted server snapshot restores defaults without clearing local policy", async () => {
  const s = sensor();
  s.server.resolve({[KEY]: {hosts: [], titles: []}});
  s.local.resolve({[LOCAL]: {hosts: ["local.example"]}});
  await s.api.ready;
  assert.equal(s.api.isExcluded("allowed.example", "Bank account"), false);
  s.change(KEY, undefined);
  assert.equal(s.api.isExcluded("allowed.example", "Bank account"), true);
  assert.equal(s.api.isExcluded("local.example", "Work"), true);
  s.change(LOCAL, undefined);
  assert.equal(s.api.isExcluded("local.example", "Work"), false);
});

test("ignores notifications from other storage areas", async () => {
  const s = sensor();
  s.change(KEY, {hosts: [], titles: []}, "sync");
  s.server.resolve({[KEY]: {hosts: ["protected.example"], titles: []}});
  s.local.resolve({});
  await s.api.ready;
  assert.equal(s.api.isExcluded("protected.example", "Work"), true);
});
