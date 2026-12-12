<#
.SYNOPSIS
  Smoke complet end-to-end pe un server RUSH pornit (Health + rutele 1–4, 6–8, 10, 13–19 + Range 206 + CORS LAN).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File backend\scripts\demo_full_smoke.ps1
  powershell -ExecutionPolicy Bypass -File backend\scripts\demo_full_smoke.ps1 -Base http://192.168.1.50:8000
#>
param(
  [string]$Base = "http://127.0.0.1:8000",
  [string]$Festival = "beach-please"
)
$ErrorActionPreference = "Stop"
$utf8 = [System.Text.Encoding]::UTF8

function CallJson($Method, $Path, $Body = $null) {
  $req = @{ Method = $Method; Uri = "$Base$Path"; ContentType = "application/json; charset=utf-8" }
  if ($Body) { $req.Body = $utf8.GetBytes(($Body | ConvertTo-Json -Depth 6)) }
  $r = Invoke-RestMethod @req
  Write-Host "OK  $Method $Path" -ForegroundColor Green
  return $r
}

# 00. Health + OpenAPI (19 operații + /api/health)
$h = CallJson GET "/api/health"
if ($h.db -ne "ok") { throw "Health DB nu e ok" }
$oa = CallJson GET "/openapi.json"
$apiPaths = $oa.paths.PSObject.Properties | Where-Object { $_.Name -like "/api/*" }
if ($apiPaths.Count -lt 17) { throw "OpenAPI nu conține toate căile /api/*" }

# 01. List festivals (+ verificare I1 has_password, fără password_hash)
$fests = (CallJson GET "/api/festivals").festivals
if ($fests.Count -lt 3) { throw "Așteptam cel puțin 3 festivaluri seed" }
if ($fests[0].PSObject.Properties.Name -contains "password_hash") { throw "password_hash expus în GET /api/festivals!" }

# 05b/05c. /join & /unlock (I1) pe festival deschis (demo rapid)
$joined = CallJson POST "/api/festivals/$Festival/unlock" @{ display_name = "Smoke Tester" }
if (-not $joined.token) { throw "/unlock nu a emis token" }

# 03. Brand DNA update (păstrează valorile, verifică 200)
CallJson PUT "/api/festivals/$Festival/brand" @{ visual_preset = "Stage Contrast" } | Out-Null

# 06. Create moment
$moment = CallJson POST "/api/moments" @{
  festival_id = $Festival
  artist_name = "Smoke Artist"
  stage_name  = "Mainstage"
}
$mid = $moment.moment_id

