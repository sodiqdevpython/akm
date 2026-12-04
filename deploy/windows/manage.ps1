<#
  AKM MONITORING - Django boshqaruv buyruqlari (Windows Server). Misollar:
    C:\AKM\app\deploy\windows\manage.ps1 createuser boshqaruvchi --full-name "F.I.Sh." --roles manager
    C:\AKM\app\deploy\windows\manage.ps1 createuser kosonsoy --full-name "F.I.Sh." --roles akm --org d-nm-01
    C:\AKM\app\deploy\windows\manage.ps1 seed_organizations --file C:\AKM\real-organizations.json
#>
. (Join-Path $PSScriptRoot 'common.ps1')
$cfg = Read-AkmConfig
Set-BackendEnvironment $cfg
Push-Location $BackendDir
try {
  & $VenvPython manage.py @args
  exit $LASTEXITCODE
} finally {
  Pop-Location
}
