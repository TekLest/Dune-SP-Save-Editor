$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

python -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller is missing. Install it with: python -m pip install -r .\requirements-build.txt"
    exit 1
}

python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name DuneSaveEditor `
    --distpath .\dist `
    --workpath .\build\pyinstaller `
    --specpath .\build `
    .\dune_save_editor.py

if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "Built: $PSScriptRoot\dist\DuneSaveEditor.exe"
