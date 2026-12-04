# AKM MONITORING - Windows skriptlari uchun umumiy funksiyalar (PowerShell 5.1 bilan mos).
$ErrorActionPreference = 'Stop'

$AkmRoot = if ($env:AKM_ROOT) { $env:AKM_ROOT } else { 'C:\AKM' }
if ($AkmRoot.Contains(' ')) { throw "AKM papkasi yo'lida bo'sh joy bo'lmasin: $AkmRoot" }
$AppDir = Join-Path $AkmRoot 'app'
$BackendDir = Join-Path $AppDir 'backend'
$FrontendDir = Join-Path $AppDir 'frontend'
$WinDeployDir = Join-Path $AppDir 'deploy\windows'
$ToolsDir = Join-Path $AkmRoot 'tools'
$LogDir = Join-Path $AkmRoot 'logs'
$ConfigFile = Join-Path $AkmRoot 'akm.env'
$Nssm = Join-Path $ToolsDir 'nssm.exe'
$Caddy = Join-Path $ToolsDir 'caddy.exe'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'
$Services = @('AKM-Backend', 'AKM-Scheduler', 'AKM-Frontend', 'AKM-Caddy')

function Write-Step([string]$Text) { Write-Host ''; Write-Host "==> $Text" -ForegroundColor Cyan }

function Write-Utf8File([string]$Path, [string]$Text) {
  # BOM'siz UTF-8 (Python .env ni shunday o'qiydi; PowerShell 5.1 ning Set-Content -Encoding UTF8 BOM qo'shadi)
  [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding($false)))
}

