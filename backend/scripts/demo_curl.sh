#!/usr/bin/env bash
# Colecție curl RUSH (Omul 3) — rulează contra unui server pornit (macOS / Linux / Git Bash).
# Utilizare: BASE=http://127.0.0.1:8000 FESTIVAL=beach-please bash backend/scripts/demo_curl.sh
set -euo pipefail

BASE="${BASE:-http://127.0.0.1:8000}"
FESTIVAL="${FESTIVAL:-beach-please}"

TMP_IMG=$(mktemp "${TMPDIR:-/tmp}/rush_curl_XXXXXX.png")
trap 'rm -f "$TMP_IMG"' EXIT
printf '%s' 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=' | base64 -d > "$TMP_IMG"

json_field() {
  # Extrage un câmp string simplu din JSON (tolerant la spații după ':')
  echo "$1" | sed -n "s/.*\"$2\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p" | head -n 1
}

echo "=== 00. Health ==="
curl -fsS "$BASE/api/health"; echo

echo "=== 01. GET /api/festivals ==="
curl -fsS "$BASE/api/festivals" | head -c 300; echo

echo "=== 03. PUT /api/festivals/$FESTIVAL/brand ==="
curl -fsS -X PUT "$BASE/api/festivals/$FESTIVAL/brand" \
  -H "Content-Type: application/json" \
  -d '{"visual_preset":"Stage Contrast"}' | head -c 250; echo

echo "=== 05c. POST /api/festivals/$FESTIVAL/unlock (I1 auth) ==="
curl -fsS -X POST "$BASE/api/festivals/$FESTIVAL/unlock" \
  -H "Content-Type: application/json" \
  -d '{"display_name":"Curl Demo"}' | head -c 250; echo

echo "=== 06. POST /api/moments ==="
MOMENT_JSON=$(curl -fsS -X POST "$BASE/api/moments" \
  -H "Content-Type: application/json" \
  -d "{\"festival_id\":\"$FESTIVAL\",\"artist_name\":\"Demo Artist\",\"stage_name\":\"Mainstage\"}")
echo "$MOMENT_JSON"
MOMENT_ID=$(json_field "$MOMENT_JSON" "moment_id")

echo "=== 07. POST /api/moments/$MOMENT_ID/assets ==="
UP_JSON=$(curl -fsS -X POST "$BASE/api/moments/$MOMENT_ID/assets" \
  -F "files=@$TMP_IMG;type=image/png" \
  -F "source=desktop")
echo "$UP_JSON" | head -c 300; echo
FILE_ID=$(json_field "$UP_JSON" "file_id")
ORIG_PATH=$(json_field "$UP_JSON" "original_path")

echo "=== Range 206 pe /storage ==="
RANGE_CODE=$(curl -sS -o /dev/null -w "%{http_code}" -H "Range: bytes=0-3" "$BASE$ORIG_PATH")
echo "HTTP $RANGE_CODE (expected 206)"

echo "=== CORS preflight LAN ==="
curl -sS -i -X OPTIONS "$BASE/api/festivals" \
  -H "Origin: http://192.168.1.50:3000" \
  -H "Access-Control-Request-Method: GET" | grep -i "access-control-allow-origin"

echo "=== 10. GET /api/moments/$MOMENT_ID/status ==="
curl -fsS "$BASE/api/moments/$MOMENT_ID/status" | head -c 250; echo

echo "=== 08. DELETE /api/moments/$MOMENT_ID/assets/$FILE_ID ==="
curl -fsS -X DELETE "$BASE/api/moments/$MOMENT_ID/assets/$FILE_ID"; echo

echo "=== 14. POST /api/feed (I8 guard pe moment uploading -> 409) ==="
FEED_CODE=$(curl -sS -o /dev/null -w "%{http_code}" -X POST "$BASE/api/feed" \
  -H "Content-Type: application/json" \
  -d "{\"moment_id\":\"$MOMENT_ID\",\"format\":\"reel\",\"media_url\":\"/storage/rendered/$MOMENT_ID/reel_final.mp4\",\"headline\":\"Demo RUSH\",\"caption\":\"Gata in 26.5s\",\"hashtags\":[\"#RUSH\"],\"turnaround_sec\":26.5}")
echo "HTTP $FEED_CODE (expected 409 — I8: doar momente ready pot fi publicate; vezi demo_h6_e2e.py)"

echo "=== 13. GET /api/feed (fastest) ==="
FEED_JSON=$(curl -fsS "$BASE/api/feed?festival_id=$FESTIVAL&sort=fastest&limit=5")
echo "$FEED_JSON" | head -c 350; echo
POST_ID=$(json_field "$FEED_JSON" "post_id")

if [ -n "$POST_ID" ]; then
  echo "=== 15. POST /api/feed/$POST_ID/like ==="
  curl -fsS -X POST "$BASE/api/feed/$POST_ID/like"; echo

  echo "=== 16. POST /api/feed/$POST_ID/comments ==="
  curl -fsS -X POST "$BASE/api/feed/$POST_ID/comments" \
    -H "Content-Type: application/json" \
    -d '{"author":"Omul 1","festival_tag":"BEACH, PLEASE!","text":"Superb!"}'; echo
else
  echo "=== 15-16. (nicio postare seeded inca; ruleaza seed_demo_feed_chat.py sau demo_h6_e2e.py) ==="
fi

echo "=== 17. GET /api/chat/channels (festival + inter) ==="
curl -fsS "$BASE/api/chat/channels?scope=festival&festival_id=$FESTIVAL" | head -c 300; echo
curl -fsS "$BASE/api/chat/channels?scope=inter" | head -c 300; echo

CH_ID="ch_${FESTIVAL}_general"
echo "=== 19. POST /api/chat/channels/$CH_ID/messages ==="
MSG_JSON=$(curl -fsS -X POST "$BASE/api/chat/channels/$CH_ID/messages" \
  -H "Content-Type: application/json" \
  -d '{"author":"Omul 3","role_or_festival":"Backend","accent_color":"#00E5FF","text":"Salut din curl!"}')
echo "$MSG_JSON"
MSG_ID=$(json_field "$MSG_JSON" "message_id")

echo "=== 18. GET /api/chat/channels/$CH_ID/messages (full + after_id) ==="
curl -fsS "$BASE/api/chat/channels/$CH_ID/messages?limit=5" | head -c 300; echo
curl -fsS "$BASE/api/chat/channels/$CH_ID/messages?after_id=$MSG_ID"; echo

echo "=== Note: rutele 05, 09, 11, 12 sunt integrate cu O2 (ai_engine) + O4 (media_engine), iar /join + /unlock implementeaza I1; vezi rush-full-api.postman_collection.json si demo_h6_e2e.py ==="
echo "Done."
