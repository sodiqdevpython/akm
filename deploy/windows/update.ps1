#Requires -RunAsAdministrator
<#
  AKM MONITORING - yangilash (Windows Server). Yangi kod C:\AKM\app ga ochilgandan keyin:
    C:\AKM\app\deploy\windows\update.ps1
  Tartib: zaxira -> xizmatlarni to'xtatish -> paketlar -> migratsiya -> static -> shakllar -> frontend build -> ishga tushirish.
  Ma'lumot o'chirilmaydi; migratsiyadan oldin avtomatik zaxira olinadi.
#>
. (Join-Path $PSScriptRoot 'common.ps1')
$cfg = Read-AkmConfig

Write-Step 'Migratsiyadan oldin zaxira'
& (Join-Path $PSScriptRoot 'backup.ps1')
if ($LASTEXITCODE -ne 0) { throw "Zaxira olinmadi - yangilash to'xtatildi (log: $(Join-Path $LogDir backup.log))" }

Stop-AkmServices @('AKM-Frontend', 'AKM-Scheduler', 'AKM-Backend')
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

Write-Step 'Ishga tushirish'
Start-AkmServices
Restart-Service -Name 'AKM-Caddy'
Write-Host (Wait-BackendHealthy)
Get-Service $Services | Format-Table Name, Status -AutoSize
Write-Host "Tayyor: $(Get-Cfg $cfg 'AKM_ORIGIN')" -ForegroundColor Green
