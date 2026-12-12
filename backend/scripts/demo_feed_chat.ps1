<#
.SYNOPSIS
  Demo / smoke pentru rutele For You + Chat (13–19). Rulează pe un server pornit.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File backend\scripts\demo_feed_chat.ps1
  powershell -ExecutionPolicy Bypass -File backend\scripts\demo_feed_chat.ps1 -Base http://192.168.1.50:8000 -Festival untold
#>
param(
  [string]$Base = "http://localhost:8000",
  [string]$Festival = "beach-please"
)
$ErrorActionPreference = "Stop"
$utf8 = [System.Text.Encoding]::UTF8

function Call($Method, $Path, $Body = $null) {
  $req = @{ Method = $Method; Uri = "$Base$Path"; ContentType = "application/json; charset=utf-8" }
  if ($Body) { $req.Body = $utf8.GetBytes(($Body | ConvertTo-Json -Depth 5)) }
  $r = Invoke-RestMethod @req
  Write-Host "OK  $Method $Path" -ForegroundColor Green
  return $r
}

# Moment de test (ruta 6) — verificare I8 (uploading -> 409; ready -> 201)
$moment = Call POST "/api/moments" @{ festival_id = $Festival; artist_name = "Demo Artist"; stage_name = "Mainstage" }
$mid = $moment.moment_id

$i8Code = 0
try {
  $i8Body = $utf8.GetBytes((@{ moment_id = $mid; format = "reel"; media_url = "/storage/rendered/$mid/reel_final.mp4" } | ConvertTo-Json))
  Invoke-RestMethod -Method POST -Uri "$Base/api/feed" -ContentType "application/json; charset=utf-8" -Body $i8Body | Out-Null
} catch {
  if ($_.Exception.Response) { $i8Code = [int]$_.Exception.Response.StatusCode }
}
if ($i8Code -ne 409) { throw "I8: așteptam 409 pe moment uploading, primit $i8Code" }
Write-Host "OK  POST /api/feed [uploading -> 409 I8]" -ForegroundColor Green

# 13. feed + clasament (pentru publicare completă din moment ready, rulează demo_h6_e2e.py sau seed_demo_feed_chat.py)
$feed = Call GET "/api/feed?festival_id=$Festival&sort=fastest&limit=5"
if ($feed.posts.Count -gt 0) {
  $postId = $feed.posts[0].post_id
  # 15. like
  Call POST "/api/feed/$postId/like" | Out-Null
  # 16. comentariu
  Call POST "/api/feed/$postId/comments" @{ author = "Omul 1"; festival_tag = $Festival; text = "Superb!" } | Out-Null
}
Write-Host ("   posts={0} leaderboard={1}" -f $feed.posts.Count, $feed.leaderboard.Count)

# 17. canale
$ch = (Call GET "/api/chat/channels?scope=festival&festival_id=$Festival").channels
Call GET "/api/chat/channels?scope=inter" | Out-Null
$cid = $ch[0].channel_id
# 19. mesaje
$m1 = (Call POST "/api/chat/channels/$cid/messages" @{ author = "Omul 3"; role_or_festival = "Backend"; accent_color = "#00E5FF"; text = "Salut din demo 👋" }).message
$m2 = (Call POST "/api/chat/channels/$cid/messages" @{ author = "Omul 3"; role_or_festival = "Backend"; accent_color = "#0AF"; text = "Check polling incremental" }).message
# 18. mesaje (full + after_id)
$msgs = (Call GET "/api/chat/channels/$cid/messages?limit=5").messages
$delta = (Call GET "/api/chat/channels/$cid/messages?after_id=$($m1.message_id)").messages
Write-Host ("   ultimul mesaj: {0} (delta after_id={1}, expected={2})" -f $msgs[-1].text, $delta.Count, $m2.message_id)

Write-Host "`nToate rutele 13–19 au răspuns." -ForegroundColor Cyan
