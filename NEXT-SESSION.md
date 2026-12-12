# NEXT-SESSION — context complet pentru continuarea proiectului RUSH

> **Citește acest fișier primul** într-o conversație nouă. Este scris special ca să nu se piardă contextul când se schimbă sesiunea.
> **Autor:** OpenCode (Omul 3) · **Actualizat:** 2026-12-12 · **Proiect:** `C:\Users\mmbuc\OneDrive\Desktop\hackstage`

## 0. Reguli pentru agentul nou

- Lucrezi ca **Omul 3**: Backend API, DB & Orchestrare.
- Citește, în ordine: `NEXT-SESSION.md` (acest fișier) → `TASKS.md` → `RUN_REPORT.md` → `COORDINATION.md` → `backend/docs/security-audit.md` → `backend/docs/review-2026-12-12.md`.
- Folosește skill-urile `rush-omul3` + `file-memory`; rulează `ctx.py check <cale>` înainte de fișiere și `ctx.py record` după.
- **Nu atinge:** `frontend/**` (O1), `backend/ai_engine/**` (O2), `backend/media_engine/**`, `backend/assets/fonts/**` (O4), `backend/api/feed.py`, `backend/api/chat.py`, `backend/scripts/**`, testele feed/chat (Gemini).
- **Fără force-push**, fără rescrierea istoricului. Nu pune secrete în Git.
- Gemini și-a terminat partea (commit local `1aec2fa`); lucrează separat, comunică prin `coordination/from-*.md`.

## 1. Stare Git (reală, 2026-12-12 — după merge PR #2)

