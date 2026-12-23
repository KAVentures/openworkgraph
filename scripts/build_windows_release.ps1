$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Version = (Get-Content (Join-Path $Root "VERSION") -Raw).Trim()
$Dist = Join-Path $Root "dist"
$PackageName = "OpenWorkGraph-Windows-v$Version"
$Package = Join-Path $Dist $PackageName
$Payload = Join-Path $Package ".openworkgraph-src"

if (Test-Path $Dist) { Remove-Item $Dist -Recurse -Force }
New-Item -ItemType Directory -Force -Path $Payload | Out-Null

$robocopyArgs = @(
    $Root,
    $Payload,
    "/MIR",
    "/R:2",
    "/W:1",
    "/NFL",
    "/NDL",
    "/NJH",
    "/NJS",
    "/NP",
    "/XD", "logs", ".git", ".github", ".venv", ".runtime", ".pytest_cache", "__pycache__", "data", "dist", "tests", "evals", "addons", "scripts",
    "/XF", "config.json", "config.json.last-good", ".config.json.lock", ".config-*.tmp", ".git", ".env", ".env.*"
)
& robocopy @robocopyArgs | Out-Host
if ($LASTEXITCODE -ge 8) {
    throw "robocopy failed with exit code $LASTEXITCODE"
}

# Preserve the historical installed payload surface while keeping source helpers
# organized away from repository root.
Copy-Item (Join-Path $Root "integrations\agents\owg_connect.py") (Join-Path $Payload "owg_connect.py")
Copy-Item (Join-Path $Root "integrations\agents\owg_bootstrap.sh") (Join-Path $Payload "owg_bootstrap.sh")
Copy-Item (Join-Path $Root "integrations\agents\owg_bootstrap.ps1") (Join-Path $Payload "owg_bootstrap.ps1")
Copy-Item (Join-Path $Root "platform\distribution\launchers\TRY_DEMO_ON_MAC.command") (Join-Path $Payload "TRY_DEMO_ON_MAC.command")
Copy-Item (Join-Path $Root "platform\distribution\launchers\TRY_DEMO_ON_WINDOWS.bat") (Join-Path $Payload "TRY_DEMO_ON_WINDOWS.bat")
Copy-Item (Join-Path $Root "platform\distribution\launchers\ADD_BROWSER_SENSOR.command") (Join-Path $Payload "ADD_BROWSER_SENSOR.command")
Copy-Item (Join-Path $Root "platform\distribution\launchers\ADD_BROWSER_SENSOR_WINDOWS.bat") (Join-Path $Payload "ADD_BROWSER_SENSOR_WINDOWS.bat")
Copy-Item (Join-Path $Root "apps\desktop\windows_tray.py") (Join-Path $Payload "windows_tray.py")
Copy-Item (Join-Path $Root "apps\desktop\demo_data.py") (Join-Path $Payload "demo_data.py")
Copy-Item (Join-Path $Root "apps\desktop\start.py") (Join-Path $Payload "start.py")
Copy-Item (Join-Path $Root "apps\desktop\config.example.json") (Join-Path $Payload "config.example.json")
Copy-Item (Join-Path $Root "platform\distribution\launchers\START_ON_MAC.command") (Join-Path $Payload "START_ON_MAC.command")
Copy-Item (Join-Path $Root "platform\distribution\launchers\START_ON_WINDOWS.bat") (Join-Path $Payload "START_ON_WINDOWS.bat")
Copy-Item (Join-Path $Root "platform\distribution\launchers\START_ON_WINDOWS.ps1") (Join-Path $Payload "START_ON_WINDOWS.ps1")
Copy-Item (Join-Path $Root "platform\distribution\installers\install.sh") (Join-Path $Payload "install.sh")
Copy-Item (Join-Path $Root "platform\distribution\installers\install.ps1") (Join-Path $Payload "install.ps1")
Copy-Item (Join-Path $Root "platform\distribution\installers\uninstall.sh") (Join-Path $Payload "uninstall.sh")
Copy-Item (Join-Path $Root "platform\distribution\installers\uninstall.ps1") (Join-Path $Payload "uninstall.ps1")

$BuildCommit = $env:GITHUB_SHA
if ([string]::IsNullOrWhiteSpace($BuildCommit)) {
    try { $BuildCommit = (& git -C $Root rev-parse HEAD).Trim() } catch { $BuildCommit = "" }
}
if (-not [string]::IsNullOrWhiteSpace($BuildCommit)) {
    Set-Content -Path (Join-Path $Payload "BUILD_COMMIT") -Value $BuildCommit -Encoding ascii
}

@'
@echo off
setlocal
call "%~dp0.openworkgraph-src\START_ON_WINDOWS.bat"
exit /b %ERRORLEVEL%
'@ | Set-Content -Path (Join-Path $Package "START_OPENWORKGRAPH.cmd") -Encoding ascii

@'
@echo off
setlocal
call "%~dp0.openworkgraph-src\TRY_DEMO_ON_WINDOWS.bat"
exit /b %ERRORLEVEL%
'@ | Set-Content -Path (Join-Path $Package "TRY_DEMO_OPENWORKGRAPH.cmd") -Encoding ascii

