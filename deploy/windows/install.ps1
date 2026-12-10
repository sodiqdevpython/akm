#Requires -RunAsAdministrator
<#
  AKM MONITORING - Windows Server 2019 ga o'rnatish (Docker'siz). Qo'llanma: WINDOWS.md

  Oldindan o'rnatilgan bo'lishi kerak: PostgreSQL 17, Python 3.12, Node.js 24 LTS,
  C:\AKM\tools\caddy.exe, C:\AKM\tools\nssm.exe; kod - C:\AKM\app (backend, frontend, deploy).

  1-marta: C:\AKM\akm.env yaratiladi (maxfiy kalitlar avtomatik) va skript to'xtaydi -> manzilni yozing -> qayta ishga tushiring.
  Qayta ishga tushirish xavfsiz (idempotent): bor narsalar yangilanadi, ma'lumot o'chirilmaydi.

  Ishlatish (PowerShell, Administrator):  C:\AKM\app\deploy\windows\install.ps1
#>
. (Join-Path $PSScriptRoot 'common.ps1')

Write-Step 'Tekshiruv'
$missing = @()
if (-not (Get-Command python.exe -ErrorAction SilentlyContinue)) { $missing += 'python.exe' }
try { $null = Get-NpmInvocation } catch { $missing += 'node.exe / npm' }
foreach ($f in $Nssm, $Caddy) { if (-not (Test-Path $f)) { $missing += $f } }
foreach ($d in $BackendDir, $FrontendDir, $WinDeployDir) { if (-not (Test-Path $d)) { $missing += $d } }
if ($missing.Count) { throw ("Topilmadi (WINDOWS.md, 1-qadam): " + ($missing -join ', ')) }
Write-Host ("python: " + (& python.exe --version) + " | node: " + (& (Get-NodeExe) -v))

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
if (-not (Test-Path $ConfigFile)) {
  $text = Get-Content -Path (Join-Path $WinDeployDir 'akm.env.example') -Raw -Encoding UTF8
  $text = $text -replace '(?m)^DJANGO_SECRET_KEY=.*$', ('DJANGO_SECRET_KEY=' + (New-RandomSecret 64))
  $text = $text -replace '(?m)^DB_PASSWORD=.*$', ('DB_PASSWORD=' + (New-RandomSecret 40))
  # oxirida yangi qator bo'lsin: keyin qo'shilgan qator (Add-Content) oldingisiga yopishib qolmasin
  if (-not $text.EndsWith("`n")) { $text += "`r`n" }
  Write-Utf8File $ConfigFile $text
  Write-Host ''
  Write-Host "Yaratildi: $ConfigFile" -ForegroundColor Green
  Write-Host 'Endi undagi sayt manzilini yozing (AKM_SITE_ADDRESS, AKM_HOST, AKM_ORIGIN, AKM_HTTPS) va skriptni qayta ishga tushiring:'
  Write-Host "  notepad $ConfigFile"
  exit 0
}

$cfg = Read-AkmConfig
if ((Get-Cfg $cfg 'AKM_HOST') -eq 'akm.example.uz') { throw "akm.env dagi manzil hali namunaviy (akm.example.uz): notepad $ConfigFile" }
$data = Get-Cfg $cfg 'AKM_DATA' (Join-Path $AkmRoot 'data')
foreach ($d in 'media', 'static', 'caddy', 'caddy-config') { New-Item -ItemType Directory -Force -Path (Join-Path $data $d) | Out-Null }
New-Item -ItemType Directory -Force -Path (Get-Cfg $cfg 'BACKUP_DIR' (Join-Path $AkmRoot 'backups')) | Out-Null

