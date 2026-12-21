/* First-party dashboard lifecycle registry. Existing scripts keep their build
 * functions and original DOM-ready registration order. No work content leaves
 * the browser; the optional pilot reports only a fixed module identifier. */
(function () {
  'use strict';
  const config = window.__owgDashboardModuleConfig || {};
  // Snapshot startup policy before loading companions. Later writes to the
  // public bootstrap object must not enable a feature or opt into reporting.
  const usageEnabled = config.usageEnabled === true;
  const declared = new Map(Object.entries(config.modules || {}).map(([key, spec]) =>
    [key, {card: spec?.card, panel: spec?.panel}]));
  const features = new Map(Object.entries(config.features || {}));
  const companions = new Map(Object.entries(config.companions || {}));
  const featurePolicy = Object.prototype.hasOwnProperty.call(config, 'features');
  const inventoryProvided = Object.prototype.hasOwnProperty.call(config, 'modules');
  const registered = new Set();
  const reported = new Set();
  const extensions = new Set();
  const bodyExtensions = new Set();
  // Explicit versioned interfaces for first-party process workbench helpers.
  // This is a compatibility boundary, not a sandbox or permission grant.
  const contractSpecs = new Map([
    ['event-log-signals-v1', ['event-log', ['bind']]],
    ['event-log-predictions-v1', ['event-log', ['bind']]],
    ['event-log-domain-packs-v1', ['event-log', ['bind']]],
    ['event-log-object-review-v1', ['event-log', ['bind']]],
    ['event-log-conformance-v1', ['event-log', ['bind']]],
    ['event-log-analysis-v1', ['event-log', ['bind']]],
    ['event-log-temporal-v1', ['event-log', ['bind']]],
    ['event-log-comparison-v1', ['event-log', ['bind']]],
    ['event-log-organization-v1', ['event-log', ['bind']]],
    ['event-log-case-filter-v1', ['event-log', ['bind']]],
    ['process-designer-v1', ['process-mining', ['open','reset','hasDraft','reviewedDraft']]],
    ['process-design-model-v1', ['process-mining', ['validateRules']]],
    ['decision-ledger-v1', ['process-mining', ['render']]],
    ['agent-starter-v1', ['process-mining', ['prepare']]],
    ['process-mining-v1', ['process-mining', ['setReference','showSourcePreview','useSharedCaseImport','withdrawSharedCaseImport','analyzeSharedCaseImport']]],
    ['process-catalog-v1', ['process-catalog', ['saveDesigner','draftObserved','draftDiscovered','openSaved']]],
    ['process-catalog-workforce-v1', ['process-catalog', ['install','installJournalWorkbench']]],
    ['process-csv-mapping-v1', ['process-mining', ['inspectText','inspectFile','prepareSharedCaseImport']]],
    ['process-case-join-v1', ['process-mining', ['install','reset']]],
    ['process-graph-v1', ['process-catalog', ['layout','draw','drawObserved']]],
    ['process-rule-editor-v1', ['process-catalog', ['render','parseCondition']]],
    ['process-decision-editor-v1', ['process-catalog', ['render','summary']]],
    ['opportunity-review-v1', ['process-mining', ['render','reset']]]
  ]);
  // Dependency declarations are scoped to inventoried source assets. These
  // are late-bound interface dependencies, not import/startup dependencies.
  const consumerSpecs = new Map([
    ['process-designer', ['process-mining', ['decision-ledger-v1','process-catalog-v1','agent-starter-v1']]],
    ['process-decisions', ['process-mining', ['process-design-model-v1']]],
    ['process-case-join', ['process-mining', ['process-mining-v1','process-csv-mapping-v1']]],
    ['process-mining', ['process-mining', ['process-csv-mapping-v1','process-case-join-v1','process-graph-v1','opportunity-review-v1','process-designer-v1','process-catalog-v1']]],
    ['process-catalog', ['process-catalog', ['process-graph-v1','process-rule-editor-v1','process-decision-editor-v1','process-designer-v1','process-mining-v1','process-catalog-workforce-v1']]],
    ['process-catalog-workforce', ['process-catalog', ['process-catalog-v1']]],
    ['event-log-workspace', ['event-log', ['process-graph-v1','process-catalog-v1','event-log-signals-v1','event-log-predictions-v1','event-log-domain-packs-v1','event-log-object-review-v1','event-log-conformance-v1','event-log-analysis-v1','event-log-temporal-v1','event-log-comparison-v1','event-log-organization-v1','event-log-case-filter-v1']]]
  ]);
  const contracts = new Map();

  function publishContract(owner, name, api) {
    const spec = contractSpecs.get(name);
    if (!spec || spec[0] !== owner || !featureEnabled(owner)
        || contracts.has(name) || !api || typeof api !== 'object') return false;
    const methods = spec[1];
    if (!methods.every(method => Object.prototype.hasOwnProperty.call(api, method)
                                 && typeof api[method] === 'function')) return false;
    // Do not expose mutable state or undeclared methods through this interface.
    contracts.set(name, Object.freeze(Object.fromEntries(methods.map(method => [method, api[method]]))));
    return true;
  }

  function resolveContract(name) {
    const spec = contractSpecs.get(name);
    return spec && featureEnabled(spec[0]) ? contracts.get(name) : undefined;
  }

  function consumeContract(asset, name) {
    const consumer = consumerSpecs.get(asset);
    if (!consumer || !featureEnabled(consumer[0]) || !consumer[1].includes(name)) return undefined;
    return resolveContract(name);
  }
  let bodyObserver;

  function onReady(build) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', build, {once:true});
    } else {
      build();
    }
  }

  function register(key, build) {
    if (typeof build !== 'function' || registered.has(key)) return;
    // Standalone fixtures have no inventory. The real server does; a stale
    // cached script must not mount a card omitted by that startup policy.
    if (!enabled(key)) return;
    registered.add(key);
    onReady(() => build());
  }

  // First-party companions sharing an existing feature/card. They do not
  // become separate usage counters or obtain any API permission.
  function registerExtension(owner, key, build, observeBody = false) {
    if (typeof owner !== 'string' || typeof key !== 'string'
        || !/^[a-z0-9-]+$/.test(owner) || !/^[a-z0-9-]+$/.test(key)
        || typeof build !== 'function' || extensions.has(key)
        || !featureEnabled(owner)) return;
    if (inventoryProvided && companions.get(key) !== owner) return;
    extensions.add(key);
    onReady(() => {
      if (observeBody === true) {
        bodyExtensions.add(build);
        if (!bodyObserver) {
          bodyObserver = new MutationObserver(() => {
            // One failing companion must not suppress the other renders.
            for (const render of [...bodyExtensions]) {
              try { render(); }
              catch (error) {
                if (typeof globalThis.reportError === 'function') globalThis.reportError(error);
                else globalThis.console?.error(error);
              }
            }
          });
          bodyObserver.observe(document.body, {childList:true, subtree:true});
        }
      }
      build();
    });
  }

  function offerFeedback(card, key) {
    const group = document.createElement('div');
    group.setAttribute('role','group');
    group.setAttribute('aria-label','Optional local feedback');
    group.append('Was this useful? Only totals are saved on this device. ');
    let submitted = false;
    for (const [label, rating] of [['Yes','helpful'], ['No','unhelpful']]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      button.addEventListener('click', async event => {
        if (submitted || !event.isTrusted || document.hidden || config.usageEnabled !== true) return;
        submitted = true;
        group.setAttribute('role','status');
        group.replaceChildren('Saving feedback…');
        try {
          const response = await window.fetch('/v1/module-usage/dashboard/' + encodeURIComponent(key), {
            method:'POST', cache:'no-store', redirect:'error', headers:{'X-OWG-Utility':rating}
          });
          if (response.status !== 204) throw new Error();
          group.textContent = 'Feedback saved locally.';
        } catch {
          group.textContent = 'Could not confirm local feedback.';
        }
      });
      group.append(button);
    }
    card.append(group);
  }

  function reportInteraction(event) {
    if (!usageEnabled || config.usageEnabled !== true || !event.isTrusted || document.hidden) return;
    const target = event.target;
    if (!target || typeof target.closest !== 'function') return;
    const control = target.closest('button, a[href], input, select, textarea, summary, [role="button"]');
    if (!control || control.disabled) return;
    for (const [key, spec] of declared) {
      if (!registered.has(key) || reported.has(key)) continue;
      const card = document.getElementById(spec.card);
      const panel = document.getElementById(spec.panel);
      if (!card || !panel || panel.hidden || card.hidden || !card.contains(control)) continue;
      if (!panel.contains(card) || card.getClientRects().length === 0) continue;
      // At most one explicit interaction per module per loaded page.
      // No automatic retries, no timestamps or DOM text in the request.
      reported.add(key);
      void window.fetch('/v1/module-usage/dashboard/' + encodeURIComponent(key), {
        method:'POST', cache:'no-store'
      }).then(response => {
        if (response.status === 204 && config.usageEnabled === true && card.isConnected) offerFeedback(card, key);
      }).catch(() => {});
      break;
    }
  }

  document.addEventListener('click', reportInteraction, {capture:true, passive:true});
  // Static fixtures without server inventory preserve their previous behavior.
  function enabled(key) {
    return (!inventoryProvided || declared.has(key)) && featureEnabled(key);
  }
  // Subfeatures may have their own route group but share a parent card.
  // A server inventory is authoritative; unknown keys cannot mount.
  function featureEnabled(key) {
    if (!featurePolicy) return !inventoryProvided || declared.has(key);
    return features.get(key) === true;
  }
  window.owgDashboardModules = Object.freeze({register, registerExtension, enabled, featureEnabled, publishContract, resolveContract, consumeContract});
})();