Copy-Item (Join-Path $Root "platform\distribution\launchers\ADD_BROWSER_SENSOR_WINDOWS.bat") (Join-Path $Package "ADD_BROWSER_SENSOR.cmd")
Copy-Item (Join-Path $Root "docs\ai\guide.md") (Join-Path $Package "AI_GUIDE.md")
Copy-Item (Join-Path $Root "docs\ai\starter-prompt.md") (Join-Path $Package "PROMPT.md")
Copy-Item (Join-Path $Root "LICENSE") (Join-Path $Package "LICENSE")

@"
OpenWorkGraph $Version - Windows tester build
==============================================

Live human workflow observation
-------------------------------
1. Unzip this folder.
2. Double-click START_OPENWORKGRAPH.cmd.
3. This tester build is not yet signed, so Windows SmartScreen may say
   "Windows protected your PC". Click More info, then Run anyway (only if you
   downloaded it from the OpenWorkGraph GitHub Releases page).
4. On first launch, OpenWorkGraph downloads its own private runtime and installs
   itself under %LOCALAPPDATA%\OpenWorkGraph. No system Python is required.
5. The local dashboard opens automatically at http://127.0.0.1:8787.

OpenWorkGraph records ordinary human desktop/browser workflows on its own. An AI
agent is NOT required. Agent telemetry is an optional additional evidence source.

Try the isolated demo
---------------------
Double-click TRY_DEMO_OPENWORKGRAPH.cmd to open synthetic sample evidence. It
starts with three repeated human-only Gmail -> Salesforce -> Sheets -> Salesforce
-> Gmail workflows, including timing, browser-object correlation and content-free
copy/paste linkage. A separate human+agent example later in the timeline shows
optional agent observation. Demo data is isolated from live observations and is
never synchronized to an organization Gateway.

Browser enrichment (optional)
-----------------------------
OpenWorkGraph works without the browser extension: desktop observation can still
capture browser focus, exposed window/page titles, timing and interactions.

For richer browser-native context, after OpenWorkGraph has started once,
double-click ADD_BROWSER_SENSOR.cmd. Explorer opens the browser_extension folder
and Chrome/Edge opens its Extensions page. Enable Developer mode, choose Load
unpacked, and select the folder Explorer opened. The optional sensor adds
structured hostname/path, navigation and safe page/control semantics when available.

The browser sensor is paired to this OpenWorkGraph installation. It verifies the
local server before sending browser evidence. If pairing is lost, use
"Pair / repair browser sensor" in the dashboard and the extension popup. After
upgrading OpenWorkGraph, reload the unpacked extension when the dashboard asks.

AI analysis
-----------
AI_GUIDE.md explains how ChatGPT, Claude and other AI systems should interpret
OpenWorkGraph evidence. PROMPT.md is a short starter instruction you can use when
uploading an export. Exports also carry the guide, prompt and a capture manifest,
so the AI can distinguish captured evidence from OpenWorkGraph's derived heuristic
views and can tell whether browser-extension evidence was present.

Windows native UI semantics
---------------------------
OpenWorkGraph uses Microsoft UI Automation on a best-effort basis to identify
native controls such as buttons and menu items. It records safe control metadata
(role/name/automation ID/class), not typed field values, selected text or password
values. Applications running at a higher privilege level or without a UIA provider
may expose less semantic detail.

Privacy / data location
-----------------------
The prototype runs locally. Captured data stays on this computer unless you
explicitly export it or connect it to another system. Aggregate keyboard activity
is counted, but typed text, individual key identities and clipboard contents are
not captured. Screenshots are disabled in the normal configuration.

High-confidence secrets and sensitive identifiers are hardened before persistence;
presentation/export views additionally pseudonymize detected people/owner aliases.
Useful business context such as company/project names, amounts, order/reference
numbers and page/document titles can remain intentionally, so review rich exports
before sharing them outside the intended analysis context.

Local API/MCP access is capability-protected and browser sensor requests are
paired/signed. These controls reduce accidental localhost exposure and port
squatting, but they are not a boundary against malware already running with the
same Windows user privileges.

License
-------
OpenWorkGraph is open-source software under the Apache License 2.0. The full
license is included as LICENSE in this folder. Copyright 2026 Koyar Afrasyab
(Kinvectum). The software license does not grant rights to project branding.

Stop OpenWorkGraph with Ctrl+C in the console window it opened.

Project: https://github.com/KAVentures/openworkgraph
"@ | Set-Content -Path (Join-Path $Package "README_FIRST.txt") -Encoding utf8

$Zip = Join-Path $Dist "OpenWorkGraph-Windows.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Push-Location $Dist
try {
    # Windows includes bsdtar as tar.exe. Using it preserves dot-prefixed payload
    # folders reliably while keeping the ZIP structure simple.
    & tar.exe -a -c -f "OpenWorkGraph-Windows.zip" $PackageName
    if ($LASTEXITCODE -ne 0) { throw "tar.exe failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}

$Hash = (Get-FileHash -Algorithm SHA256 $Zip).Hash.ToLowerInvariant()
"$Hash  OpenWorkGraph-Windows.zip" | Set-Content -Path "$Zip.sha256" -Encoding ascii
Write-Host "Built: $Zip"
