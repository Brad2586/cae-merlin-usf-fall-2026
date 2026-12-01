$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$specPath = Join-Path $PSScriptRoot "MerlinDashboard.spec"
$workPath = Join-Path $PSScriptRoot "build"

py -3.11 -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing PyInstaller for Python 3.11..."
    py -3.11 -m pip install --user pyinstaller
}

Write-Host "Building MerlinDashboard.exe..."
py -3.11 -m PyInstaller `
    --noconfirm `
    --clean `
    --distpath $projectRoot `
    --workpath $workPath `
    $specPath

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}

Write-Host "Dashboard created at $(Join-Path $projectRoot 'MerlinDashboard.exe')"
