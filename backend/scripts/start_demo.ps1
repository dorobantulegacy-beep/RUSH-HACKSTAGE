<#
.SYNOPSIS
  Pornește backend-ul RUSH gata de demo (bound pe 0.0.0.0 pentru QR mobil pe Wi-Fi, TASKS G5/G7).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File backend\scripts\start_demo.ps1
  powershell -ExecutionPolicy Bypass -File backend\scripts\start_demo.ps1 -Reset -SeedDemo
  powershell -ExecutionPolicy Bypass -File backend\scripts\start_demo.ps1 -Port 8000 -Reload
#>
param(
  [int]$Port = 8000,
  [switch]$Reset,
  [switch]$SeedDemo,
  [switch]$Reload,
  [ValidateSet("", "dry_run", "gemini")][string]$AiMode = "",
  [ValidateSet("", "720p", "1080p")][string]$Resolution = ""
)
$ErrorActionPreference = "Stop"

$backendDir = Split-Path -Parent $PSScriptRoot

# Reîmprospătează PATH din Registry (ca ffmpeg/ffprobe/python instalate recent să fie găsite imediat)
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$machPath = [Environment]::GetEnvironmentVariable("Path", "Machine")
if ($userPath -or $machPath) { $env:Path = "$userPath;$machPath;$env:Path" }

function Find-Python {
  $cmd = Get-Command python -ErrorAction SilentlyContinue
  if ($cmd -and $cmd.Source -notmatch "WindowsApps\\python\.exe$") { return $cmd.Source }
  $found = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python31*\python.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($found) { return $found.FullName }
  throw "Python 3 nu a fost găsit."
}

function Test-PortListening([int]$TargetPort) {
  $client = New-Object System.Net.Sockets.TcpClient
  try {
    $iar = $client.BeginConnect("127.0.0.1", $TargetPort, $null, $null)
    if ($iar.AsyncWaitHandle.WaitOne(250, $false)) {
      $client.EndConnect($iar)
      return $true
    }
    return $false
  } catch {
    return $false
  } finally {
    $client.Close()
  }
}

$py = Find-Python
$env:PYTHONUTF8 = "1"
if ($AiMode) { $env:RUSH_AI_MODE = $AiMode }
if ($Resolution) { $env:RUSH_REEL_RESOLUTION = $Resolution }

if (Test-PortListening $Port) {
  throw "Portul $Port este deja ocupat pe 127.0.0.1. Oprește serverul existent înainte de start_demo.ps1."
}

if ($Reset) {
  Write-Host "==> Reset complet DB + storage + seed inițial..." -ForegroundColor Yellow
  Push-Location $backendDir
  try {
    & $py -m db.reset
    if ($LASTEXITCODE -ne 0) { throw "db.reset a eșuat." }
  } finally {
    Pop-Location
  }
}

Write-Host "==> Preflight mediu & LAN IP:" -ForegroundColor Cyan
& $py (Join-Path $PSScriptRoot "check_env.py") --port $Port
if ($LASTEXITCODE -ne 0) { throw "Verificarea de mediu a raportat dependențe obligatorii lipsă." }

if ($SeedDemo) {
  Write-Host "`n==> Pornesc temporar pentru demo seed For You + Chat..." -ForegroundColor Yellow
  $tmpSrv = Start-Process -FilePath $py -ArgumentList "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "$Port" -WorkingDirectory $backendDir -PassThru -WindowStyle Hidden
  try {
    $ready = $false
    for ($i = 0; $i -lt 40; $i++) {
      if ($tmpSrv.HasExited) { throw "Serverul temporar s-a oprit neașteptat (exit $($tmpSrv.ExitCode))." }
      try {
        $h = Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 1
        if ($h.db -eq "ok") { $ready = $true; break }
      } catch {
        Start-Sleep -Milliseconds 250
      }
    }
    if (-not $ready) { throw "Serverul temporar nu a pornit la timp." }
    & $py (Join-Path $PSScriptRoot "seed_demo_feed_chat.py") --base "http://127.0.0.1:$Port"
    if ($LASTEXITCODE -ne 0) { throw "seed_demo_feed_chat.py a eșuat." }
  } finally {
    Stop-Process -Id $tmpSrv.Id -Force -ErrorAction SilentlyContinue
    # Așteaptă eliberarea reală a portului (până la 5s) ca să evităm WinError 10048
    for ($w = 0; $w -lt 20; $w++) {
      if (-not (Test-PortListening $Port)) { break }
      Start-Sleep -Milliseconds 250
    }
  }
}

$uvicornArgs = @("-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "$Port")
if ($Reload) { $uvicornArgs += "--reload" }

Write-Host "`n==> Pornesc RUSH API pe http://0.0.0.0:$Port (accesibil și din LAN/QR)..." -ForegroundColor Green
Push-Location $backendDir
try {
  & $py @uvicornArgs
} finally {
  Pop-Location
}