function New-RandomSecret([int]$Length) {
  $chars = [char[]]'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
  $bytes = New-Object byte[] $Length
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function Read-AkmConfig {
  if (-not (Test-Path $ConfigFile)) { throw "Sozlamalar fayli yo'q: $ConfigFile (avval install.ps1)" }
  $cfg = @{}
  foreach ($line in Get-Content -Path $ConfigFile -Encoding UTF8) {
    $t = $line.Trim()
    if ($t -eq '' -or $t.StartsWith('#') -or -not $t.Contains('=')) { continue }
    $i = $t.IndexOf('=')
    $cfg[$t.Substring(0, $i).Trim()] = $t.Substring($i + 1).Trim()
  }
  $cfg
}

function Get-Cfg($Cfg, [string]$Key, [string]$Default = '') {
  if ($Cfg.ContainsKey($Key) -and $Cfg[$Key] -ne '') { return $Cfg[$Key] }
  return $Default
}

function Invoke-Native {
  # Tashqi dastur; chiqish kodi 0 bo'lmasa - xato
  param([string]$Exe, [string[]]$Arguments, [string]$WorkDir = $null)
  if ($WorkDir) { Push-Location $WorkDir }
  try {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$([IO.Path]::GetFileName($Exe)) xato bilan tugadi (kod $LASTEXITCODE): $($Arguments -join ' ')" }
  } finally {
    if ($WorkDir) { Pop-Location }
  }
}

function Set-BackendEnvironment($Cfg) {
  # manage.py buyruqlari uchun (xizmatlar o'z muhitini NSSM orqali oladi)
  $env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
}

function Invoke-Manage($Cfg, [string[]]$Arguments) {
  Set-BackendEnvironment $Cfg
  Invoke-Native -Exe $VenvPython -Arguments (@('manage.py') + $Arguments) -WorkDir $BackendDir
}

function Set-PgPassword($Cfg) { $env:PGPASSWORD = Get-Cfg $Cfg 'DB_PASSWORD' }

function Get-PgTool($Cfg, [string]$Name) {
  $path = Join-Path (Get-Cfg $Cfg 'PG_BIN' 'C:\Program Files\PostgreSQL\17\bin') "$Name.exe"
  if (-not (Test-Path $path)) { throw "$Name.exe topilmadi: $path (akm.env dagi PG_BIN)" }
  $path
}

function Stop-AkmServices([string[]]$Names = $Services) {
  foreach ($n in $Names) {
    $s = Get-Service -Name $n -ErrorAction SilentlyContinue
    if ($s -and $s.Status -ne 'Stopped') { Stop-Service -Name $n -Force; Write-Host "to'xtatildi: $n" }
  }
}

function Start-AkmServices([string[]]$Names = $Services) {
  foreach ($n in $Names) {
    if (Get-Service -Name $n -ErrorAction SilentlyContinue) { Start-Service -Name $n; Write-Host "ishga tushdi: $n" }
  }
}

function Wait-BackendHealthy([int]$Seconds = 90) {
  $deadline = (Get-Date).AddSeconds($Seconds)
  while ((Get-Date) -lt $deadline) {
    try {
      $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 5
      if ($r.StatusCode -eq 200) { return $r.Content }
    } catch { Start-Sleep -Seconds 2 }
  }
  throw "Backend javob bermadi - log: $LogDir\backend.err.log"
}

function Get-NodeExe {
  # 1) PATH; 2) o'rnatilgan AKM-Frontend xizmatidagi yo'l; 3) standart o'rnatish papkasi
  $c = Get-Command node.exe -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  if ((Test-Path $Nssm) -and (Get-Service -Name 'AKM-Frontend' -ErrorAction SilentlyContinue)) {
    $p = ((& $Nssm get AKM-Frontend Application) -join '').Replace([string][char]0, '').Trim()
    if ($p -and (Test-Path $p)) { return $p }
  }
  foreach ($p in @("$env:ProgramFiles\nodejs\node.exe", "${env:ProgramFiles(x86)}\nodejs\node.exe")) { if (Test-Path $p) { return $p } }
  throw 'node.exe topilmadi - Node.js o''rnatilganini tekshiring (yangi PowerShell oynasida: node -v)'
}

function Get-NpmInvocation {
  # npm.cmd PATH'da bo'lmasa - node.exe yonidagi npm (npm-cli.js node orqali ishga tushiriladi)
  $c = Get-Command npm.cmd -ErrorAction SilentlyContinue
  if ($c) { return @{ Exe = $c.Source; Prefix = @() } }
  $node = Get-NodeExe
  $dir = Split-Path $node
  $cli = Join-Path $dir 'node_modules\npm\bin\npm-cli.js'
  if (Test-Path $cli) { return @{ Exe = $node; Prefix = @($cli) } }
  $cmd = Join-Path $dir 'npm.cmd'
  if (Test-Path $cmd) { return @{ Exe = $cmd; Prefix = @() } }
  throw "npm topilmadi ($dir) - Node.js ni qayta o'rnating"
}

function Build-Frontend {
  Write-Step 'Frontend: paketlar va build (bir necha daqiqa)'
  $env:NEXT_PUBLIC_AKM_DRF = '1'
  $env:NEXT_PUBLIC_DEMO = '0'
  $env:AKM_DRF_URL = 'http://127.0.0.1:8000'
  $env:AKM_STANDALONE = '1'
  $env:NEXT_TELEMETRY_DISABLED = '1'
  $npm = Get-NpmInvocation
  # npm ichida chaqiriladigan node ham topilsin (PATH'da bo'lmasa)
  $env:Path = (Split-Path (Get-NodeExe)) + ';' + $env:Path
  Invoke-Native -Exe $npm.Exe -Arguments ($npm.Prefix + @('ci', '--no-audit', '--no-fund')) -WorkDir $FrontendDir
  Invoke-Native -Exe $npm.Exe -Arguments ($npm.Prefix + @('run', 'build')) -WorkDir $FrontendDir
  $standalone = Join-Path $FrontendDir '.next\standalone'
  # eski nusxa ustiga ichma-ich ko'chmasin (Copy-Item mavjud papka ichiga ko'chiradi)
  foreach ($pair in @(@('.next\static', '.next\static'), @('public', 'public'))) {
    $dest = Join-Path $standalone $pair[1]
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Copy-Item -Recurse -Force (Join-Path $FrontendDir $pair[0]) $dest
  }
}

function Install-Backend($Cfg) {
  Write-Step 'Backend: Python muhiti va paketlar'
  if (-not (Test-Path $VenvPython)) {
    $py = (Get-Command python.exe).Source
    Invoke-Native -Exe $py -Arguments @('-m', 'venv', (Join-Path $BackendDir '.venv'))
  }
  Invoke-Native -Exe $VenvPython -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip', '-q')
  Invoke-Native -Exe $VenvPython -Arguments @('-m', 'pip', 'install', '-q', '-r', (Join-Path $BackendDir 'requirements\windows.txt'))
}

function Write-BackendEnv($Cfg) {
  $data = Get-Cfg $Cfg 'AKM_DATA' (Join-Path $AkmRoot 'data')
  $db = 'postgres://{0}:{1}@{2}:{3}/{4}' -f (Get-Cfg $Cfg 'DB_USER' 'akm'), (Get-Cfg $Cfg 'DB_PASSWORD'), (Get-Cfg $Cfg 'DB_HOST' '127.0.0.1'), (Get-Cfg $Cfg 'DB_PORT' '5432'), (Get-Cfg $Cfg 'DB_NAME' 'akm')
  $lines = @(
    '# install.ps1 / update.ps1 yaratadi (C:\AKM\akm.env dan) - qo''lda o''zgartirmang',
    'DJANGO_SETTINGS_MODULE=config.settings.prod',
    "DJANGO_SECRET_KEY=$(Get-Cfg $Cfg 'DJANGO_SECRET_KEY')",
    "DJANGO_ALLOWED_HOSTS=$(Get-Cfg $Cfg 'AKM_HOST')",
    "CSRF_TRUSTED_ORIGINS=$(Get-Cfg $Cfg 'AKM_ORIGIN')",
    "AKM_HTTPS=$(Get-Cfg $Cfg 'AKM_HTTPS' '1')",
    "DATABASE_URL=$db",
    'NUM_PROXIES=1',
    'ENGINE_API_PUBLIC=0',
    "LOG_LEVEL=$(Get-Cfg $Cfg 'LOG_LEVEL' 'INFO')",
    "MEDIA_ROOT=$(Join-Path $data 'media')",
    "STATIC_ROOT=$(Join-Path $data 'static')",
    "AKM_THREADS=$(Get-Cfg $Cfg 'AKM_THREADS' '8')",
    "AKM_PASSWORD_VALIDATION=$(Get-Cfg $Cfg 'AKM_PASSWORD_VALIDATION' '1')"
  )
  Write-Utf8File (Join-Path $BackendDir '.env') (($lines -join "`n") + "`n")
}

function Register-AkmService {
  param([string]$Name, [string]$Exe, [string]$Arguments, [string]$WorkDir, [string[]]$Environment, [string]$DependsOn = '', [string]$Description)
  if (-not (Get-Service -Name $Name -ErrorAction SilentlyContinue)) {
    Invoke-Native -Exe $Nssm -Arguments @('install', $Name, $Exe)
  }
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'Application', $Exe)
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppParameters', $Arguments)
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppDirectory', $WorkDir)
  Invoke-Native -Exe $Nssm -Arguments (@('set', $Name, 'AppEnvironmentExtra') + $Environment)
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'Description', $Description)
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'Start', 'SERVICE_AUTO_START')
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppExit', 'Default', 'Restart')
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppRestartDelay', '5000')
  $base = Join-Path $LogDir ($Name.Replace('AKM-', '').ToLower())
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppStdout', "$base.out.log")
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppStderr', "$base.err.log")
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppRotateFiles', '1')
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppRotateOnline', '1')
  Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'AppRotateBytes', '10485760')
  if ($DependsOn) { Invoke-Native -Exe $Nssm -Arguments @('set', $Name, 'DependOnService', $DependsOn) }
  Write-Host "xizmat: $Name"
}

