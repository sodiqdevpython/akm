# Windows kompyuterdan serverga yuborish uchun arxiv: backend + frontend + deploy (node_modules, .venv, .env'larsiz).
# Ishlatish (PowerShell, C:\akm\deploy ichida):   .\scripts\package.ps1
# Natija: C:\akm\akm-release-<sana>.tgz  →  serverga: scp C:\akm\akm-release-*.tgz user@server:/opt/akm/
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$out = Join-Path $root "akm-release-$stamp.tgz"
Push-Location $root
try {
  tar -czf $out `
    --exclude='node_modules' --exclude='.next' --exclude='.venv' --exclude='.git' --exclude='.data' `
    --exclude='__pycache__' --exclude='.pytest_cache' --exclude='.mypy_cache' --exclude='.ruff_cache' --exclude='.hypothesis' `
    --exclude='.coverage' --exclude='media' --exclude='staticfiles' --exclude='*.tsbuildinfo' --exclude='.claude' `
    --exclude='.env' --exclude='.env.db' --exclude='.env.local' `
    backend frontend deploy
} finally { Pop-Location }
Write-Host "Tayyor: $out ($([math]::Round((Get-Item $out).Length / 1MB, 1)) MB)"
Write-Host "Serverga: scp `"$out`" <foydalanuvchi>@<server>:/opt/akm/"
