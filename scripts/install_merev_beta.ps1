# MEREV Private Beta 0.1 - Windows Installer & Environment Setup Script
# Checks prerequisites, verifies Ollama and local models, ensures frontend
# and backend dependencies, and generates desktop and start menu shortcuts.

$ErrorActionPreference = "Stop"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "             MEREV OS - PRIVATE BETA 0.1 SETUP              " -ForegroundColor Cyan
Write-Host "        Your intelligence. Your machine. Your future.       " -ForegroundColor DarkGray
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

# 1. Check Python
Write-Host "[1/6] Checking Python installation..." -ForegroundColor Yellow
try {
    $pythonVer = python --version 2>&1
    Write-Host "      Found: $pythonVer" -ForegroundColor Green
} catch {
    Write-Host "      ERROR: Python 3.11+ is not found in PATH." -ForegroundColor Red
    exit 1
}

# 2. Check Node.js
Write-Host "[2/6] Checking Node.js installation..." -ForegroundColor Yellow
try {
    $nodeVer = node --version 2>&1
    Write-Host "      Found Node.js: $nodeVer" -ForegroundColor Green
} catch {
    Write-Host "      ERROR: Node.js 18+ is not found in PATH." -ForegroundColor Red
    exit 1
}

# 3. Check Ollama
Write-Host "[3/6] Checking Ollama local inference service..." -ForegroundColor Yellow
try {
    $ollamaResp = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -Method Get -TimeoutSec 3 -ErrorAction Stop
    $modelCount = $ollamaResp.models.Count
    Write-Host "      Ollama is online with $modelCount local model(s) installed." -ForegroundColor Green
    
    # Check for recommended model
    $hasQwen = $false
    foreach ($m in $ollamaResp.models) {
        if ($m.name -like "*qwen2.5:3b*") {
            $hasQwen = $true
            break
        }
    }
    if ($hasQwen) {
        Write-Host "      Recommended model 'qwen2.5:3b' is installed." -ForegroundColor Green
    } else {
        Write-Host "      Warning: Recommended model 'qwen2.5:3b' not detected." -ForegroundColor DarkYellow
        Write-Host "      You can download it with: ollama run qwen2.5:3b" -ForegroundColor DarkGray
    }
} catch {
    Write-Host "      Warning: Ollama service not responding at http://127.0.0.1:11434." -ForegroundColor DarkYellow
    Write-Host "      Please ensure Ollama is running before starting MEREV." -ForegroundColor DarkYellow
}

# 4. Check Frontend packages
Write-Host "[4/6] Checking frontend build directory..." -ForegroundColor Yellow
$frontendDir = Join-Path $RepoRoot "nexora-frontend"
if (Test-Path (Join-Path $frontendDir "node_modules")) {
    Write-Host "      Frontend dependencies are present." -ForegroundColor Green
} else {
    Write-Host "      Installing frontend dependencies (npm install)..." -ForegroundColor Yellow
    Push-Location $frontendDir
    npm install
    Pop-Location
}

# 5. Create Desktop and Start Menu Shortcuts
Write-Host "[5/6] Creating Windows Desktop and Start Menu shortcuts..." -ForegroundColor Yellow
$WshShell = New-Object -ComObject WScript.Shell
$DesktopPath = [System.Environment]::GetFolderPath([System.Environment+SpecialFolder]::Desktop)
if (-not $DesktopPath) {
    $DesktopPath = Join-Path $env:USERPROFILE "Desktop"
}
$ProgramsPath = [System.Environment]::GetFolderPath([System.Environment+SpecialFolder]::Programs)
if (-not $ProgramsPath) {
    $ProgramsPath = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
}

$LauncherScript = Join-Path $RepoRoot "scripts\merev_launcher.pyw"

# Desktop Shortcut
try {
    if (Test-Path -Path $DesktopPath -ErrorAction Stop) {
        $ShortcutPath = Join-Path $DesktopPath "MEREV OS.lnk"
        $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
        $Shortcut.TargetPath = "pythonw.exe"
        $Shortcut.Arguments = '"' + $LauncherScript + '"'
        $Shortcut.WorkingDirectory = $RepoRoot
        $Shortcut.Description = "MEREV Personal AI Operating System"
        $Shortcut.Save()
        Write-Host "      Desktop shortcut created: $ShortcutPath" -ForegroundColor Green
    }
} catch {
    Write-Host "      Desktop shortcut creation skipped (sandboxed or permission restricted)." -ForegroundColor DarkGray
}

# Start Menu Shortcut
try {
    if (-not (Test-Path $ProgramsPath -ErrorAction Stop)) {
        New-Item -ItemType Directory -Path $ProgramsPath -Force -ErrorAction Stop | Out-Null
    }
    $StartMenuDir = Join-Path $ProgramsPath "MEREV OS"
    if (-not (Test-Path $StartMenuDir -ErrorAction Stop)) {
        New-Item -ItemType Directory -Path $StartMenuDir -Force -ErrorAction Stop | Out-Null
    }
    $StartShortcutPath = Join-Path $StartMenuDir "MEREV OS.lnk"
    $StartShortcut = $WshShell.CreateShortcut($StartShortcutPath)
    $StartShortcut.TargetPath = "pythonw.exe"
    $StartShortcut.Arguments = '"' + $LauncherScript + '"'
    $StartShortcut.WorkingDirectory = $RepoRoot
    $StartShortcut.Description = "MEREV Personal AI Operating System"
    $StartShortcut.Save()
    Write-Host "      Start Menu shortcut created: $StartShortcutPath" -ForegroundColor Green
} catch {
    Write-Host "      Start menu shortcut creation skipped (sandboxed or permission restricted)." -ForegroundColor DarkGray
}

# 6. Verify Installation Integrity
Write-Host "[6/6] Verifying MEREV Private Beta integrity..." -ForegroundColor Yellow
$hashOutput = (Get-FileHash -Algorithm SHA256 "core/planning/planning_engine.py").Hash.ToLower()
if ($hashOutput.Trim() -eq "a8ec55db1b324c24e943c9f7d97f30221c6fc0e894801c7de8a202ca7208d569") {
    Write-Host "      Planning Engine baseline integrity: PASSED (SHA-256 match)" -ForegroundColor Green
} else {
    Write-Host "      Planning Engine baseline integrity: MISMATCH ($hashOutput)" -ForegroundColor Red
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "        MEREV PRIVATE BETA 0.1 SETUP COMPLETE!              " -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "To launch MEREV:"
Write-Host "  1. Double click MEREV OS on your Desktop, OR"
Write-Host "  2. Run: python scripts\merev_launcher.pyw, OR"
Write-Host "  3. Run: scripts\merev_setup.bat"
Write-Host ""