# 07. Upload photo valid PNG via curl.exe (Pillow + media_engine.preprocessor generează thumb real fără erori)
$tmpImg = [System.IO.Path]::Combine([System.IO.Path]::GetTempPath(), "rush_smoke_$([Guid]::NewGuid().ToString('N').Substring(0,8)).png")
$validPng = [Convert]::FromBase64String("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
[System.IO.File]::WriteAllBytes($tmpImg, $validPng)
try {
  $upRaw = & curl.exe -sS -X POST "$Base/api/moments/$mid/assets" -F "files=@$tmpImg;type=image/png" -F "source=desktop"
  $up = $upRaw | ConvertFrom-Json
  if (-not $up.assets -or $up.assets.Count -lt 1) { throw "Upload asset a eșuat: $upRaw" }
  $asset = $up.assets[0]
  Write-Host "OK  POST /api/moments/$mid/assets (file_id=$($asset.file_id), thumb=$($asset.thumb_path))" -ForegroundColor Green

  if ($asset.thumb_path) {
    $thumbCode = & curl.exe -sS -o NUL -w "%{http_code}" "$Base$($asset.thumb_path)"
    if ($thumbCode -ne "200") { throw "Thumb $($asset.thumb_path) a întors $thumbCode în loc de 200" }
    Write-Host "OK  GET $($asset.thumb_path) [real media_engine thumb -> 200]" -ForegroundColor Green
  }

  # Range 206 pe /storage
  $rangeCode = & curl.exe -sS -o NUL -w "%{http_code}" -H "Range: bytes=0-3" "$Base$($asset.original_path)"
  if ($rangeCode -ne "206") { throw "Range pe /storage a întors $rangeCode în loc de 206" }
  Write-Host "OK  GET $($asset.original_path) [Range -> 206]" -ForegroundColor Green

  # CORS preflight LAN
  $corsHeaders = (& curl.exe -sS -i -X OPTIONS "$Base/api/festivals" -H "Origin: http://192.168.1.50:3000" -H "Access-Control-Request-Method: GET") -join "`n"
  if ($corsHeaders -notmatch "(?i)access-control-allow-origin:\s*http://192\.168\.1\.50:3000") {
    throw "CORS preflight LAN a eșuat: $corsHeaders"
  }
  Write-Host "OK  OPTIONS /api/festivals [CORS LAN]" -ForegroundColor Green

  # 10. Status moment (+ verificare alias I6 'error')
  $st = CallJson GET "/api/moments/$mid/status"
  if ($st.assets.Count -ne 1) { throw "Status nu conține asset-ul încărcat" }
  if (-not ($st.PSObject.Properties.Name -contains "error")) { throw "Lipsește aliasul I6 'error' din /status" }

  # 08. Delete asset (verifică ștergere original + thumb)
  CallJson DELETE "/api/moments/$mid/assets/$($asset.file_id)" | Out-Null
  if ($asset.thumb_path) {
    $goneCode = & curl.exe -sS -o NUL -w "%{http_code}" "$Base$($asset.thumb_path)"
    if ($goneCode -ne "404") { throw "Thumb nu a fost șters după DELETE asset (HTTP $goneCode)" }
  }
} finally {
  Remove-Item $tmpImg -Force -ErrorAction SilentlyContinue
}

# 14. Verificare I8: moment 'uploading' -> 409 Conflict la POST /api/feed
$i8Code = 0
try {
  $i8Body = $utf8.GetBytes((@{ moment_id = $mid; format = "reel"; media_url = "/storage/rendered/$mid/reel_final.mp4" } | ConvertTo-Json))
  Invoke-RestMethod -Method POST -Uri "$Base/api/feed" -ContentType "application/json; charset=utf-8" -Body $i8Body | Out-Null
} catch {
  if ($_.Exception.Response) { $i8Code = [int]$_.Exception.Response.StatusCode }
}
if ($i8Code -ne 409) { throw "I8: POST /api/feed pe moment uploading a întors $i8Code în loc de 409" }
Write-Host "OK  POST /api/feed (uploading -> 409 I8)" -ForegroundColor Green

# 13. Feed + clasament (verifică și rutele like/comment dacă există deja postări seed)
$feed = CallJson GET "/api/feed?festival_id=$Festival&sort=fastest&limit=10"
if ($feed.posts.Count -gt 0) {
  $postId = $feed.posts[0].post_id
  $liked = CallJson POST "/api/feed/$postId/like"
  if ($liked.likes -lt 1) { throw "Like nu a incrementat" }
  CallJson POST "/api/feed/$postId/comments" @{
    author       = "Smoke Bot"
    festival_tag = $Festival
    text         = "Comentariu smoke OK"
  } | Out-Null
}
Write-Host ("   feed posts={0} leaderboard={1}" -f $feed.posts.Count, $feed.leaderboard.Count)

# 17. Chat channels
$ch = (CallJson GET "/api/chat/channels?scope=festival&festival_id=$Festival").channels
CallJson GET "/api/chat/channels?scope=inter" | Out-Null
$cid = $ch[0].channel_id

# 19. Send 2 messages
$m1 = (CallJson POST "/api/chat/channels/$cid/messages" @{
  author           = "Omul 3"
  role_or_festival = "Backend"
  accent_color     = "#00E5FF"
  text             = "Smoke msg 1"
}).message
$m2 = (CallJson POST "/api/chat/channels/$cid/messages" @{
  author       = "Omul 3"
  accent_color = "#0AF"
  text         = "Smoke msg 2"
}).message

# 18. Incremental polling after_id
$delta = (CallJson GET "/api/chat/channels/$cid/messages?after_id=$($m1.message_id)").messages
if ($delta.Count -lt 1 -or $delta[0].message_id -ne $m2.message_id) {
  throw "Polling incremental after_id nu a întors mesajul 2"
}
Write-Host "   incremental polling OK (delta=$($delta.Count))"

Write-Host "`nTOATE VERIFICĂRILE SMOKE AU TRECUT." -ForegroundColor Cyan
