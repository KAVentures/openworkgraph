param(
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$InstallDir = if ($env:OWG_UNINSTALL_INSTALL_DIR) {
    $env:OWG_UNINSTALL_INSTALL_DIR
} else {
    Join-Path $env:LOCALAPPDATA "OpenWorkGraph"
}
$LogDir = Join-Path $env:LOCALAPPDATA "OpenWorkGraph-logs"
$Programs = if ($env:OWG_START_MENU_DIR) {
    $env:OWG_START_MENU_DIR
} else {
    [Environment]::GetFolderPath("Programs")
}
$Shortcut = if ([string]::IsNullOrWhiteSpace($Programs)) { $null } else { Join-Path $Programs "OpenWorkGraph.lnk" }

$PortBusy = $false
try {
    $Client = New-Object System.Net.Sockets.TcpClient
    $Async = $Client.BeginConnect("127.0.0.1", 8787, $null, $null)
    if ($Async.AsyncWaitHandle.WaitOne(250, $false) -and $Client.Connected) {
        $PortBusy = $true
    }
    $Client.Close()
} catch {}

if ($PortBusy) {
    throw "Port 8787 is currently in use. Quit OpenWorkGraph (or the other service using that port) before uninstalling."
}

if (-not $Yes -and $env:OWG_UNINSTALL_YES -ne "1") {
    Write-Host "This will remove OpenWorkGraph, its local runtime, configuration, and recorded local data from:"
    Write-Host "  $InstallDir"
    Write-Host ""
    $Answer = Read-Host "Type DELETE to continue"
    if ($Answer -ne "DELETE") {
        Write-Host "Uninstall cancelled."
        exit 0
    }
}

function Find-OwgPython {
    if ($env:OWG_UNINSTALL_PYTHON -and (Test-Path -LiteralPath $env:OWG_UNINSTALL_PYTHON)) {
        return $env:OWG_UNINSTALL_PYTHON
    }
    $Venv = Join-Path $InstallDir ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $Venv) { return $Venv }
    # Packaged installs record their embedded runtime next to the payload.
    foreach ($Base in @($InstallDir, (Join-Path $InstallDir ".openworkgraph-src"))) {
        $Marker = Join-Path $Base "EMBEDDED_PYTHONW.txt"
        if (Test-Path -LiteralPath $Marker) {
            $Relative = (Get-Content -LiteralPath $Marker -Raw).Trim()
            if ($Relative) {
                $Python = Join-Path (Split-Path -Parent (Join-Path $Base $Relative)) "python.exe"
                if (Test-Path -LiteralPath $Python) { return $Python }
            }
        }
    }
    return $null
}

# Remove OpenWorkGraph-managed MCP connections and hooks BEFORE deleting the
# runtime they point at, as the macOS and Linux uninstallers do. Unrelated AI
# app settings are kept. Fail closed: a stale entry must never be left behind.
$Connect = Join-Path $InstallDir "owg_connect.py"
if (Test-Path -LiteralPath $Connect) {
    $Python = Find-OwgPython
    if (-not $Python) {
        [Console]::Error.WriteLine("Cannot clean up AI app integrations: OpenWorkGraph's Python was not found. Nothing was removed.")
        exit 1
    }
    Write-Host "Removing only OpenWorkGraph-managed AI integrations..."
    foreach ($ClientId in @("claude_code", "claude_desktop", "codex", "cursor", "vscode", "windsurf", "gemini_cli", "copilot_cli", "kiro", "amazon_q")) {
        & $Python $Connect remove $ClientId | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "Could not remove the $ClientId integration; the runtime and data were preserved."
        }
    }
    # Saved clipboard text and transcripts may have a key in Windows Credential Manager, outside the data folder.
    foreach ($Mode in @("live", "demo")) {
        $Saved = Join-Path $InstallDir "data\$Mode"
        if (Test-Path -LiteralPath (Join-Path $Saved "captured_content.db")) {
            $env:WORKFLOW_OBSERVER_DATA = $Saved
            $env:WORKFLOW_OBSERVER_AUTH_DIR = Join-Path $InstallDir "data\auth"
            Push-Location (Split-Path -Parent $Connect)
            & $Python -m server.captured_content forget
            if ($LASTEXITCODE -ne 0) {
                Write-Host "The saved-content key could not be removed from Credential Manager. It opens nothing once the data is gone."
            }
            Pop-Location
        }
    }
}

if ($Shortcut) {
    Remove-Item -LiteralPath $Shortcut -Force -ErrorAction SilentlyContinue
}
Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
if ($env:LOCALAPPDATA) {  # downloaded speech models
    Remove-Item -LiteralPath (Join-Path $env:LOCALAPPDATA "openworkgraph-meeting") -Recurse -Force -ErrorAction SilentlyContinue
}
Remove-Item -LiteralPath $LogDir -Recurse -Force -ErrorAction SilentlyContinue

# Report what is really gone: a running recorder, browser or AI app can hold
# files open, and silently keeping recorded data is not an uninstall.
$Remaining = @(@($InstallDir, $LogDir, $Shortcut) | Where-Object { $_ -and (Test-Path -LiteralPath $_) })
if ($Remaining.Count -gt 0) {
    throw "Some OpenWorkGraph files could not be removed: $($Remaining -join ', '). Close OpenWorkGraph and any app using these files, then run the uninstaller again."
}

Write-Host "OpenWorkGraph has been removed from this Windows user account."
Write-Host "Browser extensions are managed by your browser; remove the OpenWorkGraph extension there if you installed it."
