from __future__ import annotations

import json
import os
import sys
from typing import Any

from fastapi import Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from shared.lifespan import extend_lifespan
from .local_auth import (
    bearer_matches,
    browser_server_proof,
    approve_browser_pair_request,
    browser_pair_request_status,
    consume_browser_pair_request,
    consume_export_ticket,
    consume_pairing_code,
    create_dashboard_session,
    dashboard_session_valid,
    ensure_browser_secret,
    ensure_dashboard_reopen_token,
    exchange_dashboard_bootstrap,
    issue_export_ticket,
    local_security_note,
    new_browser_pair_request,
    new_pairing_code,
    verify_browser_authorization,
)
from .main import DASHBOARD, app
from .export_window import selection
from urllib.parse import urlencode

COLLECTOR_ROUTES = {("POST", "/v1/events"), ("POST", "/v1/heartbeat")}
BROWSER_ROUTES = {
    ("GET", "/v1/browser-context"),
    ("POST", "/v1/browser-events"),
    ("POST", "/v1/browser-heartbeat"),
    ("POST", "/v1/work-text/ingest"),
}
BROWSER_PATHS = {path for _, path in BROWSER_ROUTES}
# The OAuth callback is a browser redirect; its single-use PKCE state is its authentication.
PUBLIC_PATHS = {"/health", "/v1/connector-oauth/callback"}
EXTENSION_PREFIXES = ("chrome-extension://", "moz-extension://", "safari-web-extension://")
BLOCKED_DEV_PATHS = {"/openapi.json", "/redoc"}
ALLOWED_LOCAL_HOSTS = {"127.0.0.1", "localhost", "testserver", "::1"}


def _json_error(detail: str, status: int) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def _extension_cors(response: Response, origin: str) -> Response:
    if origin.startswith(EXTENSION_PREFIXES):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "content-type, authorization"
        response.headers["Access-Control-Max-Age"] = "300"
    return response


def _request_host_allowed(request: Request) -> bool:
    raw = str(request.headers.get("host") or "").strip().lower()
    if not raw:
        return False
    if raw.startswith("[") and "]" in raw:
        hostname = raw[1:raw.index("]")]
    elif ":" in raw:
        hostname = raw.rsplit(":", 1)[0]
    else:
        hostname = raw
    return hostname in ALLOWED_LOCAL_HOSTS


def _dashboard_authenticated(request: Request) -> bool:
    raw = str(request.headers.get("authorization") or "")
    if not raw.lower().startswith("owg-session "):
        return False
    return dashboard_session_valid(raw[len("owg-session "):].strip())


def _api_authenticated(request: Request) -> bool:
    return bearer_matches(request.headers.get("authorization")) or _dashboard_authenticated(request)


def _bootstrap_script() -> str:
    """Authenticate the launched dashboard without exposing a host-scoped cookie."""
    return r"""
<script>
(() => {
  const nativeFetch = window.fetch.bind(window);
  const SESSION_KEY = 'owg_dashboard_session_v1';
  let dashboardSession = sessionStorage.getItem(SESSION_KEY) || '';
  const fragment = new URLSearchParams((location.hash || '').replace(/^#/, ''));
  const bootstrap = fragment.get('bootstrap') || '';
  const directSession = fragment.get('session') || '';
  if (bootstrap || directSession) history.replaceState(null, '', location.pathname + location.search);
  if (directSession) {
    dashboardSession = directSession;
    sessionStorage.setItem(SESSION_KEY, dashboardSession);
  }

  window.__owgAuthReady = (async () => {
    if (dashboardSession) return true;
    if (!bootstrap) return false;
    try {
      const r = await nativeFetch('/v1/dashboard-session', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({bootstrap}),
        cache: 'no-store'
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.session) return false;
      dashboardSession = String(d.session);
      sessionStorage.setItem(SESSION_KEY, dashboardSession);
      return true;
    } catch (_) { return false; }
  })();

  function showSessionRecovery() {
    if (document.getElementById('owgSessionRecovery')) return;
    const banner = document.createElement('div');
    banner.id = 'owgSessionRecovery';
    banner.setAttribute('role', 'alert');
    banner.style.cssText = 'position:sticky;top:0;z-index:9999;padding:12px 16px;background:#fff3cd;color:#332700;border:2px solid #8a6900;font:inherit';
    banner.textContent = 'OpenWorkGraph session expired or the local observer restarted. Reopen the dashboard from the current OpenWorkGraph launcher to restore access. No action was submitted.';
    document.body.prepend(banner);
  }
  function markSessionLost() {
    window.__owgAuthLost = true;
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', showSessionRecovery, {once:true});
    } else {
      showSessionRecovery();
    }
  }

  window.fetch = async (input, init={}) => {
    const url = typeof input === 'string' ? input : String(input?.url || '');
    if (!url.startsWith('/v1/') || url === '/v1/dashboard-session' || url === '/v1/dashboard-session/reopen') return nativeFetch(input, init);
    const authenticated = await window.__owgAuthReady;
    const headers = new Headers(init.headers || (typeof Request !== 'undefined' && input instanceof Request ? input.headers : undefined));
    if (authenticated && dashboardSession && !headers.has('Authorization')) {
      headers.set('Authorization', `OWG-Session ${dashboardSession}`);
    }
    const response = await nativeFetch(input, {...init, headers});
    if (response.status === 401 && !dashboardSession) {
      // Opened without a valid launch link (for example a tab kept open across a
      // restart): the dashboard shows a banner explaining how to reopen it.
      markSessionLost();
    }
    if (response.status === 401 && dashboardSession) {
      let detail = '';
      try { detail = String((await response.clone().json())?.detail || ''); } catch (_) {}
      if (detail === 'authentication required') {
        markSessionLost();
        dashboardSession = '';
        sessionStorage.removeItem(SESSION_KEY);
      }
    }
    return response;
  };

  document.addEventListener('DOMContentLoaded', () => {
    const nativeToast = window.toast;
    if (typeof nativeToast !== 'function') return;
    window.toast = function(message) {
      if (window.__owgAuthLost && String(message || '') === 'Could not reach the local observer. Is the launcher still running?') {
        return nativeToast('OpenWorkGraph was restarted. Use the dashboard opened by the current launcher.');
      }
      return nativeToast(message);
    };
  });
})();
</script>
"""


