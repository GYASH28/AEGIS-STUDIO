$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
python -m venv .venv
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\.venv\Scripts\python.exe -m pip install ".[desktop]"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Installed local Python environment. Android SDK Platform-Tools and Build-Tools must be installed separately."
Write-Host "Launch with: .\.venv\Scripts\aegis-studio.exe"
