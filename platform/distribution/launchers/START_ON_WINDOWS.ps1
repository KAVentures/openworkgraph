param(
    [ValidateSet("observe", "demo")]
    [string]$Mode = "observe"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (Test-Path (Join-Path $ScriptDir "pyproject.toml")) {
    $SourceDir = $ScriptDir
} else {
    $SourceDir = (Resolve-Path (Join-Path $ScriptDir "..\..\..")).Path
}
$InstallDir = Join-Path $env:LOCALAPPDATA "OpenWorkGraph"
$RuntimeDir = Join-Path $InstallDir ".runtime"
$LogDir = Join-Path $env:LOCALAPPDATA "OpenWorkGraph-logs"
$LogFile = Join-Path $LogDir "setup.log"
$UvVersion = "0.12.15"
$UvBinDir = Join-Path $RuntimeDir "bin"
$UvBin = Join-Path $UvBinDir "uv.exe"

New-Item -ItemType Directory -Force -Path $InstallDir, $RuntimeDir, $LogDir | Out-Null

try {
    Start-Transcript -Path $LogFile -Append | Out-Null
} catch {
    # Logging is helpful but must never prevent startup.
}

function Fail([string]$Message) {
    Write-Host ""
    Write-Host $Message -ForegroundColor Red
    Write-Host "Setup log: $LogFile"
    throw $Message
}

# An upgrade copies the previous application files and private Python
# environment here first, so a failure part way can put them back. The data
# folder, config.json, runtime and logs are never copied or replaced. COMPLETE
# is written only once the copy is whole; a complete copy found at start means
# an earlier upgrade was interrupted and is restored before anything else.
$BackupDir = Join-Path $env:LOCALAPPDATA "OpenWorkGraph-upgrade-backup"
$BackupApp = Join-Path $BackupDir "app"
$BackupVenv = Join-Path $BackupDir "venv"
$BackupComplete = Join-Path $BackupDir "COMPLETE"
$BackupReady = $false

# Mirror application files only. Excluded names are neither copied nor deleted,
# which is what keeps local data, settings and the private runtime in place.
function Invoke-AppMirror([string]$From, [string]$To) {
    $robocopyArgs = @(
        $From,
        $To,
        "/MIR",
        "/R:2",
        "/W:1",
        "/NFL",
        "/NDL",
        "/NJH",
        "/NJS",
        "/NP",
        "/XD", ".git", ".github", ".venv", ".runtime", ".pytest_cache", "__pycache__", "data", "dist", "logs",
        "/XF", "config.json", "config.json.last-good", ".config.json.lock", ".config-*.tmp"
    )
    & robocopy @robocopyArgs | Out-Host
    # Robocopy codes 0-7 are success/informational; >=8 is failure.
    return ($LASTEXITCODE -lt 8)
}

function Invoke-TreeMirror([string]$From, [string]$To) {
    & robocopy $From $To "/MIR" "/R:2" "/W:1" "/NFL" "/NDL" "/NJH" "/NJS" "/NP" | Out-Host
    return ($LASTEXITCODE -lt 8)
}

function Remove-InstallBackup {
    Remove-Item -LiteralPath $BackupComplete -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
}

function Backup-Install {
    Remove-InstallBackup
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
    $copied = Invoke-AppMirror $InstallDir $BackupApp
    $venv = Join-Path $InstallDir ".venv"
    if ($copied -and (Test-Path -LiteralPath $venv)) {
        $copied = Invoke-TreeMirror $venv $BackupVenv
    }
    if (-not $copied) {
        Remove-InstallBackup
        Fail "Could not save a copy of the installed OpenWorkGraph before upgrading. Nothing was changed. Check that there is free disk space, then try again."
    }
    Set-Content -LiteralPath $BackupComplete -Value "complete" -Encoding ascii
    $script:BackupReady = $true
}

function Restore-Install {
    if (-not (Invoke-AppMirror $BackupApp $InstallDir)) { return $false }
    if (Test-Path -LiteralPath $BackupVenv) {
        if (-not (Invoke-TreeMirror $BackupVenv (Join-Path $InstallDir ".venv"))) { return $false }
    }
    return $true
}

# Replacing files under a running OpenWorkGraph (the tray, capture, or an AI
# app's OpenWorkGraph connection) can fail half way on locked files, and so can
# putting the old files back. Refuse before touching anything instead.
function Assert-NotRunning([string]$Root) {
    $prefix = $Root + [System.IO.Path]::DirectorySeparatorChar
    $running = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $path = $null
        try { $path = $_.Path } catch {}
        $path -and $path.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)
    })
    if ($running.Count -gt 0) {
        $names = ($running | ForEach-Object { "$($_.ProcessName) ($($_.Id))" }) -join ", "
        Fail "OpenWorkGraph is still running from $Root ($names). Quit OpenWorkGraph from its tray icon and close AI apps that use it, then run the installer again. Nothing was changed."
    }
}

