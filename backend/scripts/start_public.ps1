<#
.SYNOPSIS
  Pornește RUSH (FastAPI :8000 + Next.js :3000) expus PUBLIC pe HTTPS prin Cloudflare Quick Tunnels.
  Funcționează de pe orice telefon/laptop din internet (4G/5G/Wi-Fi), cu FFmpeg + Demo Cache active.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File backend\scripts\start_public.ps1
  powershell -ExecutionPolicy Bypass -File backend\scripts\start_public.ps1 -AiMode gemini -Resolution 720p
#>
param(
  [ValidateSet("dry_run", "gemini")]
  [string]$AiMode = "dry_run",
  [ValidateSet("720p", "1080p")]
  [string]$Resolution = "720p",
  [int]$BackendPort = 8000,
  [int]$FrontendPort = 3000
)
$ErrorActionPreference = "Stop"

$backendDir = Split-Path -Parent $PSScriptRoot
$repoRoot = Split-Path -Parent $backendDir
$frontendDir = Join-Path $repoRoot "frontend"

$env:Path = "$env:LOCALAPPDATA\cloudflared;$env:LOCALAPPDATA\NodeJS;C:\Program Files\nodejs;$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\ffmpeg\bin;$env:Path"
$env:PYTHONUTF8 = "1"
$env:RUSH_AI_MODE = $AiMode
$env:RUSH_REEL_RESOLUTION = $Resolution

$cf = Get-Command cloudflared -ErrorAction SilentlyContinue
if (-not $cf) {
  throw "cloudflared nu este instalat. Descarcă-l în $env:LOCALAPPDATA\cloudflared\cloudflared.exe."
}
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
if (-not (Test-Path $py)) { $py = (Get-Command python).Source }

$logDir = Join-Path $env:TEMP "rush_public_host"
New-Item -ItemType Directory -Path $logDir -Force | Out-Null

function Start-CfTunnel([int]$Port, [string]$Name) {
  $errLog = Join-Path $logDir "cf_${Name}_err.log"
  $outLog = Join-Path $logDir "cf_${Name}_out.log"
  Remove-Item $errLog, $outLog -Force -ErrorAction SilentlyContinue
  $proc = Start-Process -FilePath $cf.Source `
    -ArgumentList "tunnel","--no-autoupdate","--url","http://127.0.0.1:$Port" `
    -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru -WindowStyle Hidden
  for ($i = 0; $i -lt 40; $i++) {
    if ($proc.HasExited) { throw "cloudflared ($Name) a ieșit prematur." }
    foreach ($lf in @($errLog, $outLog)) {
      if (Test-Path $lf) {
        $txt = Get-Content $lf -Raw -ErrorAction SilentlyContinue
        if ($txt -match "(https://[a-z0-9-]+\.trycloudflare\.com)") {
          return @{ Process = $proc; Url = $Matches[1] }
        }
      }
    }
    Start-Sleep -Milliseconds 400
  }
  throw "Nu am obținut URL trycloudflare.com pentru $Name."
}

$tApi = Start-CfTunnel -Port $BackendPort -Name "api"
$tApp = Start-CfTunnel -Port $FrontendPort -Name "app"

$env:RUSH_CORS_ORIGINS = $tApp.Url
$env:NEXT_PUBLIC_API_URL = $tApi.Url

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " RUSH PUBLIC HTTPS URLS" -ForegroundColor Cyan
Write-Host " Frontend (App):    $($tApp.Url)" -ForegroundColor Green
Write-Host " Mobile QR Upload:  $($tApp.Url)/mobile-upload/beach-please" -ForegroundColor Green
Write-Host " Backend API Docs:  $($tApi.Url)/docs" -ForegroundColor Yellow
Write-Host " AI Mode:           $AiMode | Resolution: $Resolution" -ForegroundColor Gray
Write-Host "============================================================" -ForegroundColor Cyan

$be = Start-Process -FilePath $py `
  -ArgumentList "-m","uvicorn","main:app","--host","0.0.0.0","--port","$BackendPort","--log-level","info" `
  -WorkingDirectory $backendDir -PassThru -WindowStyle Hidden

Write-Host "Construiesc frontend-ul Next.js în mod producție (NEXT_PUBLIC_API_URL=$($tApi.Url))..." -ForegroundColor Cyan
Push-Location $frontendDir
cmd.exe /c "npx next build"
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "next build a eșuat." }
Pop-Location

$fe = Start-Process -FilePath "cmd.exe" `
  -ArgumentList "/c","npx next start -H 0.0.0.0 -p $FrontendPort" `
  -WorkingDirectory $frontendDir -PassThru -WindowStyle Hidden

Write-Host "Apasă Ctrl+C pentru a opri serverele și tunnel-urile."
try {
  Wait-Process -Id $be.Id
} finally {
  foreach ($p in @($fe, $be, $tApi.Process, $tApp.Process)) {
    if ($p -and -not $p.HasExited) {
      taskkill /PID $p.Id /T /F 2>$null | Out-Null
    }
  }
}