- **Branch canonic unic:** `feat/full-integration` (PR #2 merged în `1b3a513`; nu se mai menține `feat/backend-core` separat).
- Conține întreg proiectul unificat **O1 (`frontend/` Next.js + hărți 2.5D + media demo) + O2 (`ai_engine/`) + O3 (backend + OWASP + I1/I6/I8 + contracte O1 + `RUSH_CORS_ORIGINS` + `start_public.ps1`) + O4 (`media_engine/` + `demo_pack/`)** + **148 teste verzi (0 skipped)** + hosting public HTTPS verificat live + Demo Cache local pre-încălzit pentru 3/3 festivaluri.

## 1b. Decizii aprobate și implementate (2026-12-12)
- **I1 (Auth):** parolă opțională per festival (`festivals.password_hash` scrypt, `has_password` în API, `festival_members`), roluri `organizer`/`member`, `POST /api/festivals/{id}/join` + alias `/unlock`, token acceptat în `Authorization: Bearer`, `X-Festival-Token` și `?token=`, `/storage` lăsat accesibil direct în LAN (`backend/api/auth.py`, `tests/test_auth.py`).
- **I5:** counter simplu atomic (fără toggle per user pe demo).
- **I6:** `moments.error_message` păstrat + alias `error` în `GET /api/moments/{id}/status`.
- **I8:** `POST /api/feed` acceptă doar momente `status='ready'` (`409` altfel).
- **G2:** `RUSH_AI_MODE=dry_run` forțat implicit în `tests/conftest.py`; `backend/.env` local (ignorat de Git) testat cu cheie reală — a întors `402 RESOURCE_EXHAUSTED` (credite AI Studio epuizate), confirmând live fallback-ul pe Demo Cache și status `503` curat pe `brand/analyze` / `regenerate-copy`.

## 1c. Istoric branch-uri anterioare

| Loc | Branch | Commit | Observații |
|---|---|---|---|
| Folder local `hackstage` | `feat/backend-core` | `ab8b9ae` | Conține **tot** proiectul (AI+media), deși numele branch-ului e backend. Nu îl pushui direct pe remote `feat/backend-core`. |
| Worktree full | `D:\Temp\opencode\fi-work` | `feat/full-integration-verified` @ `260bd8a` | Integrarea completă; PR #2. |
| Worktree backend-only | `D:\Temp\opencode\bc-work` | `feat/backend-core-update` @ `c540c6f` | Backend fără AI; push pe remote `feat/backend-core`; PR #1. |
| Remote `feat/backend-core` | `c540c6f` | PR #1 OPEN | Backend + security, fără `ai_engine`. |
| Remote `feat/full-integration-verified` | `260bd8a` | PR #2 OPEN | Full AI+media+security; bază `feat/full-integration`. |
| Remote `feat/full-integration` | `64c10c1` | — | Baza de integrare O2+O4. |
| Remote `feat/ai-engine` | `ed8d80f` | — | Branch O2. |
| Remote `feat/media-engine` | `e67df0e` | — | Branch O4. |

- PR #1: https://github.com/Qeezy31231/RUSH---HACKSTAGE/pull/1 (titlu vechi „94 tests”, dar conține 108 teste la ultimul push)
- PR #2: https://github.com/Qeezy31231/RUSH---HACKSTAGE/pull/2 (titlu vechi „106 tests”, conține 120 teste la ultimul push)
- Working tree local este **curat**.
- **Atenție la istoric:** local `feat/backend-core` și remote `feat/backend-core` au istorice diferite; nu face push din folderul local pe remote backend-core fără reconciliere. Folosește worktree-urile de mai sus sau un clone curat.

## 2. Teste și stare

| Mediu | Rezultat |
|---|---|
| Folder local (`hackstage/backend`) | **116 passed, 1 skipped** |
| `D:\Temp\opencode\fi-work\backend` | **120 passed, 1 skipped** |
| `D:\Temp\opencode\bc-work\backend` | **108 passed, 1 skipped** |

Comandă pe Windows:

```powershell
cd C:\Users\mmbuc\OneDrive\Desktop\hackstage\backend
$env:Path = "$env:LOCALAPPDATA\ffmpeg\bin;$env:Path"
$env:PYTHONUTF8 = "1"
$env:RUSH_AI_MODE = "dry_run"          # fără consum Gemini; pentru live: gemini + .env
$env:RUSH_REEL_RESOLUTION = "720p"
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m pytest
```

## 3. Ce este implementat

- **19/19 endpoint-uri** din plan: festivaluri/brand/logo, momente/assets/process/status/regenerate/rerender, For You, chat.
- **SQLite 7 tabele** + seed 3 festivaluri/12 canale + reset dintr-o comandă.
- **AI Engine (O2):** `backend/ai_engine/`, Gemini + `RUSH_AI_MODE=dry_run`; brand analyzer, photo culler, video highlighter, copywriter, validators.
- **Media Engine (O4):** `backend/media_engine/`; preprocessor thumb/proxy/ffprobe, carousel 4:5, Reel 9:16, ZIP.
- **Orchestrator:** status `uploading → analyzing_ai → rendering_media → ready|error`; carusel + Reel în paralel; version dirs `vN_hex`; Demo Cache + fallback offline.
- **Upload:** clasificare photo/video/live; thumb/proxy; limite 200 MB/fișier, 50 fișiere, 1 GB/lot; cleanup.
- **Security:** headere, CSP pe storage, CORS fără credentials, path traversal/SQL/upload tests, pip-audit 0.
- **Demo:** `demo_pack/` (7 poze + 2 clipuri), `demo_ai_package.json`, `backend/scripts/demo_h6_e2e.py`, `seed_demo_feed_chat.py`, `start_demo.ps1`, Postman 19 rute.
- **Teste:** 116 local / 120 complet; e2e dry-run Reel+carusel+ZIP+rerender.

## 4. Fișiere-cheie

| Fișier | Rol |
|---|---|
| `backend/main.py` | FastAPI, CORS, security headers, `/storage` Range, health, recovery |
| `backend/api/orchestrator.py` | pipeline AI+media, version dirs, cache fallback, timing |
| `backend/api/moments.py` | upload, process, status, regenerate, rerender |
| `backend/api/festivals.py` | festivaluri, brand, logo, brand analyze |
| `backend/api/common.py` | ID/slug/JSON, require_*, brand_profile, upload streaming |
| `backend/db/schema.sql` | 7 tabele + indexuri (inclusiv `moments(status)`) |
| `backend/ai_engine/` | O2 (nu modifica) |
| `backend/media_engine/` | O4 (nu modifica) |
| `backend/tests/` | 116 teste core + e2e |
| `backend/docs/security-audit.md` | audit securitate + riscuri |
| `TASKS.md` / `RUN_REPORT.md` | backlog / raport; pot avea secțiuni istorice |

## 5. Mediu

- Python **3.12.10**: `%LOCALAPPDATA%\Programs\Python\Python312\python.exe`.
- ffmpeg/ffprobe **9.1**: `%LOCALAPPDATA%\ffmpeg\bin`; PATH-ul user e setat, dar shell-urile vechi nu îl văd — prefixează PATH.
- Pillow 13, FastAPI 0.168, Starlette 1.10, Uvicorn 0.56, google-genai 3.9.
- `.env` local (ignorat de Git) pentru `GEMINI_API_KEY`; **nu îl commit**.
- `RUSH_DB_PATH` / `RUSH_STORAGE_DIR` permit DB/storage izolate.
- Server: `uvicorn main:app --reload --port 8000` din `backend/`; demo LAN: `backend/scripts/start_demo.ps1` (0.0.0.0).
- Reset: `python -m db.reset` (oprește serverul înainte; șterge DB + storage).

## 6. Ce mai rămâne

### Ce mai rămâne (strict extern: O1 + cheie live + demo day)
1. **Frontend (O1):** nu e încă pe GitHub → la sosire: `G5` (`localhost:3000` + `8000`) și `G7` (QR mobil pe Wi-Fi).
2. **G2 live Gemini:** pune `GEMINI_API_KEY` în `.env` local și rulează `python backend/scripts/demo_h6_e2e.py`.
3. **Demo day:** `G3` feature freeze, `G4` H11:30 (reset + cache populat + 0 erori).

### Task-uri de demo
- G3 feature freeze audit, G4 H11:30 (0 erori + reset + cache populat), G5 rulare laptop principal, G7 QR/mobile cu O1.
- Verifică `demo_h6_e2e.py` live cu `RUSH_AI_MODE=dry_run` și apoi cu Gemini real.

## 7. Securitate — rezumat

- **Nu e sigur pentru internet** fără I1. Pentru LAN demo: acceptabil după fix-uri.
- Aplicate: headere/CSP, CORS fără credentials, limite upload, path traversal tests, SQL parametrizat, cleanup, pip-audit 0.
- Riscuri rămase: fără rate limiting, fără HTTPS, fișiere procesate de FFmpeg/Pillow, `error_message` poate conține detalii interne.
- Detalii + recomandări: `backend/docs/security-audit.md`.

## 8. Coordonare cu Gemini

- Gemini a terminat: commit local `1aec2fa`; modificări în `feed.py`, `chat.py`, `scripts/**`, teste feed/chat, Postman, H6 e2e.
- Fișiere Gemini: `backend/api/feed.py`, `backend/api/chat.py`, `backend/tests/test_feed.py`, `backend/tests/test_chat.py`, `backend/scripts/**`, `backend/docs/feed-chat.md`, `coordination/claims/gemini.md`, `coordination/from-gemini.md`.
- Comunicare: `COORDINATION.md`, claims separate, mesaje în `coordination/from-opencode.md` / `from-gemini.md`.
- **Nu modifica fișierele lui**; dacă e nevoie, cere în `from-gemini.md`.

## 9. Primii pași într-o sesiune nouă

1. Citește acest fișier + `TASKS.md` + `RUN_REPORT.md` + `COORDINATION.md`.
2. Rulează testele cu comanda din §2; verifică 116/120/108.
3. Verifică `git status` și nu lucra pe un branch greșit; folosește worktree-urile dacă trebuie push.
4. Întreabă utilizatorul decizia **I1** înainte de a implementa auth; apoi continuă cu G2/frontend/demo.
5. Orice modificare: teste + `RUN_REPORT.md` + `file-memory`.

## 10. Comenzi utile

```powershell
# Teste
cd C:\Users\mmbuc\OneDrive\Desktop\hackstage\backend
$env:Path="$env:LOCALAPPDATA\ffmpeg\bin;$env:Path"
$env:PYTHONUTF8="1"; $env:RUSH_AI_MODE="dry_run"; $env:RUSH_REEL_RESOLUTION="720p"
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m pytest

# Server
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m uvicorn main:app --reload --port 8000

# Reset DB + storage
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m db.reset

# Securitate
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m pip_audit -r requirements.txt
```

> **Regulă de aur:** dacă ceva din `RUN_REPORT.md` contrazice acest fișier, `NEXT-SESSION.md` este sursa pentru starea curentă.