Write-Step "PostgreSQL: foydalanuvchi va baza ($(Get-Cfg $cfg 'DB_NAME' 'akm'))"
$psql = Get-PgTool $cfg 'psql'
$dbUser = Get-Cfg $cfg 'DB_USER' 'akm'; $dbName = Get-Cfg $cfg 'DB_NAME' 'akm'
$pgArgs = @('-h', (Get-Cfg $cfg 'DB_HOST' '127.0.0.1'), '-p', (Get-Cfg $cfg 'DB_PORT' '5432'), '-U', 'postgres', '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-tA')
if (-not $env:AKM_PG_SUPERUSER_PASSWORD) {
  $sec = Read-Host -AsSecureString "PostgreSQL 'postgres' foydalanuvchisining paroli (o'rnatishda kiritgansiz)"
  $env:PGPASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
} else {
  $env:PGPASSWORD = $env:AKM_PG_SUPERUSER_PASSWORD
}
$dbPass = Get-Cfg $cfg 'DB_PASSWORD'
$roleExists = & $psql @pgArgs -c "select 1 from pg_roles where rolname = '$dbUser'"
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL'ga ulanib bo'lmadi (parol yoki xizmat): $psql" }
if ($roleExists -eq '1') {
  Invoke-Native -Exe $psql -Arguments ($pgArgs + @('-c', "alter role $dbUser with login createdb password '$dbPass'")) | Out-Null
  Write-Host "foydalanuvchi bor: $dbUser (parol akm.env bilan moslandi)"
} else {
  Invoke-Native -Exe $psql -Arguments ($pgArgs + @('-c', "create role $dbUser with login createdb password '$dbPass'")) | Out-Null
  Write-Host "yaratildi: $dbUser"
}
$dbExists = & $psql @pgArgs -c "select 1 from pg_database where datname = '$dbName'"
if ($dbExists -eq '1') { Write-Host "baza bor: $dbName" } else {
  Invoke-Native -Exe $psql -Arguments ($pgArgs + @('-c', "create database $dbName owner $dbUser encoding 'UTF8' template template0")) | Out-Null
  Write-Host "yaratildi: $dbName"
}
Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue

Stop-AkmServices
Install-Backend $cfg
Write-BackendEnv $cfg

Write-Step 'Migratsiyalar, admin static, hisobot shakllari'
Invoke-Manage $cfg @('migrate', '--noinput')
Invoke-Manage $cfg @('collectstatic', '--noinput', '-v', '0')
Invoke-Manage $cfg @('remove_legacy_templates', '--yes')
Invoke-Manage $cfg @('open_published_campaigns', '--yes')
Invoke-Manage $cfg @('seed_forms')
Invoke-Manage $cfg @('upgrade_forms')

Build-Frontend
Register-AkmServices $cfg

Write-Step 'Firewall (80, 443)'
foreach ($port in 80, 443) {
  $rule = "AKM MONITORING TCP $port"
  if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $rule -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow | Out-Null
    Write-Host "ochildi: $port"
  } else { Write-Host "bor: $port" }
}

Write-Step 'Kunlik zaxira (Task Scheduler, har kuni 02:30)'
$backupScript = Join-Path $WinDeployDir 'backup.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$backupScript`""
$trigger = New-ScheduledTaskTrigger -Daily -At '02:30'
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName 'AKM-Backup' -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
Write-Host 'vazifa: AKM-Backup'

Write-Step 'Ishga tushirish'
Start-AkmServices
$health = Wait-BackendHealthy
Write-Host $health
Start-Sleep -Seconds 3
Get-Service $Services | Format-Table Name, Status, StartType -AutoSize

Write-Host ''
Write-Host "Tayyor: $(Get-Cfg $cfg 'AKM_ORIGIN')" -ForegroundColor Green
Write-Host 'Keyingi qadamlar (WINDOWS.md, 5-qadam):'
Write-Host '  Tashkilotlar:   C:\AKM\app\deploy\windows\manage.ps1 seed_organizations'
Write-Host '  Boshqaruvchi:   C:\AKM\app\deploy\windows\manage.ps1 createuser boshqaruvchi --full-name "F.I.Sh." --roles manager'