def _connection_override_script() -> str:
    """Add stdio-first MCP setup, per-run AI access, audit visibility and safe exports."""
    return r"""
<script>
(() => {
  async function jsonCall(url, options={}){
    await window.__owgAuthReady;
    const r=await fetch(url,{cache:'no-store',...options});
    let d={}; try{d=await r.json();}catch(_){}
    if(!r.ok) throw new Error(d.detail||d.error||'OpenWorkGraph request failed');
    return d;
  }

  window.downloadExport = async function(fmt){
    try{
      const raw=rawEnabled();
      const redactNames=!!document.querySelector('#redactNames')?.checked;
      const d=await jsonCall('/v1/export-ticket',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({format:String(fmt||''),...(window.owgEvidenceSelection?.()||{scope:'current'}),include_raw:raw,redact_names:redactNames})
      });
      const a=document.createElement('a');
      a.href=d.url;
      a.style.display='none';
      document.body.appendChild(a);
      a.click();
      a.remove();
    }catch(e){
      openModal('Export unavailable','Local security',`<p>${esc(e.message||'Could not authorize this export.')}</p><div class="note">If OpenWorkGraph restarted, reopen the dashboard from the launcher and try again.</div>`);
    }
  };

  async function connectionConfig(){return jsonCall('/v1/mcp-connection-config');}
  async function setAiAccess(enabled){return jsonCall('/v1/ai-access',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:!!enabled})});}
  async function httpMcp(action){return jsonCall('/v1/mcp-http',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});}
  async function ensureAiAccess(){const s=await jsonCall('/v1/ai-access');if(!s.enabled)await setAiAccess(true);}
  function stdioObject(c){return {command:c.command,args:c.args,env:c.env||{}};}

  window.connectCursor = async function(){
    try{
      await ensureAiAccess();
      const c=await connectionConfig();
      const config=b64(JSON.stringify(stdioObject(c)));
      window.location.href=`cursor://anysphere.cursor-deeplink/mcp/install?name=OpenWorkGraph&config=${encodeURIComponent(config)}`;
      setTimeout(refreshAiPanel,800);
    }catch(e){openModal('Connection unavailable','Local security',`<p>${esc(e.message||'Could not create the local MCP connection.')}</p><div class="note">Reopen the dashboard from the OpenWorkGraph launcher and try again.</div>`);}
  };

  window.connectVSCode = async function(){
    try{
      await ensureAiAccess();
      const c=await connectionConfig();
      const config={name:'OpenWorkGraph',...stdioObject(c)};
      window.location.href=`vscode:mcp/install?${encodeURIComponent(JSON.stringify(config))}`;
      setTimeout(refreshAiPanel,800);
    }catch(e){openModal('Connection unavailable','Local security',`<p>${esc(e.message||'Could not create the VS Code MCP connection.')}</p>`);}
  };

  window.downloadClaudeConnector = async function(){
    try{
      await ensureAiAccess();
      const r=await fetch('/v1/claude-mcpb',{cache:'no-store'});
      if(!r.ok)throw new Error('Could not build the Claude connector.');
      const blob=await r.blob();
      const href=URL.createObjectURL(blob);
      const a=document.createElement('a');
      a.href=href;a.download='OpenWorkGraph-Claude.mcpb';a.style.display='none';
      document.body.appendChild(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(href),5000);
      openModal('Claude connector downloaded','One-time install',`<ol class="steps"><li>Open <strong>OpenWorkGraph-Claude.mcpb</strong> from your Downloads folder.</li><li>Claude Desktop will show the connector and ask you to install/approve it.</li><li>After that, Claude can start OpenWorkGraph's local MCP automatically whenever it needs it.</li></ol><div class="note">You do not need to edit JSON, copy a port, or manage a bearer token. OpenWorkGraph's AI access switch is still checked on every tool call.</div><div class="modal-actions"><button class="secondary" onclick="openClaudeApp()">Open Claude Desktop</button></div>`);
      refreshAiPanel();
    }catch(e){openModal('Claude connector unavailable','Local security',`<p>${esc(e.message||'Could not download the Claude connector.')}</p>`);}
  };

  window.showBrowserPairingCode = async function(){
    try{
      const d=await jsonCall('/v1/browser-pairing-code',{method:'POST'});
      openModal('Pair / repair browser sensor','Local browser authentication',`<p>Normal installs pair automatically. Use this fallback only if the browser sensor says it is not paired.</p><ol class="steps"><li>Click the OpenWorkGraph browser extension icon.</li><li>Enter this 8-digit code within ${esc(d.expires_in_seconds||120)} seconds:</li></ol><div class="codebox" style="font-size:22px;letter-spacing:.14em;text-align:center">${esc(d.code)}</div><div class="note">The code can be used only once and locks after repeated wrong attempts. Browser evidence stays queued until the genuine OpenWorkGraph server proves its identity.</div>`);
    }catch(e){openModal('Pairing unavailable','Local security',`<p>${esc(e.message||'Could not create a pairing code.')}</p>`);}
  };

  async function claudeConfig(){
    const c=await connectionConfig();
    return JSON.stringify({mcpServers:{openworkgraph:stdioObject(c)}},null,2);
  }

  async function showAdvancedHttp(title='Advanced local HTTP MCP'){
    try{
      await ensureAiAccess();
      const h=await httpMcp('start');
      if(!h.running)throw new Error(h.error||'Could not start the local HTTP MCP bridge.');
      const cfg=JSON.stringify({url:h.endpoint,headers:{Authorization:`Bearer ${h.token}`}},null,2);
      openModal(title,'Temporary loopback endpoint',`<p>This endpoint is bound to this computer. Use it only with a local client or as the local side of a supported secure tunnel. It is <strong>not directly reachable by cloud ChatGPT</strong>.</p><div class="codebox">${esc(cfg)}</div><div class="modal-actions"><button id="copyHttpCfg">Copy HTTP config</button><button class="secondary" onclick="openConnect('chatgpt')">Back to ChatGPT options</button></div><div class="note">The bearer dies when the HTTP MCP bridge stops or OpenWorkGraph exits. Every tool call also checks the dashboard AI-access switch.</div>`);
      document.querySelector('#copyHttpCfg').onclick=function(){copyText(cfg,this)};
      refreshAiPanel();
    }catch(e){openModal('HTTP MCP unavailable','Local security',`<p>${esc(e.message||'Could not start the temporary HTTP MCP endpoint.')}</p>`);}
  }
  window.showAdvancedHttp=showAdvancedHttp;

  const originalOpenConnect=window.openConnect;
  window.openConnect=async function(kind){
    if(kind==='chooser'){
      openModal('Connect your AI','MCP',`<p>Choose the AI you use. OpenWorkGraph handles the MCP configuration; you should not need to understand ports, Python paths, or MCP JSON.</p><div class="modal-actions"><button onclick="closeModal();connectCursor()">Cursor</button><button class="secondary" onclick="openConnect('claude')">Claude Desktop</button><button class="secondary" onclick="closeModal();connectVSCode()">VS Code</button><button class="secondary" onclick="openConnect('chatgpt')">ChatGPT</button><button class="secondary" onclick="openConnect('other')">Other MCP</button></div>`);return;
    }
    if(kind==='claude'){
      try{
        await ensureAiAccess();
        const cfg=await claudeConfig();
        openModal('Connect Claude Desktop','Recommended: packaged connector',`<p>Use the packaged OpenWorkGraph connector. It wraps the local stdio MCP server and avoids manual Claude configuration.</p><div class="modal-actions"><button onclick="downloadClaudeConnector()">Download Claude connector</button><button class="secondary" id="copyClaudeCfg">Copy manual config instead</button><button class="ghost" onclick="openClaudeApp()">Open Claude Desktop</button></div><div class="note" style="margin-top:12px">After downloading, open the <code>.mcpb</code> file once and approve it in Claude Desktop. Manual JSON remains available only as a fallback.</div>`);
        document.querySelector('#copyClaudeCfg').onclick=function(){copyText(cfg,this)};
        refreshAiPanel();
      }catch(e){openModal('Connection unavailable','Local security',`<p>${esc(e.message||'Could not create Claude configuration.')}</p>`);} return;
    }
    if(kind==='microsoft365'){openModal('Connect Microsoft 365 Copilot','Signed-in work context',`<p>Your organization connects a customer-hosted OpenWorkGraph Gateway through a Copilot declarative agent. Select that agent inside Copilot Chat and sign in to read your own synced evidence.</p><div class="modal-actions"><a class="btn" target="_blank" rel="noreferrer" href="https://github.com/KAVentures/openworkgraph/blob/main/integrations/microsoft365/README.md">Open setup steps</a></div><div class="note">This is separate from GitHub Copilot in VS Code. Your organization must configure OAuth, provision the agent and allow it in your tenant. Local AI-access switches do not revoke access to data already synced to the Gateway.</div>`);return;}
    if(kind==='chatgpt'){
      if(typeof window.openChatGPTPersonalLink==='function'){window.openChatGPTPersonalLink();return;}
      openModal('Connect ChatGPT','Remote MCP / secure tunnel',`<p>Cloud ChatGPT cannot directly call a server on <code>127.0.0.1</code>. For a local OpenWorkGraph install, use OpenAI's <strong>Secure MCP Tunnel</strong>. Organizations can instead use the signed-in remote MCP endpoint on their customer-hosted OpenWorkGraph Gateway.</p><div class="modal-actions"><a class="btn" target="_blank" rel="noreferrer" href="https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt">Open ChatGPT MCP guide</a><a class="btn" target="_blank" rel="noreferrer" href="https://github.com/KAVentures/openworkgraph/blob/main/docs/CONVERSATIONAL_CLIENTS.md">Gateway setup steps</a><button class="secondary" onclick="showAdvancedHttp('Local endpoint for a secure tunnel')">Start local HTTP endpoint</button></div><div class="note" style="margin-top:12px">Starting the local HTTP endpoint alone does not connect ChatGPT. After restarting OpenWorkGraph, start a fresh bridge and update your tunnel with its new bearer. It is an advanced building block for a supported tunnel or another client that can reach this computer.</div>`);return;
    }
    if(kind==='other'){
      try{
        await ensureAiAccess();
        const c=await connectionConfig();
        const cfg=JSON.stringify(stdioObject(c),null,2);
        openModal('Other MCP client','Local stdio preferred',`<p>For clients that can launch a local MCP process, use this stdio configuration. OpenWorkGraph's launcher handles its own working directory and local authentication paths.</p><div class="codebox">${esc(cfg)}</div><div class="modal-actions"><button id="copyOtherCfg">Copy stdio config</button><button class="secondary" onclick="showAdvancedHttp()">Advanced HTTP fallback</button></div><div class="note">HTTP MCP is a fallback for clients that cannot launch stdio; it is temporary and authenticated.</div>`);
        document.querySelector('#copyOtherCfg').onclick=function(){copyText(cfg,this)};
        refreshAiPanel();
      }catch(e){openModal('Connection unavailable','Local security',`<p>${esc(e.message||'Could not create connection details.')}</p>`);} return;
    }
    return originalOpenConnect(kind);
  };

  function activityHtml(items){
    if(!items||!items.length)return '<span class="muted">No AI reads this run.</span>';
    return items.slice(0,6).map(x=>{const t=(x.observed_at||'').replace('T',' ').slice(11,19);const range=(x.range_start||x.range_end)?` · ${esc((x.range_start||'').slice(11,16))}–${esc((x.range_end||'').slice(11,16))}`:'';return `<div style="padding:5px 0;border-bottom:1px solid #eceee8"><strong>${esc(t)}</strong> · ${esc(x.tool)} · ${Number(x.rows||0)} rows · ${Math.round(Number(x.bytes||0)/1024)} KB${range}${x.status==='denied'?' · <span class="off">denied</span>':''}</div>`}).join('');
  }

  async function refreshAiPanel(){
    try{
      const [access,activity,http]=await Promise.all([jsonCall('/v1/ai-access'),jsonCall('/v1/mcp-activity?limit=20'),jsonCall('/v1/mcp-http')]);
      const state=document.querySelector('#aiAccessState');
      const log=document.querySelector('#mcpActivityLog');
      if(state)state.innerHTML=access.enabled?'Every read by a connected AI app since OpenWorkGraph started, newest first.':'AI access is off, so every read is refused. Turn it on with the <strong>AI access</strong> switch above.';
      if(log)log.innerHTML=activityHtml(activity.items||[]);
      const box=document.querySelector('.statusbox.mcp');
      if(box)box.innerHTML=`<span class="mcpdot"></span><strong>Local MCP:</strong> stdio ready${http.running?` · advanced HTTP <code>${esc(http.endpoint)}</code>`:' · advanced HTTP off'}<div class="muted" style="margin-top:3px">Normal local clients use the stable stdio launcher. HTTP starts only on demand.</div>`;
      const stop=document.querySelector('#stopHttpMcp');if(stop)stop.style.display=http.running?'inline-flex':'none';
    }catch(_){}
  }
  window.refreshAiPanel=refreshAiPanel;

  document.addEventListener('DOMContentLoaded',()=>{
    const connect=document.querySelector('.connect-grid');
    if(connect){
      connect.innerHTML=`
        <div class="connect-card"><div class="tag">One-click local MCP</div><h3>Cursor</h3><p>Open Cursor's native MCP install confirmation with OpenWorkGraph already configured.</p><button onclick="connectCursor()">Connect Cursor</button></div>
        <div class="connect-card"><div class="tag">Packaged local connector</div><h3>Claude Desktop</h3><p>Download the OpenWorkGraph connector, open it once, and approve it in Claude Desktop.</p><button class="secondary" onclick="openConnect('claude')">Connect Claude</button></div>
        <div class="connect-card"><div class="tag">One-click local MCP</div><h3>VS Code</h3><p>Open VS Code's native MCP installation flow with the local launcher preconfigured.</p><button class="secondary" onclick="connectVSCode()">Connect VS Code</button></div>
        <div class="connect-card"><div class="tag">Remote / secure tunnel</div><h3>ChatGPT</h3><p>Link your personal account and explicitly share new evidence, or use a customer-hosted Gateway.</p><button class="secondary" onclick="openConnect('chatgpt')">ChatGPT options</button></div>
        <div class="connect-card"><div class="tag">Customer-hosted Gateway</div><h3>Microsoft 365 Copilot</h3><p>Use your signed-in Copilot agent to read your own synced work evidence.</p><button class="secondary" onclick="openConnect('microsoft365')">Copilot setup</button></div>
        <div class="connect-card"><div class="tag">Advanced</div><h3>Other MCP app</h3><p>Copy a stdio configuration, with temporary authenticated HTTP available only as fallback.</p><button class="secondary" onclick="openConnect('other')">Connection details</button></div>`;
    }

    let panel=document.querySelector('#aiAccessPanel');
    if(!panel && connect){
      panel=document.createElement('div');
      panel.id='aiAccessPanel';panel.className='card';panel.style.marginTop='12px';
      connect.parentNode.insertBefore(panel,connect);
    }
    if(panel){
      // One AI-access switch: "AI access" at the top of Connections
      // (dashboard/connections.js). This card only shows what was read.
      panel.innerHTML=`<div style="display:flex;gap:14px;justify-content:space-between;align-items:flex-start;flex-wrap:wrap"><div><h2 style="margin-bottom:5px">Recent AI activity</h2><div id="aiAccessState" class="muted">Checking…</div></div><div style="display:flex;gap:8px"><button id="stopHttpMcp" class="ghost" style="display:none">Stop advanced HTTP MCP</button></div></div><div id="mcpActivityLog" class="muted" style="margin-top:10px">No AI reads this run.</div>`;
      panel.querySelector('#stopHttpMcp').onclick=async()=>{await httpMcp('stop');refreshAiPanel();};
    }
    const q=document.querySelector('.quickhelp');
    if(q && !document.querySelector('#browserPairButton')){
      const b=document.createElement('button');b.id='browserPairButton';b.className='ghost';b.textContent='Pair / repair browser sensor';b.onclick=window.showBrowserPairingCode;q.appendChild(b);
    }
    refreshAiPanel();setInterval(()=>{if(!document.hidden)refreshAiPanel()},5000);
  });
})();
</script>
"""


