<#
.SYNOPSIS
  Backup & restore sigur înainte de demo pentru rush.db + storage (TASKS G8).
  Folosește SQLite online backup API (sigur chiar și cu WAL / server pornit).
  Implicit salvează întregul storage (raw/thumbs/proxies/rendered/exports/cache) ca linkurile din DB
  să rămână 100% valide după -Restore; folosește -CacheOnly dacă vrei doar storage/cache.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File backend\scripts\backup_demo.ps1
  powershell -ExecutionPolicy Bypass -File backend\scripts\backup_demo.ps1 -CacheOnly
  powershell -ExecutionPolicy Bypass -File backend\scripts\backup_demo.ps1 -Restore backend\backups\demo-20261212-103000
#>
param(
  [string]$OutDir = "",
  [string]$Restore = "",
  [switch]$CacheOnly
)
$ErrorActionPreference = "Stop"

$backendDir = Split-Path -Parent $PSScriptRoot
$dbPath = if ($env:RUSH_DB_PATH) { $env:RUSH_DB_PATH } else { Join-Path $backendDir "rush.db" }
$storageDir = if ($env:RUSH_STORAGE_DIR) { $env:RUSH_STORAGE_DIR } else { Join-Path $backendDir "storage" }
$cacheDir = Join-Path $storageDir "cache"

function Find-Python {
  $cmd = Get-Command python -ErrorAction SilentlyContinue
  if ($cmd -and $cmd.Source -notmatch "WindowsApps\\python\.exe$") { return $cmd.Source }
  $found = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python31*\python.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($found) { return $found.FullName }
  throw "Python 3 nu a fost găsit."
}

$py = Find-Python

if ($Restore) {
  $srcDir = (Resolve-Path $Restore).Path
  $srcDb = Join-Path $srcDir "rush.db"
  if (-not (Test-Path $srcDb)) { throw "Lipsește $srcDb în folderul de backup." }

  # Curăță WAL/SHM vechi (oprește serverul înainte de restore!).
  Remove-Item "$dbPath-wal", "$dbPath-shm" -Force -ErrorAction SilentlyContinue
  Copy-Item -Force $srcDb $dbPath

  $srcStorage = Join-Path $srcDir "storage"
  $srcCache = Join-Path $srcDir "cache"
  if (Test-Path $srcStorage) {
    Remove-Item -Recurse -Force $storageDir -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force $storageDir | Out-Null
    Copy-Item -Recurse -Force "$srcStorage\*" $storageDir -ErrorAction SilentlyContinue
  } else {
    Remove-Item -Recurse -Force $cacheDir -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force $cacheDir | Out-Null
    if (Test-Path $srcCache) {
      Copy-Item -Recurse -Force "$srcCache\*" $cacheDir -ErrorAction SilentlyContinue
    }
  }
  Write-Host "OK: Restore complet din $srcDir" -ForegroundColor Green
  exit 0
}

if (-not (Test-Path $dbPath)) { throw "Lipsește $dbPath — rulează întâi 'python -m db.reset' din backend/." }

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$target = if ($OutDir) { $OutDir } else { Join-Path $backendDir "backups\demo-$stamp" }
New-Item -ItemType Directory -Force $target | Out-Null
$targetDb = Join-Path $target "rush.db"

# Online backup SQLite (safe cu WAL activ)
& $py -c "import sqlite3, sys; src=sqlite3.connect(sys.argv[1]); dst=sqlite3.connect(sys.argv[2]); src.backup(dst); dst.close(); src.close()" $dbPath $targetDb
if ($LASTEXITCODE -ne 0) { throw "SQLite online backup a eșuat." }

if ($CacheOnly) {
  if (Test-Path $cacheDir) {
    $targetCache = Join-Path $target "cache"
    New-Item -ItemType Directory -Force $targetCache | Out-Null
    Copy-Item -Recurse -Force "$cacheDir\*" $targetCache -ErrorAction SilentlyContinue
  }
} elseif (Test-Path $storageDir) {
  $targetStorage = Join-Path $target "storage"
  New-Item -ItemType Directory -Force $targetStorage | Out-Null
  Copy-Item -Recurse -Force "$storageDir\*" $targetStorage -ErrorAction SilentlyContinue
}

$sizeKb = [Math]::Round((Get-Item $targetDb).Length / 1KB, 1)
Write-Host "OK: Backup salvat în $target (rush.db: ${sizeKb} KB, mode=$(if($CacheOnly){'cache-only'}else{'full-storage'}))" -ForegroundColor Green
