<#
  AKM MONITORING - zaxira nusxa (Windows Server): PostgreSQL (pg_dump -Fc) + yuklangan fayllar (C:\AKM\data\media).
  Task Scheduler (AKM-Backup) har kuni 02:30 da ishga tushiradi; qo'lda ham bo'ladi:  C:\AKM\app\deploy\windows\backup.ps1
  Saqlash: kunlik - 7, haftalik (yakshanba) - 4, oylik (1-sana) - 12. BACKUP_REMOTE berilsa - robocopy bilan nusxa.
#>
. (Join-Path $PSScriptRoot 'common.ps1')
$cfg = Read-AkmConfig
$dir = Get-Cfg $cfg 'BACKUP_DIR' (Join-Path $AkmRoot 'backups')
$log = Join-Path $LogDir 'backup.log'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
function Log([string]$m) { $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m; Write-Host $line; Add-Content -Path $log -Value $line -Encoding UTF8 }

try {
  foreach ($k in 'daily', 'weekly', 'monthly') { New-Item -ItemType Directory -Force -Path (Join-Path $dir $k) | Out-Null }
  $stamp = Get-Date -Format 'yyyyMMdd-HHmm'
  $dbFile = Join-Path $dir "daily\akm-db-$stamp.dump"
  $mediaFile = Join-Path $dir "daily\akm-media-$stamp.zip"
  Log 'zaxira boshlandi'

  Set-PgPassword $cfg
  $pgDump = Get-PgTool $cfg 'pg_dump'
  $pgRestore = Get-PgTool $cfg 'pg_restore'
  Invoke-Native -Exe $pgDump -Arguments @('-h', (Get-Cfg $cfg 'DB_HOST' '127.0.0.1'), '-p', (Get-Cfg $cfg 'DB_PORT' '5432'), '-U', (Get-Cfg $cfg 'DB_USER' 'akm'), '-d', (Get-Cfg $cfg 'DB_NAME' 'akm'), '-Fc', '-f', "$dbFile.part")
  # bo'sh yoki buzuq fayl zaxira hisoblanmaydi
  Invoke-Native -Exe $pgRestore -Arguments @('--list', "$dbFile.part") | Out-Null
  Move-Item -Force "$dbFile.part" $dbFile
  Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue

  $media = Join-Path (Get-Cfg $cfg 'AKM_DATA' (Join-Path $AkmRoot 'data')) 'media'
  if (Get-ChildItem -Path $media -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1) {
    Compress-Archive -Path (Join-Path $media '*') -DestinationPath $mediaFile -Force
  } else {
    Log 'yuklangan fayllar yo''q - fayllar arxivi o''tkazib yuborildi'
    $mediaFile = $null
  }

  $files = @($dbFile); if ($mediaFile) { $files += $mediaFile }
  if ((Get-Date).DayOfWeek -eq 'Sunday') { Copy-Item $files (Join-Path $dir 'weekly') }
  if ((Get-Date).Day -eq 1) { Copy-Item $files (Join-Path $dir 'monthly') }

  foreach ($pair in @(@('daily', 7), @('weekly', 4), @('monthly', 12))) {
    foreach ($kind in 'akm-db-*', 'akm-media-*') {
      Get-ChildItem -Path (Join-Path $dir $pair[0]) -Filter $kind -File | Sort-Object LastWriteTime -Descending |
        Select-Object -Skip $pair[1] | Remove-Item -Force
    }
  }

  $remote = Get-Cfg $cfg 'BACKUP_REMOTE'
  if ($remote) {
    & robocopy.exe $dir $remote /MIR /R:2 /W:5 /NP /NFL /NDL | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy xato (kod $LASTEXITCODE): $remote" }
    Log "boshqa joyga ko'chirildi: $remote"
  }
  Log ('tayyor: baza {0:N1} MB -> {1}' -f ((Get-Item $dbFile).Length / 1MB), $dir)
} catch {
  Log ("XATO: " + $_.Exception.Message)
  exit 1
}
exit 0
