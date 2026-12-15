/* First-party dashboard lifecycle registry. Existing scripts keep their build
 * functions and original DOM-ready registration order. No work content leaves
 * the browser; the optional pilot reports only a fixed module identifier. */
(function () {
  'use strict';
  const config = window.__owgDashboardModuleConfig || {};
  const declared = config.modules || {};
  const inventoryProvided = Object.prototype.hasOwnProperty.call(config, 'modules');
  const registered = new Set();
  const reported = new Set();
  const extensions = new Set();
  const bodyExtensions = new Set();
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
    if (inventoryProvided && !Object.prototype.hasOwnProperty.call(declared, key)) return;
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

  function reportInteraction(event) {
    if (config.usageEnabled !== true || !event.isTrusted || document.hidden) return;
    const target = event.target;
    if (!target || typeof target.closest !== 'function') return;
    const control = target.closest('button, a[href], input, select, textarea, summary, [role="button"]');
    if (!control || control.disabled) return;
    for (const [key, spec] of Object.entries(declared)) {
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
      }).catch(() => {});
      break;
    }
  }

  document.addEventListener('click', reportInteraction, {capture:true, passive:true});
  // Static fixtures without server inventory preserve their previous behavior.
  function enabled(key) {
    return !inventoryProvided || Object.prototype.hasOwnProperty.call(declared, key);
  }
  // Subfeatures may have their own route group but share a parent card.
  // A server inventory is authoritative; unknown keys cannot mount.
  function featureEnabled(key) {
    if (!Object.prototype.hasOwnProperty.call(config, 'features')) return true;
    return Object.prototype.hasOwnProperty.call(config.features || {}, key) && config.features[key] === true;
  }
  window.owgDashboardModules = Object.freeze({register, registerExtension, enabled, featureEnabled});
})();
