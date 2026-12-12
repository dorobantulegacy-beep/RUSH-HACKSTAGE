# For You + Chat — contract API (rutele 13–19)

> Owner: Gemini (Omul 3) · Cod: `backend/api/feed.py`, `backend/api/chat.py` · Teste: `tests/test_feed.py`, `tests/test_chat.py`
> Sursă: plan §4. Erori în format unitar `{ "detail": ... }` (422 include și `errors`). Toate timestamp-urile `created_at` sunt UTC `YYYY-MM-DD HH:MM:SS`.

## Reguli comune
- Textele obligatorii (`author`, `text`, `media_url`, `moment_id`) sunt **trim-uite**; doar spații → `422`.
- Câmpurile opționale goale / doar spații (`cover_url`, `headline`, `caption`, `festival_tag`, `role_or_festival`, `accent_color`, `attachment_label`) → `null`.
- URL-urile (`media_url`, `cover_url`) acceptă doar căi relative `/...` (fără `//...`, fără `..`, fără `\`) sau `http://` / `https://` cu host valid (protecție XSS `javascript:`/`data:` și path traversal).
- Caracterele de control (`\x00`, `\x7f`) sunt respinse; câmpurile single-line (`author`, `headline`, `festival_tag`, `role_or_festival`, `attachment_label`, `hashtags`) resping și linii noi (`\n`/`\r`), în timp ce `caption` și `text` permit texte multi-linie.
- Unicode complet (diacritice, emoji) e păstrat.
- Ordinea folosește `rowid` (ordinea reală de inserare, stabilă și la mai multe scrieri în aceeași secundă).

---

## 13. `GET /api/feed`
Query:
- `festival_id?` (whitespace-only e ignorat)
- `format?` (`reel` | `carousel`)
- `sort` (`recent` implicit | `fastest` | `liked`)
- `limit` (1–500, implicit `100`)
- `offset` (≥ 0, implicit `0`)

Note:
- `fastest`: `turnaround_sec` crescător; postările fără timp măsurat (`null`) apar **la final**.
- `comments`: lista completă a comentariilor postării (cronologic), încărcată într-un singur query batch (fără N+1) + `comments_count`.
- `leaderboard`: clasament pe festivaluri cu aceleași filtre, incluzând `festival_color` și `festival_logo`:
  - la `sort=fastest`: ordonat după viteză (`best_turnaround_sec` crescător, `null` la final, apoi `total_likes` desc);
  - la `sort=recent`/`liked`: ordonat după aprecieri (`total_likes` desc, apoi `best_turnaround_sec` crescător).

```json
{
  "posts": [{
    "post_id": "post_ab12cd34ef",
    "festival_id": "untold",
    "festival_name": "UNTOLD",
    "festival_color": "#7C3AED",
    "festival_logo": null,
    "moment_id": "moment_...",
    "artist_name": "Subcarpați",
    "stage_name": "Mainstage",
    "format": "reel",
    "media_url": "/storage/rendered/.../reel_final.mp4",
    "cover_url": null,
    "headline": "MAINSTAGE ON FIRE",
    "caption": "Gata în 27s",
    "hashtags_json": "[\"#UNTOLD\"]",
    "hashtags": ["#UNTOLD"],
    "turnaround_sec": 27.4,
    "likes": 12,
    "comments_count": 1,
    "comments": [{
      "comment_id": "comment_...",
      "post_id": "post_ab12cd34ef",
      "author": "Omul 1",
      "festival_tag": "UNTOLD",
      "text": "Superb!",
      "created_at": "2026-12-12 10:31:10"
    }],
    "created_at": "2026-12-12 10:31:02"
  }],
  "leaderboard": [{
    "festival_id": "untold",
    "festival_name": "UNTOLD",
    "festival_color": "#7C3AED",
    "festival_logo": null,
    "posts_count": 4,
    "total_likes": 31,
    "best_turnaround_sec": 21.0,
    "avg_turnaround_sec": 27.13
  }]
}
```
Erori: `422` format/sort/limit/offset invalid. `festival_id` inexistent → `{"posts": [], "leaderboard": []}`.

## 14. `POST /api/feed` → `201`
```json
{
  "moment_id": "moment_...",
  "format": "reel",
  "media_url": "/storage/rendered/moment_.../reel_final.mp4",
  "cover_url": null,
  "headline": "≤300",
  "caption": "≤5000",
  "hashtags": ["#RUSH", "#UNTOLD"],
  "turnaround_sec": 27.4
}
```
- **I8 (`status='ready'`)**: acceptă **doar momente cu `status='ready'`** (`409 Conflict` pentru `uploading`, `analyzing_ai`, `rendering_media`, `error`).
- **I1 (Auth)**: pe festivaluri cu parolă (`has_password: true`), necesită token valid de `member`/`organizer` al festivalului (`Authorization: Bearer` sau `X-Festival-Token`).
- `festival_id` e **derivat din moment** (orice `festival_id` trimis în body e ignorat — multi-tenant).
- `turnaround_sec` lipsă → preia `moments.processing_time_sec`. Interval valid `0..86400`.
- `hashtags`: max 30, fiecare ≤ 100 caractere; `null` se normalizează la `[]`; elementele goale și duplicatele (case-insensitive) sunt eliminate.
- Răspuns: `{ "post": { ...aceeași structură ca la #13, comments: [], comments_count: 0 } }`.
Erori: `401`/`403` auth · `404` moment inexistent · `409` moment non-`ready` · `422` validare (inclusiv URL nesigur).

## 15. `POST /api/feed/{post_id}/like` → `200`
`{ "post_id": "...", "likes": 13 }` — increment **atomic** (`UPDATE ... RETURNING`, sigur la cereri concurente). `404` dacă postarea nu există.
> Planul menționează „toggle”; fără identitate de membru rămâne increment global (decizie I5 în `TASKS.md`).

## 16. `POST /api/feed/{post_id}/comments` → `201`
Body: `{ "author": "≤120", "festival_tag": "≤120 | null", "text": "≤2000" }`
Răspuns: `{ "comment": { "comment_id", "post_id", "author", "festival_tag", "text", "created_at" } }`.
Erori: `404` postare inexistentă · `422` validare.

---

## 17. `GET /api/chat/channels`
- `?scope=festival&festival_id=beach-please` → cele 3 canale private (`#general`, `#foto-video`, `#aprobare-live`).
- `?scope=inter` → `#toate-festivalurile`, `#provocări-for-you`, `#echipamente-c2c`.

```json
{
  "channels": [{
    "channel_id": "ch_beach-please_general",
    "scope": "festival",
    "festival_id": "beach-please",
    "name": "#general",
    "topic": "Coordonare generală festival",
    "messages_count": 5,
    "last_message_at": "2026-12-12 10:35:00"
  }]
}
```
Erori: `422` scope invalid sau `festival_id` lipsă / doar spații la `scope=festival`.

## 18. `GET /api/chat/channels/{channel_id}/messages`
Query:
- `limit` (1–1000, implicit `200`)
- `after_id?` — **polling incremental la 3s**: returnează doar mesajele mai noi decât `message_id` dat (din același canal). Dacă `after_id` nu mai există în canal (ex. după `db.reset`), revine automat la ultimele `limit` mesaje.

```json
{
  "channel_id": "ch_beach-please_general",
  "messages": [{
    "message_id": "msg_...",
    "channel_id": "ch_beach-please_general",
    "author": "Omul 3",
    "role_or_festival": "Backend",
    "accent_color": "#00E5FF",
    "text": "Salut!",
    "attachment_label": null,
    "created_at": "2026-12-12 10:35:00"
  }]
}
```
Erori: `404` canal inexistent · `422` limit invalid.

## 19. `POST /api/chat/channels/{channel_id}/messages` → `201`
```json
{
  "author": "≤120",
  "role_or_festival": "≤120 | null",
  "accent_color": "#0AF | #00E5FF | null",
  "text": "≤2000",
  "attachment_label": "≤200 | null"
}
```
- `accent_color` gol / doar spații se normalizează la `null`; valori non-hex → `422`.
- Răspuns: `{ "message": { ... } }`.
Erori: `404` canal inexistent · `422` validare.

---

## Decizii închise (aprobate de utilizator)
- **I1 — Auth opțional per festival:** festivalurile fără parolă rămân publice (demo rapid); pe festivaluri cu parolă (`has_password: true`), canalele private (`scope=festival`), mesajele lor și `POST /api/feed` cer token valid (`Authorization: Bearer`, `X-Festival-Token` sau `?token=`) obținut din `POST /api/festivals/{id}/join` (sau alias `/unlock`). Camerele comune (`scope=inter`) și feed-ul public rămân deschise.
- **I5 — Like per user:** păstrăm counter atomic simplu pentru demo.
- **I8 — Publicare doar `ready`:** activat — `POST /api/feed` întoarce `409` pentru momente care nu sunt `ready`.
