# Security audit — RUSH backend (2026-12-12, audit complet de la 0)

> Scope: `backend/` (FastAPI, SQLite, auth I1, storage, AI/media pipeline, dependențe, Git).
> Verdict: **întărit complet pentru demo în LAN (și gata de reverse-proxy TLS pentru internet)** — autentificare per festival, RBAC server-side, rate-limiting, revocare token-uri, TTL 24h, allowlist strict upload, protecție DoS și 0 vulnerabilități cunoscute în dependențe.

## 1. Autentificare, autorizare & sesiuni (I1 — IMPLEMENTAT)

- **Parole:** `hashlib.scrypt` (`N=16384, r=8, p=1`, salt aleator 16B) + `hmac.compare_digest`; `password_hash` nu este niciodată returnat de API (`has_password: bool`).
- **Token-uri:** `secrets.token_urlsafe(32)` (256-bit entropie), stocat în SQLite exclusiv ca `SHA-256` (`festival_members.token_hash UNIQUE`). Acceptat prin `Authorization: Bearer`, `X-Festival-Token` și `?token=`.
- **Expirare token (TTL):** 24h implicit (`RUSH_TOKEN_TTL_HOURS=24`); token-urile expirate primesc `401` + `WWW-Authenticate: Bearer`.
- **RBAC strict & compatibilitate Login UI:** roluri UI (`Organizator`, `Social Media`, `Fotograf`, `Videograf`) mapate printr-un allowlist strict la rolurile server-side `organizer` și `member`. Auto-escaladarea la `organizer` fără token existent de `organizer` → `403`.
- **Revocare la blocare / rotire parolă:**
  - Setarea primei parole pe un festival deschis (`PUT /brand`) șterge **toate** token-urile pre-lock și emite un token nou de `organizer`.
  - Schimbarea parolei pe un festival deja blocat revocă toate celelalte token-uri ale festivalului (păstrând doar organizer-ul curent).
- **Izolare cross-festival:** token de pe festivalul B folosit pe festivalul A → `403`; chat privat fail-closed (`scope=festival`).
- **Rate-limiting anti brute-force / `scrypt` DoS:** maxim 10 încercări eșuate / 60s per `(client_ip, festival_id)` + maxim 60 cereri `/join`/`/unlock` pe minut per IP → `429 Too Many Requests` + `Retry-After`. Nu are încredere în header-ul spoofabil `X-Forwarded-For`.

## 2. Upload, Storage & Protecție DoS

- **Allowlist strict de extensii (anti Content-Type spoofing):** `upload_assets` respinge `.html`, `.svg`, `.js`, `.exe` etc. cu `415` chiar dacă clientul falsifică `Content-Type: image/png`. Blob-urile fără extensie primesc extensie sigură doar din allowlist MIME (`image/svg+xml` respins).
- **SVG Logo XSS Guard:** `POST /logo` respinge fișiere goale și SVG-uri care conțin `<script>`, `<foreignObject>`, `javascript:` sau handlere `on*=`, în plus față de `CSP: default-src 'none'; sandbox` de pe `/storage/`.
- **Protecție fișiere goale & limite:** respinge fișiere `0 bytes` (`422`); cap 5 MB logo, 200 MB/fișier, 50 fișiere, 1 GB total impus **în timpul streaming-ului** cu cleanup atomic la eroare.
- **Limită JSON DoS:** cererile non-multipart către `/api/` peste `2 MB` primesc `413 Payload Too Large` imediat în middleware.
- **Concurență & SQLite:** `upload_assets` nu ține tranzacția SQLite deschisă pe durata FFmpeg/Pillow; `upload_assets`/`delete_asset` întorc `409` în timpul procesării; `orchestrator.run_moment` limitează pipeline-urile simultane prin `asyncio.Semaphore` (`RUSH_MAX_CONCURRENT_PIPELINES=2`).
- **Storage & Path Traversal:** `StaticFiles(..., follow_symlink=False)` + `.resolve()` cu verificare `storage_root in candidate.parents`; testat contra `../`, `%2e%2e`, `..%2f`, `%252e%252e`, `\`.

## 3. Headere, CORS, Erori & Secrete

- **Headere securitate:** `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cache-Control: no-store` pe `/api/`, `Content-Security-Policy: default-src 'none'; sandbox` pe `/storage/`.
- **CORS:** origini `localhost:3000` + IP-uri LAN valide (octeți `0..255`), `allow_credentials=False`, `allow_methods` explicit (`GET, POST, PUT, DELETE, OPTIONS, HEAD`), `expose_headers` pentru `X-Request-ID`, `Content-Range`, `Accept-Ranges`, `Retry-After`.
- **Sanitizare erori:** `sanitize_error_detail()` redactează pattern-uri de chei API / token-uri Bearer și trunchiază erorile; `/api/health` (503) și handler-ul global `500` nu expun niciodată stack trace-uri sau căi locale.
- **SQL & Subprocess:** 100% interogări parametrizate (singurele interpolări sunt whitelist-uri interne); FFmpeg/FFprobe fără `shell=True` și cu timeout.
- **Dependențe & Git:** `pip check` curat, `pip-audit -r backend/requirements.txt` → **0 vulnerabilități**, `bandit` → **0 High**, `git grep` secret scan → **0 secrete**, `.env` / `backend/.env` / `rush.db` / `storage/` ignorate prin `.gitignore`.

## 4. Note operaționale (demo & producție)

1. Pentru demo în LAN: rulează prin `backend/scripts/start_demo.ps1` (Wi-Fi local, fără port-forward); `/storage` rămâne accesibil direct în LAN pentru `<img>`/`<video>` Range 206 și download ZIP.
2. Dacă se publică pe internet: pune Nginx/Caddy cu TLS (HTTPS) în față, restrânge CORS la domeniul exact și setează `RUSH_TOKEN_TTL_HOURS` conform politicii echipei.
