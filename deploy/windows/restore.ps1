#Requires -RunAsAdministrator
<#
  AKM MONITORING - zaxiradan tiklash (Windows Server).

    restore.ps1 -Test  C:\AKM\backups\daily\akm-db-<sana>.dump
        XAVFSIZ: vaqtinchalik bazaga (akm_restore_test_...) tiklaydi, yozuvlar sonini ko'rsatadi va uni o'chiradi.
        Oyiga bir marta bajaring - sinalmagan zaxira zaxira emas.

    restore.ps1 -Apply C:\AKM\backups\daily\akm-db-<sana>.dump [C:\AKM\backups\daily\akm-media-<sana>.zip]
        ISHLAYOTGAN bazani shu nusxa bilan ALMASHTIRADI (oldin joriy holat zaxiralanadi, TIKLASH deb tasdiqlanadi).
#>
param(
  [switch]$Test,
  [switch]$Apply,
  [Parameter(Mandatory = $true, Position = 0)][string]$Dump,
  [Parameter(Position = 1)][string]$Media
)
. (Join-Path $PSScriptRoot 'common.ps1')
$cfg = Read-AkmConfig
if (-not (Test-Path $Dump)) { throw "Fayl topilmadi: $Dump" }
if ($Test -eq $Apply) { throw '-Test yoki -Apply dan bittasini bering' }

$psql = Get-PgTool $cfg 'psql'
$pgRestore = Get-PgTool $cfg 'pg_restore'
$conn = @('-h', (Get-Cfg $cfg 'DB_HOST' '127.0.0.1'), '-p', (Get-Cfg $cfg 'DB_PORT' '5432'), '-U', (Get-Cfg $cfg 'DB_USER' 'akm'))
$countSql = @"
select 'tashkilotlar', count(*)::text from organizations_organization
union all select 'hisobotlar', count(*)::text from submissions_submission
union all select 'e''lonlar', count(*)::text from campaigns_campaign
union all select 'foydalanuvchilar', count(*)::text from core_user
union all select 'oxirgi audit', max(created_at)::text from audit_log;
"@
Set-PgPassword $cfg

if ($Test) {
  $tmp = 'akm_restore_test_' + (Get-Date -Format 'yyyyMMddHHmmss')
  Invoke-Native -Exe $psql -Arguments ($conn + @('-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-c', "create database $tmp")) | Out-Null
  try {
    Invoke-Native -Exe $pgRestore -Arguments ($conn + @('-d', $tmp, '--no-owner', '--no-privileges', $Dump))
    Write-Host 'Sinov tiklash muvaffaqiyatli. Nusxadagi ma''lumot:' -ForegroundColor Green
    Invoke-Native -Exe $psql -Arguments ($conn + @('-d', $tmp, '-At', '-F', ' | ', '-c', $countSql))
  } finally {
    # faqat shu skript yaratgan vaqtinchalik sinov bazasi
    & $psql @conn -d postgres -c "drop database if exists $tmp" | Out-Null
  }
  exit 0
}

$db = Get-Cfg $cfg 'DB_NAME' 'akm'
Write-Host "DIQQAT: ishlayotgan baza ($db) shu nusxa bilan almashtiriladi: $Dump" -ForegroundColor Yellow
$answer = Read-Host 'Davom etish uchun TIKLASH deb yozing'
if ($answer -ne 'TIKLASH') { Write-Host 'Bekor qilindi'; exit 1 }
Write-Host 'Avval joriy holatning zaxirasi olinadi'
& (Join-Path $PSScriptRoot 'backup.ps1')
if ($LASTEXITCODE -ne 0) { throw "Joriy holat zaxiralanmadi - tiklash to'xtatildi (log: $(Join-Path $LogDir backup.log))" }
Set-PgPassword $cfg
Stop-AkmServices @('AKM-Frontend', 'AKM-Scheduler', 'AKM-Backend')
Invoke-Native -Exe $pgRestore -Arguments ($conn + @('-d', $db, '--clean', '--if-exists', '--no-owner', $Dump))
if ($Media) {
  if (-not (Test-Path $Media)) { throw "Fayllar arxivi topilmadi: $Media" }
  $mediaDir = Join-Path (Get-Cfg $cfg 'AKM_DATA' (Join-Path $AkmRoot 'data')) 'media'
  Expand-Archive -Path $Media -DestinationPath $mediaDir -Force
}
Start-AkmServices @('AKM-Backend', 'AKM-Scheduler', 'AKM-Frontend')
Write-Host 'Tiklandi. Bazadagi ma''lumot:' -ForegroundColor Green
Invoke-Native -Exe $psql -Arguments ($conn + @('-d', $db, '-At', '-F', ' | ', '-c', $countSql))