function Register-AkmServices($Cfg) {
  Write-Step 'Windows xizmatlari (NSSM)'
  $data = Get-Cfg $Cfg 'AKM_DATA' (Join-Path $AkmRoot 'data')
  $pg = Get-Cfg $Cfg 'PG_SERVICE' 'postgresql-x64-17'
  if (-not (Get-Service -Name $pg -ErrorAction SilentlyContinue)) { $pg = '' }
  $node = Get-NodeExe
  $tz = 'TZ=Asia/Tashkent'

  Register-AkmService -Name 'AKM-Backend' -Exe $VenvPython -Arguments 'serve_waitress.py' -WorkDir $BackendDir `
    -Environment @('DJANGO_SETTINGS_MODULE=config.settings.prod', 'PYTHONUNBUFFERED=1', $tz) -DependsOn $pg `
    -Description 'AKM MONITORING backend (Django, waitress, 127.0.0.1:8000)'
  Register-AkmService -Name 'AKM-Scheduler' -Exe $VenvPython -Arguments 'manage.py run_scheduler' -WorkDir $BackendDir `
    -Environment @('DJANGO_SETTINGS_MODULE=config.settings.prod', 'PYTHONUNBUFFERED=1', $tz) -DependsOn $pg `
    -Description 'AKM MONITORING rejali ishlar (muddat eslatmalari)'
  Register-AkmService -Name 'AKM-Frontend' -Exe $node -Arguments 'server.js' -WorkDir (Join-Path $FrontendDir '.next\standalone') `
    -Environment @('NODE_ENV=production', 'PORT=3000', 'HOSTNAME=127.0.0.1', 'NEXT_TELEMETRY_DISABLED=1', $tz) `
    -Description 'AKM MONITORING frontend (Next.js, 127.0.0.1:3000)'
  # yo'lda bo'sh joy bo'lmasin (C:\AKM) - PowerShell 5.1 ichki qo'shtirnoqlarni to'g'ri uzatmaydi
  Register-AkmService -Name 'AKM-Caddy' -Exe $Caddy -Arguments ('run --config {0} --adapter caddyfile' -f (Join-Path $WinDeployDir 'Caddyfile')) `
    -WorkDir $ToolsDir `
    -Environment @("AKM_SITE_ADDRESS=$(Get-Cfg $Cfg 'AKM_SITE_ADDRESS')", "AKM_STATIC_ROOT=$((Join-Path $data 'static').Replace('\', '/'))", "XDG_DATA_HOME=$(Join-Path $data 'caddy')", "XDG_CONFIG_HOME=$(Join-Path $data 'caddy-config')") `
    -Description 'AKM MONITORING teskari proksi va HTTPS (Caddy, 80/443)'
}
