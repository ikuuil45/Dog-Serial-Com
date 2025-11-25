param(
    [string]$BuildDir = "dist",
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$VenvPath = Join-Path $RepoRoot '.venv'
$PythonExe = 'python'

function Ensure-Venv {
    if (-not (Test-Path $VenvPath)) {
        Write-Host "Virtual environment missing, creating..." -ForegroundColor Yellow
        & $PythonExe -m venv $VenvPath
    }
}

Ensure-Venv

$VenvPython = Join-Path $VenvPath 'Scripts\python.exe'

Write-Host "Installing build dependencies (pyinstaller)..." -ForegroundColor Cyan
& $VenvPython -m pip install --upgrade pip wheel setuptools pyinstaller
& $VenvPython -m pip install -r (Join-Path $RepoRoot 'requirements.txt')

if ($Clean -and (Test-Path (Join-Path $RepoRoot 'build'))) {
    Write-Host "Cleaning previous build artifacts..." -ForegroundColor Yellow
    Remove-Item (Join-Path $RepoRoot 'build') -Recurse -Force
}

Write-Host "Running PyInstaller..." -ForegroundColor Green
Push-Location $RepoRoot
$cleanArgs = @()
if ($Clean) { $cleanArgs = @('--clean') }
& $VenvPython -m PyInstaller `
    --name "DogSerialCom" `
    --noconfirm `
    --noconsole `
    --add-data "serial_assistant/assets;assets" `
    @cleanArgs `
    serial_assistant/app.py
Pop-Location

Write-Host ""
Write-Host "PyInstaller build complete. Output can be found under:" -ForegroundColor Green
Write-Host "  $RepoRoot\$BuildDir" -ForegroundColor Green