def _dashboard_html() -> str:
    html = DASHBOARD.read_text(encoding="utf-8")
    # Omit the inventoried module script as well as its API routes at startup.
    from .module_registry import dashboard_inventory, dashboard_scripts_html, feature_inventory
    from .procurement_surface_policy import dashboard_policy as procurement_dashboard_policy
    html = dashboard_scripts_html(html, _disabled_local_modules)
    module_config = json.dumps({
        "pipelineAnalysisEnabled": "pipeline-analysis" not in _disabled_local_modules,
        "modules": dashboard_inventory(_disabled_local_modules),
        "features": feature_inventory(_disabled_local_modules),
        "procurement": procurement_dashboard_policy(),
        "usageEnabled": _module_usage.configured_db() is not None,
        "offlineVoicePilot": os.environ.get("OWG_OFFLINE_VOICE_PILOT") == "1"
            and "offline-work-log" not in _disabled_local_modules,
    })
    html = html.replace(
        "</head>", _bootstrap_script() +
        "\n<script>window.__owgDashboardModuleConfig=" + module_config + ";</script>\n</head>",
    )
    html = html.replace(
        "</body>",
        _connection_override_script()
        + '\n<script src="/discovery-mode.js"></script>\n</body>',
    )
    return html


@app.middleware("http")
async def local_capability_guard(request: Request, call_next):
    method = request.method.upper()
    path = request.url.path
    origin = str(request.headers.get("origin") or "")

    if not _request_host_allowed(request):
        return _json_error("untrusted Host header", 400)

    if path in BLOCKED_DEV_PATHS or path.startswith("/docs"):
        return _json_error("not found", 404)

    if method == "GET" and path == "/":
        return HTMLResponse(_dashboard_html())
    if path in PUBLIC_PATHS:
        return await call_next(request)
    if method == "OPTIONS" and path in BROWSER_PATHS:
        return await call_next(request)
    if path in {"/v1/browser-challenge", "/v1/browser-pair", "/v1/browser-pair/start", "/v1/browser-pair/status"} and method == "OPTIONS":
        return _extension_cors(Response(status_code=204), origin)

    if path == "/browser-pair/approve" and method == "GET":
        request_id = str(request.query_params.get("request") or "").strip()
        status = browser_pair_request_status(request_id, str(request.query_params.get("origin") or ""))
        # The extension includes its own origin only as human-readable context.
        # Approval itself is keyed by an unguessable request ID and the extension
        # still has to prove the matching Origin when consuming the result.
        if not request_id or not status.get("found"):
            return HTMLResponse("<!doctype html><title>OpenWorkGraph browser pairing</title><h2>This pairing request expired.</h2><p>Return to the OpenWorkGraph browser extension and try again.</p>", status_code=400)
        safe_origin = str(status.get("origin") or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        html = f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Connect browser to OpenWorkGraph</title>
<style>body{{font:16px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;max-width:620px;margin:8vh auto;padding:0 22px;color:#20231f}}button{{font:inherit;font-weight:700;padding:11px 16px;border:0;border-radius:10px;background:#20231f;color:white;cursor:pointer}}code{{font-size:13px;background:#f2f3ef;padding:3px 6px;border-radius:6px}}</style></head>
<body><h1>Connect this browser to OpenWorkGraph?</h1>
<p>This lets the OpenWorkGraph browser sensor send structural browser context to the OpenWorkGraph process running on this computer. It does not grant the extension access to your OpenWorkGraph data.</p>
<p>Extension origin: <code>{safe_origin}</code></p>
<form method="post" action="/browser-pair/approve?request={request_id}"><button type="submit">Connect browser</button></form>
<p><small>If you did not just ask the OpenWorkGraph extension to connect, close this tab.</small></p>
</body></html>"""
        return HTMLResponse(html)

    if path == "/browser-pair/approve" and method == "POST":
        request_id = str(request.query_params.get("request") or "").strip()
        if not approve_browser_pair_request(request_id):
            return HTMLResponse("<!doctype html><title>OpenWorkGraph browser pairing</title><h2>This pairing request expired.</h2><p>Return to the extension and try again.</p>", status_code=400)
        return HTMLResponse("<!doctype html><title>OpenWorkGraph browser pairing</title><h2>Browser connected.</h2><p>You can close this tab and return to your work.</p>")

    if path == "/v1/browser-pair/start" and method == "POST":
        if not origin.startswith(EXTENSION_PREFIXES):
            return _json_error("browser extension origin required", 403)
        created = new_browser_pair_request(origin)
        request_id = str(created["request_id"])
        # Use the actual validated localhost origin rather than assuming
        # the default port. This keeps pairing correct for tests, advanced local
        # launches and any future configurable loopback port.
        local_base = str(request.base_url).rstrip("/")
        return _extension_cors(JSONResponse({
            **created,
            "approve_url": f"{local_base}/browser-pair/approve?request={request_id}&origin={origin}",
        }), origin)

    if path == "/v1/browser-pair/status" and method == "GET":
        if not origin.startswith(EXTENSION_PREFIXES):
            return _json_error("browser extension origin required", 403)
        request_id = str(request.query_params.get("request") or "")
        status = browser_pair_request_status(request_id, origin)
        if not status.get("found"):
            return _extension_cors(_json_error("pairing request expired", 404), origin)
        if not status.get("approved"):
            return _extension_cors(JSONResponse({"approved": False}), origin)
        secret = consume_browser_pair_request(request_id, origin)
        if not secret:
            return _extension_cors(_json_error("pairing request could not be consumed", 409), origin)
        return _extension_cors(JSONResponse({"approved": True, "secret": secret}), origin)

    if path == "/v1/dashboard-session" and method == "POST":
        try:
            payload: dict[str, Any] = await request.json()
        except Exception:
            return _json_error("invalid dashboard bootstrap request", 400)
        session = exchange_dashboard_bootstrap(str(payload.get("bootstrap") or ""))
        if not session:
            return _json_error("invalid or already-used dashboard bootstrap", 401)
        return JSONResponse({"status": "ok", "session": session, "lifetime": "process"})

    if path == "/v1/dashboard-session/reopen" and method == "POST":
        # Desktop menu hosts can reopen an authenticated dashboard without
        # restarting the observer. The stable same-user API capability authorizes
        # minting a fresh process-scoped dashboard session; the token is returned
        # only to the local caller and is carried to the browser in a URL fragment.
        if not bearer_matches(request.headers.get("authorization"), expected=ensure_dashboard_reopen_token()):
            return _json_error("native dashboard reopen capability required", 401)
        return JSONResponse({
            "status": "ok",
            "session": create_dashboard_session(),
            "lifetime": "process",
        })

    if path == "/v1/browser-challenge" and method == "POST":
        try:
            payload = await request.json(); nonce = str(payload.get("nonce") or "")
        except Exception:
            nonce = ""
        if not nonce or len(nonce) > 200:
            return _extension_cors(_json_error("invalid challenge", 400), origin)
        return _extension_cors(JSONResponse({"proof": browser_server_proof(nonce)}), origin)

    if path == "/v1/browser-pair" and method == "POST":
        if not origin.startswith(EXTENSION_PREFIXES):
            return _json_error("browser extension origin required", 403)
        try:
            payload = await request.json(); code = str(payload.get("code") or "")
        except Exception:
            code = ""
        if not consume_pairing_code(code):
            return _extension_cors(_json_error("invalid or expired pairing code", 401), origin)
        return _extension_cors(JSONResponse({"secret": ensure_browser_secret()}), origin)

    if path == "/v1/export-ticket" and method == "POST":
        if not _api_authenticated(request):
            return _json_error("authentication required", 401)
        try:
            payload = await request.json()
        except Exception:
            return _json_error("invalid export ticket request", 400)
        export_format = str(payload.get("format") or "").lower()
        scope = str(payload.get("scope") or "current").lower()
        include_raw = bool(payload.get("include_raw", True))
        redact_names = bool(payload.get("redact_names", False))
        if export_format not in {"json", "xlsx", "csvzip"}:
            return _json_error("invalid export format or scope", 400)
        try:
            window = selection(scope, payload.get("since"), payload.get("until"))
        except ValueError as exc:
            return _json_error(str(exc), 400)
        bounds = {"since": window["since"], "until": window["until"]} if scope == "range" else {}
        issued = issue_export_ticket(export_format, scope, include_raw, redact_names=redact_names, **bounds)
        raw = "true" if include_raw else "false"
        redact = "true" if redact_names else "false"
        ticket = str(issued["ticket"])
        return JSONResponse({
            **issued,
            "url": f"/v1/export/{export_format}?" + urlencode({"scope": scope, "include_raw": raw, "redact_names": redact, "ticket": ticket, **bounds}),
        })

    if method == "GET" and path.startswith("/v1/export/") and request.query_params.get("ticket"):
        export_format = path.rsplit("/", 1)[-1].lower()
        scope = str(request.query_params.get("scope") or "current").lower()
        include_raw = str(request.query_params.get("include_raw") or "true").lower() == "true"
        redact_names = str(request.query_params.get("redact_names") or "false").lower() == "true"
        if not consume_export_ticket(
            str(request.query_params.get("ticket") or ""), export_format, scope, include_raw, redact_names,
            since=request.query_params.get("since"), until=request.query_params.get("until"),
        ):
            return _json_error("invalid or expired export ticket", 401)
        return await call_next(request)

    if path == "/v1/browser-pairing-code" and method == "POST":
        if not _api_authenticated(request):
            return _json_error("authentication required", 401)
        return JSONResponse(new_pairing_code())

    if path == "/v1/mcp-connection-config" and method == "GET":
        if not _api_authenticated(request):
            return _json_error("authentication required", 401)
        from .mcp_connection import stdio_connection_config
        return JSONResponse(stdio_connection_config())

    # The local MCP/API bearer is a read capability, never permission to
    # enable ambient recording or widen AI access. These changes require
    # a real dashboard session. Ignoring the "ai" header is insufficient:
    # non-browser callers can simply omit it.
    if method == "POST" and path in {"/v1/work-text/policy", "/v1/ai-access"}:
        if not _dashboard_authenticated(request):
            # Preserve 401 for anonymous/cookie-only callers, while making it
            # explicit that an API/MCP bearer lacks this privilege.
            status = 403 if bearer_matches(request.headers.get("authorization")) else 401
            return _json_error("dashboard session required for privacy grants", status)
        return await call_next(request)

    if (method, path) in BROWSER_ROUTES:
        body = await request.body()
        if not verify_browser_authorization(request.headers.get("authorization"), method=method, path=path, body=body):
            return _extension_cors(_json_error("paired browser authentication required", 401), origin)
        return await call_next(request)

    if (method, path) in COLLECTOR_ROUTES:
        if not bearer_matches(request.headers.get("authorization")):
            return _json_error("collector authentication required", 401)
        # Limit authenticated buggy sensors too. Checking Content-Length alone
        # is bypassed by chunked transfer encoding; bound the stream before the
        # Pydantic JSON parser receives it.
        max_bytes = 5 * 1024 * 1024
        try:
            if int(request.headers.get("content-length") or 0) > max_bytes:
                return _json_error("collector request exceeds 5 MiB", 413)
        except ValueError:
            return _json_error("invalid Content-Length", 400)
        buffered = bytearray()
        async for chunk in request.stream():
            if len(buffered) + len(chunk) > max_bytes:
                return _json_error("collector request exceeds 5 MiB", 413)
            buffered.extend(chunk)
        request._body = bytes(buffered)
        return await call_next(request)

    # External agent grants are accepted only by these bounded dispatch routes.
    # They never confer general API, dashboard or provider permissions.
    if path in {
        "/v1/open-work/dispatch/granted",
        "/v1/open-work/dispatch/granted/claim",
        "/v1/open-work/dispatch/granted/release",
        "/v1/open-work/dispatch/granted/report",
    }:
        from .open_work_agent_grants import authenticate
        if authenticate(request.headers.get("authorization")) is None:
            return _json_error("active agent grant required", 401)
        return await call_next(request)

    # Dedicated route authenticates a scoped write-only producer before reading its body.
    if method=="POST" and path=="/v1/process-catalog/procurement-producer/ingest":
        return await call_next(request)

    if path.startswith("/v1/"):
        if not _api_authenticated(request):
            return _json_error("authentication required", 401)
        return await call_next(request)

    return await call_next(request)


@app.get("/v1/workflow-trace")
def get_workflow_trace(
    since: str | None = None,
    until: str | None = None,
    cursor: str | None = None,
    limit: int = 100,
    scope: str = "current",
    query: str | None = None,
    app_name: str | None = None,
    session_id: str | None = None,
    order: str = "oldest",
):
    from .mcp_trace import workflow_trace
    from .privacy_pipeline import redact_for_display
    if order not in {"oldest", "newest"}:
        return _json_error("order must be oldest or newest", 422)
    return redact_for_display(workflow_trace(since=since, until=until, cursor=cursor, limit=limit, scope=scope, query=query, app_name=app_name, session_id=session_id, order=order))


@app.get("/v1/claude-mcpb")
def get_claude_mcpb():
    from .mcp_bundle import claude_mcpb_bytes
    try:
        payload = claude_mcpb_bytes()
    except FileNotFoundError:
        return _json_error("Claude MCP bundle sources are not installed", 404)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="OpenWorkGraph-Claude.mcpb"'},
    )


@app.get("/v1/ai-access")
def get_ai_access(client: str | None = None):
    from .ai_access import ai_access_enabled, resets_on_restart
    global_enabled = ai_access_enabled()
    if not client:
        return {"enabled": global_enabled, "resets_on_restart": resets_on_restart()}
    from .connections import is_enabled
    client_enabled = is_enabled(client, "mcp")
    return {
        "enabled": global_enabled and client_enabled,
        "global_enabled": global_enabled,
        "client": client,
        "client_enabled": client_enabled,
        "resets_on_restart": resets_on_restart(),
    }


@app.post("/v1/ai-access")
async def update_ai_access(request: Request):
    from .ai_access import resets_on_restart, set_ai_access, set_reset_on_restart
    try:
        payload = await request.json()
    except Exception:
        return _json_error("invalid AI access request", 400)
    if not isinstance(payload, dict):
        return _json_error("invalid AI access request", 400)
    if "reset_on_restart" in payload:
        set_reset_on_restart(bool(payload.get("reset_on_restart")))
    enabled = set_ai_access(bool(payload.get("enabled"))) if "enabled" in payload else None
    from .ai_access import ai_access_enabled
    return {"enabled": ai_access_enabled() if enabled is None else enabled, "resets_on_restart": resets_on_restart()}


@app.get("/dashboard-module-registry.js")
def dashboard_module_registry_script():
    return FileResponse(DASHBOARD.parent / "module_registry.js",
                        media_type="application/javascript",
                        headers={"Cache-Control": "no-store"})


@app.post("/v1/module-usage/dashboard/{module}")
async def record_dashboard_module_interaction(request: Request, module: str):
    """Fixed-label, dashboard-session-only pilot measurement."""
    from .module_registry import DASHBOARD_MODULE_KEYS
    if not _dashboard_authenticated(request):
        return _json_error("dashboard session required", 403)
    if module not in DASHBOARD_MODULE_KEYS or module in _disabled_local_modules or request.url.query:
        return _json_error("unknown dashboard module or unexpected query", 422)
    # This endpoint accepts no payload. Bound it without loading arbitrary data.
    async for chunk in request.stream():
        if chunk:
            return _json_error("dashboard usage accepts no body", 422)
    if _module_usage.configured_db() is not None:
        await _to_thread(_module_usage.record_dashboard_interaction, module)
    return Response(status_code=204)


@app.get("/v1/mcp-activity")
def get_mcp_activity(limit: int = 50):
    from .ai_access import recent_mcp_activity
    return {"items": recent_mcp_activity(limit)}


@app.post("/v1/mcp-activity")
async def add_mcp_activity(request: Request):
    from .ai_access import record_mcp_activity
    try:
        payload = await request.json()
    except Exception:
        return _json_error("invalid MCP activity entry", 400)
    result = record_mcp_activity(payload if isinstance(payload, dict) else {})
    # Only explicit successful audit reports for fixed first-party tool names.
    # This is reported activity, not independently verified execution.
    if isinstance(payload, dict) and payload.get("status") == "ok" and _module_usage.configured_db() is not None:
        await _to_thread(_module_usage.record_mcp_success, payload.get("tool"))
    return result


@app.get("/v1/mcp-http")
def get_mcp_http_status():
    from .mcp_http_control import status
    return status()


@app.post("/v1/mcp-http")
async def change_mcp_http(request: Request):
    from .mcp_http_control import start_http_mcp, stop_http_mcp
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    action = str(payload.get("action") or "status").lower()
    if action == "start":
        return start_http_mcp()
    if action == "stop":
        return stop_http_mcp()
    if action == "status":
        from .mcp_http_control import status
        return status()
    return _json_error("action must be start, stop, or status", 400)


@app.post("/v1/gateway-history/preview")
async def gateway_history_preview(request: Request):
    """Dashboard-session-only preview; no background AI bearer consent."""
    from fastapi import HTTPException
    if not _dashboard_authenticated(request):
        raise HTTPException(status_code=403, detail="explicit dashboard session required for historical sharing")
    from .main import CONFIG_PATH
    from connector.history_backfill import preview
    from fastapi import HTTPException
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("invalid preview payload")
        return preview(CONFIG_PATH, str(body.get("since") or ""),
                       str(body.get("until") or ""))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/v1/gateway-history/confirm")
async def gateway_history_confirm(request: Request):
    """Dashboard-session-only historical consent; automation bearer forbidden."""
    from fastapi import HTTPException
    if not _dashboard_authenticated(request):
        raise HTTPException(status_code=403, detail="explicit dashboard session required for historical sharing")
    from .main import CONFIG_PATH
    from connector.history_backfill import confirm
    from fastapi import HTTPException
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("invalid confirmation payload")
        return confirm(
            CONFIG_PATH, str(body.get("since") or ""), str(body.get("until") or ""),
            confirmation_token=str(body.get("confirmation_token") or ""),
            explicit_confirmation=str(body.get("explicit_confirmation") or ""),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def stop_optional_http_mcp() -> None:
    try:
        from .mcp_http_control import stop_http_mcp
        stop_http_mcp()
    except Exception:
        pass


extend_lifespan(app, shutdown=stop_optional_http_mcp)

# Agent execution is an additive machine-evidence source over the same local app.
# Route-level authentication remains bearer-only inside agent_routes.
from .agent_routes import router as _agent_router
app.include_router(_agent_router)


# Register authenticated workflow-evidence/record-graph routes for the
# production secure API as well as unit-test imports. This must run before
# the AI-context middleware import that transforms all MCP-visible JSON.
from . import workflow_evidence_routes as _workflow_evidence_routes  # noqa: E402,F401
from .local_source_routes import router as _local_source_router  # noqa: E402
app.include_router(_local_source_router)
# Explicit local human-reviewed Open Work declarations; no MCP/AI bearer rights.
from .open_work_declaration_routes import router as _open_work_declaration_router  # noqa: E402
app.include_router(_open_work_declaration_router)
from .module_registry import ModuleRegistry, parse_disabled_modules  # noqa: E402
_disabled_local_modules = parse_disabled_modules(os.environ.get("OWG_DISABLED_LOCAL_MODULES", ""))
_module_registry = ModuleRegistry()
from .sap_o2c_routes import router as _sap_o2c_management_router  # noqa: E402
app.include_router(_module_registry.claim("sap-o2c-management", "server.sap_o2c_routes", _sap_o2c_management_router))
from .sap_o2c_read_routes import router as _sap_o2c_read_router  # noqa: E402
_sap_o2c_validated = _module_registry.claim("sap-o2c", "server.sap_o2c_read_routes", _sap_o2c_read_router)
if "sap-o2c" not in _disabled_local_modules:
    app.include_router(_sap_o2c_validated)
from .event_log_model_review_routes import router as _event_log_model_review_router  # noqa: E402
app.include_router(_module_registry.claim("event-log-model-review", "server.event_log_model_review_routes", _event_log_model_review_router))
from .event_log_file_preparation_routes import router as _event_log_file_preparation_router  # noqa: E402
app.include_router(_module_registry.claim("event-log-file-preparation", "server.event_log_file_preparation_routes", _event_log_file_preparation_router))
from .event_log_simulation_routes import router as _event_log_simulation_router  # noqa: E402
_simulation_validated = _module_registry.claim("event-log-simulation", "server.event_log_simulation_routes", _event_log_simulation_router)
if "event-log-simulation" not in _disabled_local_modules:
    app.include_router(_simulation_validated)
from .event_log_object_review_routes import router as _event_log_object_review_router  # noqa: E402
app.include_router(_module_registry.claim("event-log-object-review", "server.event_log_object_review_routes", _event_log_object_review_router))
from .event_log_cost_review_routes import router as _event_log_cost_review_router  # noqa: E402
app.include_router(_module_registry.claim("event-log-cost-review", "server.event_log_cost_review_routes", _event_log_cost_review_router))
from .event_log_routes import router as _event_log_router  # noqa: E402
app.include_router(_module_registry.claim("event-log", "server.event_log_routes", _event_log_router))
# Owner-chosen, per-log read-only process intelligence for connected AI agents.
from .process_intelligence_routes import router as _process_intelligence_router  # noqa: E402
app.include_router(_process_intelligence_router)
from .m365_operator_audit_routes import router as _m365_operator_audit_router  # noqa: E402
app.include_router(_m365_operator_audit_router)
# R24 cross-object lead time analysis uses the same dashboard-only event-log guard.
from .event_log_object_lead_time_routes import router as _object_lead_time_router  # noqa: E402
app.include_router(_module_registry.claim("event-log", "server.event_log_object_lead_time_routes", _object_lead_time_router))
# R24 same-pair co-attached events are a separate local-only session-scoped read.
from .event_log_object_binding_routes import router as _object_binding_router  # noqa: E402
app.include_router(_module_registry.claim("event-log", "server.event_log_object_binding_routes", _object_binding_router))
from .event_log_relationship_comparison_routes import router as _relationship_comparison_router  # noqa: E402
app.include_router(_module_registry.claim("event-log", "server.event_log_relationship_comparison_routes", _relationship_comparison_router))
from .automation_monitoring_routes import router as _automation_monitoring_router  # noqa: E402
_monitoring_validated = _module_registry.claim("automation-monitoring", "server.automation_monitoring_routes", _automation_monitoring_router)
if "automation-monitoring" not in _disabled_local_modules:
    app.include_router(_monitoring_validated)
# Keep signed producer transport and owner channel controls available.
from .automation_report_routes import router as _automation_report_router  # noqa: E402
app.include_router(_module_registry.claim("automation-report-channels", "server.automation_report_routes", _automation_report_router))
from .communications_routes import router as _communications_router  # noqa: E402
_communications_validated = _module_registry.claim("communications", "server.communications_routes", _communications_router)
if "communications" not in _disabled_local_modules:
    app.include_router(_communications_validated)
from .focus_report_routes import router as _focus_report_router  # noqa: E402
_focus_report_validated = _module_registry.claim("focus-report", "server.focus_report_routes", _focus_report_router)
if "focus-report" not in _disabled_local_modules:
    app.include_router(_focus_report_validated)
from .offline_work_routes import router as _offline_work_router  # noqa: E402
_offline_work_validated = _module_registry.claim("offline-work-log", "server.offline_work_routes", _offline_work_router)
if "offline-work-log" not in _disabled_local_modules:
    app.include_router(_offline_work_validated)
from .process_pdd_routes import router as _process_pdd_router  # noqa: E402
_pdd_validated = _module_registry.claim("process-pdd", "server.process_pdd_routes", _process_pdd_router)
if "process-pdd" not in _disabled_local_modules:
    app.include_router(_pdd_validated)
from .agent_procurement_routes import router as _agent_procurement_router  # noqa: E402
app.include_router(_module_registry.claim("agent-procurement", "server.agent_procurement_routes", _agent_procurement_router))
from .agent_procurement_producer_routes import router as _procurement_producer_router  # noqa: E402
app.include_router(_module_registry.claim("procurement-producer", "server.agent_procurement_producer_routes", _procurement_producer_router))
from .agent_procurement_workforce_routes import router as _procurement_workforce_router  # noqa: E402
app.include_router(_module_registry.claim("procurement-workforce", "server.agent_procurement_workforce_routes", _procurement_workforce_router))
from .automation_pipeline_analysis_routes import router as _pipeline_analysis_router  # noqa: E402
_pipeline_analysis_validated = _module_registry.claim("pipeline-analysis", "server.automation_pipeline_analysis_routes", _pipeline_analysis_router)
if "pipeline-analysis" not in _disabled_local_modules:
    app.include_router(_pipeline_analysis_validated)
from .automation_pipeline_routes import router as _automation_pipeline_router  # noqa: E402
app.include_router(_module_registry.claim("automation-pipeline", "server.automation_pipeline_routes", _automation_pipeline_router))
from .review_choice_routes import router as _review_choice_router  # noqa: E402
app.include_router(_review_choice_router)
from .time_allocation_routes import router as _time_allocation_router  # noqa: E402
_time_allocation_validated = _module_registry.claim("time-allocation", "server.time_allocation_routes", _time_allocation_router)
if "time-allocation" not in _disabled_local_modules:
    app.include_router(_time_allocation_validated)

_module_registry.assert_complete()

# Count successful responses only from explicitly inventoried route templates.
# The separate counter store is disabled unless an operator explicitly opts in.
from . import module_usage as _module_usage  # noqa: E402
from asyncio import to_thread as _to_thread  # noqa: E402


@app.middleware("http")
async def local_module_usage(request: Request, call_next):
    response = await call_next(request)
    if 200 <= response.status_code < 300 and _module_usage.configured_db() is not None:
        template = getattr(request.scope.get("route"), "path", "")
        module = _module_registry.owner(request.method, template)
        if module is not None:
            await _to_thread(_module_usage.record_success, module)
    return response


# AI context detail (Redacted/Full) for MCP requests. Imported last so its
# middleware wraps every route registered above.
from . import discovery_routes as _discovery_routes  # noqa: E402,F401
from . import ai_context_routes as _ai_context_routes  # noqa: E402,F401

# Catch accidental direct registration of an inventoried disabled route.
# Default startup is unaffected; permissions remain in the existing guards.
_module_registry.assert_disabled_routes_absent(app.routes, _disabled_local_modules)

__all__ = ["app"]
