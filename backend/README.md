# RUSH — backend (Omul 3)

FastAPI + SQLite + storage local. Rulare 100% pe laptop, fără cloud.

## Pornire

Din folderul `backend/`:

```bash
python -m pip install -r requirements.txt
python -m db.seed          # 3 festivaluri demo + canalele de chat
uvicorn main:app --reload --port 8000
```

- API docs: <http://localhost:8000/docs>
- Health (verifică și DB): `GET /api/health`
- Fișiere: `/storage/...` (suport Range pentru seek video)
- CORS: `localhost:3000` + IP-uri LAN (telefoane QR)

Reset complet (DB + storage + seed):

```bash
python -m db.reset
```

## Teste

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Suita folosește o bază și un storage temporar (nu atinge `rush.db` real).

## Variabile de mediu (opțional)

- `RUSH_DB_PATH` — calea către SQLite (implicit `backend/rush.db`)
- `RUSH_STORAGE_DIR` — calea către storage (implicit `backend/storage`)
- `RUSH_AI_MODE` — `gemini` (implicit) sau `dry_run` (fără apel API extern, folosit în teste/demo offline)
- `RUSH_REEL_RESOLUTION` — `1080p` (implicit) sau `720p` (randare rapidă pentru demo)
- `GEMINI_API_KEY` — cheia Google AI Studio (doar în `backend/.env` local, ignorat de Git)

Folosite în teste și utile pentru rulare demo offline sau instanțe izolate.

## Structură

```
backend/
├── main.py            # app FastAPI, CORS LAN, security headers, /storage, /api/health, recovery
├── paths.py           # căi storage + URL public
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── db/
│   ├── schema.sql     # 8 tabele (7 core plan §3 + festival_members I1)
│   ├── connection.py  # WAL, FK, busy_timeout, migrare I1, recovery
│   ├── seed.py
│   └── reset.py
├── api/
│   ├── auth.py        # I1: parolă opțională per festival, scrypt/sha256, Bearer/X-Festival-Token, rate-limit
│   ├── festivals.py   # endpoint-urile 1–5 + /join & /unlock
│   ├── moments.py     # endpoint-urile 6–12 (inclusiv alias `error` I6)
│   ├── feed.py        # endpoint-urile 13–16 (publicare doar momente `ready` I8)
│   ├── chat.py        # endpoint-urile 17–19 (canale private protejate I1)
│   ├── orchestrator.py# pipeline O2+O4 + Demo Cache + fallback offline
│   ├── openapi.py     # documentație /docs completă
│   └── common.py
├── scripts/           # tooling demo (start_demo, demo_h6_e2e, check_env, backup_demo, Postman/curl)
├── tests/             # suită pytest (smoke, auth/RBAC, securitate, multi-tenant, E2E media, cache)
└── storage/           # raw, thumbs, proxies, rendered, exports, cache
```

## Stadiu integrări

- **Integrat complet pe `feat/full-integration`:**
  - DB (8 tabele) + seed + `db.reset`, CRUD festivaluri/brand, logo, autentificare opțională per festival (`I1`: `/join`, `/unlock`, `Authorization: Bearer` / `X-Festival-Token` / `?token=`, roluri `organizer`/`member`), upload multi-fișier cu allowlist strict de extensii & preprocesare O4, status moment (`error` + `error_message`), For You (`I8` ready-only, like atomic `I5`, comentarii), chat privat/inter, health cu DB, recovery la restart, Demo Cache + fallback offline.
  - `POST /api/festivals/{id}/brand/analyze` → integrat cu `ai_engine.brand_analyzer` (Omul 2).
  - `POST /api/moments/{id}/regenerate-copy` → integrat cu `ai_engine.copywriter` (Omul 2).
  - `POST /api/moments/{id}/rerender-carousel` → integrat cu `media_engine.photo_renderer` + `zip_packager` (Omul 4).
  - `POST /api/moments/{id}/process` → orchestrator complet O2 + O4 (`RUSH_AI_MODE=dry_run|gemini`); în caz de eroare AI/internet servește ultimul pachet valid din Demo Cache (`rendered_package.cached = true`).

Contractele JSON (`brand_profile`, `ai_package`, `rendered_package`) respectă plan §5.
Detalii: `backend/docs/pipeline.md`, `backend/docs/multitenant-audit.md`, `backend/docs/auth-proposal.md`, `backend/docs/feed-chat.md`, `backend/docs/api-examples-core.md`.
