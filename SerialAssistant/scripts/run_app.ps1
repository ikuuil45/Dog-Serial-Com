param(
    [switch]$ReinstallVenv
)

$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$VenvPath = Join-Path $RepoRoot '.venv'
$PythonExe = 'python'

function Ensure-Venv {
    param([bool]$Recreate)

    if ($Recreate -and (Test-Path $VenvPath)) {
        Write-Host "Removing existing virtual environment..." -ForegroundColor Yellow
        Remove-Item $VenvPath -Recurse -Force
    }

    if (-not (Test-Path $VenvPath)) {
        Write-Host "Creating virtual environment..." -ForegroundColor Cyan
        & $PythonExe -m venv $VenvPath
    }
}

Ensure-Venv -Recreate:$ReinstallVenv

$VenvPython = Join-Path $VenvPath 'Scripts\python.exe'

Write-Host "Upgrading pip / wheel..." -ForegroundColor Cyan
& $VenvPython -m pip install --upgrade pip wheel setuptools | Out-Null

Write-Host "Installing project dependencies..." -ForegroundColor Cyan
& $VenvPython -m pip install -r (Join-Path $RepoRoot 'requirements.txt')

Write-Host "Launching Dog Serial Com..." -ForegroundColor Green
& $VenvPython -m serial_assistant.app
