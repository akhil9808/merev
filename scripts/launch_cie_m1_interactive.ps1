<#
.SYNOPSIS
One-time, user-authorized interactive launcher for MEREV CIE Milestone 1 demo.
Must be executed from an interactive PowerShell session on WinSta0\Default.
Does NOT bypass Windows security, create scheduled tasks, or use Session 0.
#>
param(
    [switch]$Authorized
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

# Verify we are executing inside the interactive WinSta0\Default desktop (not exebox/Session 0)
$deskCheck = python -c @"
import ctypes
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
tid = kernel32.GetCurrentThreadId()
hdesk = user32.GetThreadDesktop(tid)
buf = ctypes.create_unicode_buffer(256)
needed = ctypes.c_uint()
user32.GetUserObjectInformationW(hdesk, 2, buf, ctypes.sizeof(buf), ctypes.byref(needed))
print(buf.value)
"@

if ($deskCheck.Trim() -ne "Default") {
    Write-Host "[BLOCKED] Current thread desktop is '$($deskCheck.Trim())' (expected 'Default')." -ForegroundColor Yellow
    Write-Host "Run this script from an interactive PowerShell window on your Windows desktop (WinSta0\Default):"
    Write-Host "  Set-Location `"$RepoRoot`""
    Write-Host "  .\scripts\launch_cie_m1_interactive.ps1 -Authorized"
    exit 2
}

if (-not $Authorized) {
    $ans = Read-Host "Authorize one-time harmless MEREV CIE Milestone 1 Notepad demo on WinSta0\Default? [y/N]"
    if ($ans -notin @("y", "Y", "yes", "YES")) {
        Write-Host "[CANCELLED] User did not authorize interactive desktop demo."
        exit 1
    }
}

Write-Host "[MEREV CIE] Launching one-time interactive Notepad demonstration on WinSta0\Default..." -ForegroundColor Cyan
python scripts\cie_milestone1_live_demo.py
exit $LASTEXITCODE
