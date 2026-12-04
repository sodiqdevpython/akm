#Requires -RunAsAdministrator
<#
  AKM MONITORING - SINOV ma'lumotlarini tozalash (Windows Server). docs: backend\docs\admin-spec.md, 5-bo'lim.

  O'chiradi: barcha e'lonlar, hisobotlar (nusxalari, tarixi, izohlari, fayl yozuvlari, asoslashlari), bildirishnomalar.
  Qoladi: foydalanuvchilar, tashkilotlar, shakllar, sozlamalar, audit jurnali, diskdagi fayllar.
  Avval zaxira oladi, keyin nimalar o'chishini ko'rsatib TOZALASH deb yozishni so'raydi.

  Ishlatish:  C:\AKM\app\deploy\windows\reset-test-data.ps1
#>
. (Join-Path $PSScriptRoot 'common.ps1')
$cfg = Read-AkmConfig

Write-Step 'Avval zaxira'
& (Join-Path $PSScriptRoot 'backup.ps1')
if ($LASTEXITCODE -ne 0) { throw "Zaxira olinmadi - tozalash to'xtatildi (log: $(Join-Path $LogDir backup.log))" }

Write-Step 'Sinov ma''lumotlarini tozalash'
Set-BackendEnvironment $cfg
Push-Location $BackendDir
try {
  & $VenvPython manage.py reset_test_data --yes-i-have-a-backup
  exit $LASTEXITCODE
} finally {
  Pop-Location
}
