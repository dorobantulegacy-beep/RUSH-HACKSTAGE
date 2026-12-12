# Auth per festival — implementat (I1, Partea B)

> Status: **IMPLEMENTAT** pe `feat/full-integration` (`backend/api/auth.py`, `backend/db/schema.sql`, `backend/tests/test_auth.py`).

## Reguli implementate

1. **Parolă opțională per festival** (`festivals.password_hash`, hash `scrypt` cu salt aleator, niciodată expus în API; API expune `has_password: bool`).
   - Festivalurile fără parolă (inclusiv cele 3 seed demo) rămân accesibile direct pentru demo rapid.
   - Parola se poate seta la `POST /api/festivals` (creatorul primește automat `auth.token` cu rol `organizer`) sau ulterior prin `PUT /api/festivals/{id}/brand`.
2. **Rute auth adăugate (+2 peste cele 19):**
   - `POST /api/festivals/{festival_id}/join`
   - `POST /api/festivals/{festival_id}/unlock` (alias identic, compatibil frontend)
   - Body (compatibil direct cu ecranul de Login RUSH):
     - `password` (opțional pe festivalurile demo deschise, obligatoriu pe festivalurile cu parolă)
     - `display_name` sau `email` sau `name` (ex: `"tudor@rush.live"`)
     - `role`: acceptă `organizer`/`Organizator`, `member`, `Social Media`, `Fotograf`, `Videograf` (mapate strict la rol intern `organizer` sau `member`).
   - Răspuns: `{ "member_id", "festival_id", "display_name", "role", "team_role", "token", "has_password" }`.
   - **Protecții active:** TTL 24h (`RUSH_TOKEN_TTL_HOURS`), rate-limit brute-force (`429` + `Retry-After` după 10 eșecuri/60s), anti-flood (60/min/IP), revocare automată a token-urilor vechi la setarea/rotirea parolei.
3. **Transport token (toate 3 acceptate):**
   - `Authorization: Bearer <token>`
   - `X-Festival-Token: <token>`
   - `?token=<token>` (opțional)
4. **Roluri (`organizer` / `member`):**
   - **`organizer`:** `PUT /brand`, `POST /logo`, `POST /brand/analyze`, plus acordarea rolului `organizer` unui alt membru.
   - **`member` (și `organizer`):** `POST /moments`, upload/delete assets, `/process`, `/status`, `/regenerate-copy`, `/rerender-carousel`, `POST /api/feed`, chat privat (`scope=festival`).
   - Auto-elevarea la `organizer` fără un token de `organizer` existent este respinsă cu `403`.
   - Tokenurile sunt izolate strict per `festival_id` (cross-festival → `403`; lipsă/invalid → `401`).
5. **Resurse publice (fără token):**
   - `GET /api/health`, `GET /api/festivals` (fără `password_hash`), `GET /api/feed`, like/comment, chat comun (`scope=inter`).
   - **`/storage/...`:** lăsat accesibil direct în LAN (fără header obligatoriu, ca `<img>`, `<video>` cu Range `206` și download ZIP din browser să funcționeze fără `401`; acceptă și `?token=...` opțional).