try {
    Write-Host "Preparing OpenWorkGraph in $InstallDir ..."

    # Fail before downloading anything when another service owns the local API port.
    # This is intentionally a plain TCP probe: the launcher must never send evidence
    # to an unknown localhost process merely because it happens to answer HTTP.
    $portBusy = $false
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $async = $client.BeginConnect("127.0.0.1", 8787, $null, $null)
        if ($async.AsyncWaitHandle.WaitOne(250, $false) -and $client.Connected) {
            $portBusy = $true
        }
        $client.Close()
    } catch {}
    if ($portBusy) {
        Fail "Port 8787 is already in use. Close the existing OpenWorkGraph window/service (or the other app using 127.0.0.1:8787), then launch OpenWorkGraph again."
    }

    $sourceFull = [System.IO.Path]::GetFullPath($SourceDir).TrimEnd('\')
    $installFull = [System.IO.Path]::GetFullPath($InstallDir).TrimEnd('\')
    $upgrading = $sourceFull -ne $installFull
    if ($upgrading) {
        # The Windows setup program keeps its application, runtime and data in
        # .openworkgraph-src; mirroring a ZIP over it would delete them.
        if (Test-Path -LiteralPath (Join-Path $InstallDir ".openworkgraph-src")) {
            Fail "OpenWorkGraph in $InstallDir was installed with the OpenWorkGraph Windows setup program. To update it, run the newer OpenWorkGraph Windows setup program instead. Nothing was changed."
        }
        if ($sourceFull.StartsWith($installFull + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
            Fail "This copy of OpenWorkGraph is inside $InstallDir. Unpack the download somewhere else, such as Downloads, and start it from there. Nothing was changed."
        }
    }

    $recovering = Test-Path -LiteralPath $BackupComplete
    if ($upgrading -or $recovering) {
        Assert-NotRunning $installFull
    }
    if ($recovering) {
        Write-Host "An earlier OpenWorkGraph upgrade did not finish. Restoring the version that was installed before ..."
        if (-not (Restore-Install)) {
            Fail "Could not restore the version that was installed before an earlier upgrade was interrupted. Your data and settings were not changed. The saved copy is kept in $BackupDir."
        }
        Remove-InstallBackup
        Write-Host "OpenWorkGraph restored the version that was installed before the interrupted upgrade."
    } elseif (Test-Path -LiteralPath $BackupDir) {
        # A copy that never completed: the installed files were not touched yet.
        Remove-InstallBackup
    }

    if ($upgrading) {
        if (Test-Path -LiteralPath (Join-Path $InstallDir "pyproject.toml")) {
            Backup-Install
        }
        # Mirror application source while preserving local runtime, environment,
        # captured data and user configuration across upgrades.
        if (-not (Invoke-AppMirror $SourceDir $InstallDir)) {
            Fail "Could not copy OpenWorkGraph into the local application folder."
        }
    }

    if ([System.IO.Path]::GetFullPath($ScriptDir).TrimEnd('\') -ne $sourceFull) {
        $compat = @{
            "apps\desktop\start.py" = "start.py"
            "apps\desktop\config.example.json" = "config.example.json"
            "apps\desktop\demo_data.py" = "demo_data.py"
            "apps\desktop\windows_tray.py" = "windows_tray.py"
            "integrations\agents\owg_connect.py" = "owg_connect.py"
            "integrations\agents\owg_bootstrap.sh" = "owg_bootstrap.sh"
            "integrations\agents\owg_bootstrap.ps1" = "owg_bootstrap.ps1"
            "platform\distribution\launchers\START_ON_MAC.command" = "START_ON_MAC.command"
            "platform\distribution\launchers\START_ON_WINDOWS.bat" = "START_ON_WINDOWS.bat"
            "platform\distribution\launchers\START_ON_WINDOWS.ps1" = "START_ON_WINDOWS.ps1"
            "platform\distribution\launchers\TRY_DEMO_ON_MAC.command" = "TRY_DEMO_ON_MAC.command"
            "platform\distribution\launchers\TRY_DEMO_ON_WINDOWS.bat" = "TRY_DEMO_ON_WINDOWS.bat"
            "platform\distribution\launchers\ADD_BROWSER_SENSOR.command" = "ADD_BROWSER_SENSOR.command"
            "platform\distribution\launchers\ADD_BROWSER_SENSOR_WINDOWS.bat" = "ADD_BROWSER_SENSOR_WINDOWS.bat"
            "platform\distribution\installers\install.sh" = "install.sh"
            "platform\distribution\installers\install.ps1" = "install.ps1"
            "platform\distribution\installers\uninstall.sh" = "uninstall.sh"
            "platform\distribution\installers\uninstall.ps1" = "uninstall.ps1"
        }
        foreach ($entry in $compat.GetEnumerator()) {
            Copy-Item (Join-Path $SourceDir $entry.Key) (Join-Path $InstallDir $entry.Value) -Force
        }
    }

    Set-Location $InstallDir

    $env:UV_UNMANAGED_INSTALL = $UvBinDir
    $env:UV_NO_MODIFY_PATH = "1"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $RuntimeDir "python"
    $env:UV_CACHE_DIR = Join-Path $RuntimeDir "cache"

    if (-not (Test-Path $UvBin)) {
        Write-Host "Downloading runtime (first launch can take about 1 minute) ..."
        Write-Host "No system Python installation is required."
        New-Item -ItemType Directory -Force -Path $UvBinDir | Out-Null
        $installer = Join-Path $RuntimeDir "uv-install.ps1"
        Invoke-WebRequest -UseBasicParsing -Uri "https://astral.sh/uv/$UvVersion/install.ps1" -OutFile $installer
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $UvBin)) {
            Fail "Could not install the private uv runtime."
        }
        Remove-Item $installer -Force -ErrorAction SilentlyContinue
    }

    $Python = Join-Path $InstallDir ".venv\Scripts\python.exe"
    if (-not (Test-Path $Python)) {
        Write-Host "Downloading Python runtime (first launch can take about 1 minute) ..."
        Remove-Item (Join-Path $InstallDir ".venv") -Recurse -Force -ErrorAction SilentlyContinue
        & $UvBin venv --python 3.12 --managed-python .venv
        if ($LASTEXITCODE -ne 0) {
            Fail "Could not create OpenWorkGraph's private Python environment."
        }
    }

    # Only migrate the managed private environment. Local evidence and auth
    # paths, launchers, browser pairing and system Python are unchanged.
    $PackageState = & $Python -m shared.package_identity
    if ($LASTEXITCODE -ne 0 -or $PackageState -notin @("legacy", "missing", "current")) {
        Fail "Could not determine private package identity."
    }
    $ReinstallArgs = @()
    if ($PackageState -eq "legacy") {
        & $UvBin pip uninstall --python $Python workflow-observer
        if ($LASTEXITCODE -ne 0) { Fail "Private package migration failed." }
        $ReinstallArgs = @("--reinstall-package", "openworkgraph")
    }
    Write-Host "Checking OpenWorkGraph dependencies ..."
    & $UvBin pip install --python $Python @ReinstallArgs -e ".[desktop]" --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) {
        Fail "Dependency installation failed."
    }

    if (-not (Test-Path "config.json")) {
        Copy-Item "config.example.json" "config.json"
    }

    # The new version is fully in place; the saved copy is no longer needed.
    if ($BackupReady) {
        Remove-InstallBackup
        $BackupReady = $false
    }

    if ($Mode -eq "demo") {
        Write-Host "Starting OpenWorkGraph demo ..."
    } else {
        Write-Host "Starting OpenWorkGraph ..."
    }
    Write-Host "The dashboard will open at http://127.0.0.1:8787"
    & $Python start.py --mode $Mode
    exit $LASTEXITCODE
}
catch {
    $FailureMessage = $_.Exception.Message
    Write-Host ""
    Write-Host "OpenWorkGraph setup did not complete." -ForegroundColor Red
    Write-Host $FailureMessage -ForegroundColor Red
    if ($BackupReady) {
        Write-Host "Restoring the previous OpenWorkGraph version ..."
        if (Restore-Install) {
            Remove-InstallBackup
            Write-Host "The upgrade did not complete, so the previous version was restored. Your data and settings were not changed." -ForegroundColor Yellow
        } else {
            Write-Host "The previous version could not be restored automatically. Your data and settings were not changed. A copy of the previous version is kept in $BackupDir and will be restored the next time you start OpenWorkGraph." -ForegroundColor Red
        }
    }
    Write-Host "Setup log: $LogFile"
    exit 1
}
finally {
    try { Stop-Transcript | Out-Null } catch {}
}
