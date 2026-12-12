# RUSH — TASKS.md · Omul 3 (Backend API, DB & Orchestrare)

> **Proiect:** HACKSTAGE / RUSH · **Actualizat:** 2026-12-12
> **Context curent / handoff:** vezi `NEXT-SESSION.md` pentru starea reală a branch-urilor, testelor și următorii pași.
> **Sursă de adevăr:** `.agents/skills/rush-omul3/references/plan-rush.md` (§1–§8 + Partea B)
> **Zonă permisă:** `backend/main.py`, `backend/paths.py`, `backend/db/**`, `backend/api/**`, `backend/storage/**`, `backend/tests/**`, `backend/README.md`, `TASKS.md`, `RUN_REPORT.md`
> **Interzis:** `frontend/**` (Omul 1), `backend/ai_engine/**` (Omul 2), `backend/media_engine/**` + `backend/assets/fonts/**` (Omul 4).
> **Memorie:** înainte de orice fișier rulează `ctx.py check <cale>`; după citire/modificare rulează `ctx.py record`. După fiecare task actualizează `RUN_REPORT.md`.
> **Coordonare paralelă:** cu Gemini, prin `COORDINATION.md` + `coordination/claims/*.md`. Nu modifica fișiere revendicate de celălalt agent.
> **Progres 2026-12-12:** **148 teste automate verzi (0 skipped)**; branch canonic `feat/full-integration` unificat cu ultimul push O1 (`291d270`, hărți 2.5D + media demo) + O2 + O3 + O4; `RUSH_CORS_ORIGINS` (origini HTTPS explicite) + launcher public HTTPS `backend/scripts/start_public.ps1` verificat live. Vezi `RUN_REPORT.md`.
> **Ambii agenți sunt Omul 3:** OpenCode = endpoint-uri 1–12 + DB/orchestrator; Gemini = 13–19 (feed/chat) + tooling demo. Detalii în `COORDINATION.md`.
> **Legendă:** `[x]` gata · `[ ]` de făcut · `[!]` blocat pe O2/O4/decizie de la utilizator

---

## 0. Reguli de lucru autonome

1. Lucrez **doar** în zona Omului 3. Dacă un task cere altă zonă, îl notez ca blocat și trec mai departe.
2. **Git:** lucrăm pe branch-uri, fără force-push și fără rescrierea istoricului. Păstrez strict structura de foldere și contractele din plan.
3. După fiecare task: rulez testele relevante, actualizez `RUN_REPORT.md`, înregistrez fișierele în `file-memory`.
4. Nu schimb căile, câmpurile JSON sau codurile de status din contract fără confirmarea utilizatorului.
5. Nu adaug endpoint-uri în afara celor 19 fără confirmare (excepție: `/api/health`, intern, deja existent).
6. Nu inventez semnături pentru funcțiile O2/O4. Le citesc din codul real când apare folderul.
7. La blocaj: scriu motivul în `RUN_REPORT.md`, marchez task-ul `[!]` și continui cu următorul task neblocat.
8. **Mod continuu:** nu mă opresc după un task; merg până termin tot ce e neblocat (P0 → P1 → P2), apoi faza de revizie (§5) în buclă. Stop doar când o revizie completă nu mai găsește nimic, la expirare, sau când utilizatorul oprește.

### Definition of Done global (Omul 3)
- [x] Toate cele 19 endpoint-uri (+ `/join` & `/unlock` aprobate la I1) respectă Contractul API și apar corect în `/docs`.
- [x] Cele 7 tabele + `festival_members` (I1) + seed + `python -m db.reset` funcționează dintr-o comandă.
- [x] Izolarea multi-tenant e aplicată pe server oriunde există `festival_id` (+ token/roluri I1 pe festivaluri cu parolă).
- [x] Upload-ul clasifică poză/video/live și apelează corect hook-urile O4.
- [x] Orchestratorul rulează ramurile în paralel, salvează ambele pachete JSON și `processing_time_sec`.
- [x] Demo Cache servește ultimul pachet reușit când AI/internetul pică.
- [x] Testele automate trec (148 passed, 0 skipped: smoke, contract Frontend O1, auth/RBAC/Login UI, securitate OWASP, multi-tenant, erori, Range, CORS, reset).
- [x] `RUN_REPORT.md` este la zi și nu există erori în consolă/server pe fluxurile demo.

---

## 1. Contractul API — matricea celor 19 endpoint-uri

| # | Endpoint | Status | Observații |
|---|---|---|---|
| 1 | `GET /api/festivals` | `[x]` | listă + `posts_count`, `assets_count` |
| 2 | `POST /api/festivals` | `[x]` | creează și cele 3 canale private; `password` opțional → `auth` organizer (I1) |
| 3 | `PUT /api/festivals/{id}/brand` | `[x]` | update parțial Brand DNA (+ `password` opțional; cere `organizer` dacă festivalul are parolă) |
| 4 | `POST /api/festivals/{id}/logo` | `[x]` | PNG/SVG/JPG/WEBP, max 5 MB (cere `organizer` dacă festivalul are parolă) |
| 5 | `POST /api/festivals/{id}/brand/analyze` | `[x]` | integrat cu ai_engine.brand_analyzer; 2–5 imagini (cere `organizer` dacă are parolă) |
| 5b | `POST /api/festivals/{id}/join` & `/unlock` | `[x]` | aprobat I1: verificare parolă + emitere token (`organizer`/`member`) |
| 6 | `POST /api/moments` | `[x]` | `festival_id`, `artist_name`, `stage_name` |
| 7 | `POST /api/moments/{id}/assets` | `[x]` | multi-fișier, clasificare, thumb/proxy dacă există O4 |
| 8 | `DELETE /api/moments/{id}/assets/{file_id}` | `[x]` | șterge DB + original + thumb + proxy |
| 9 | `POST /api/moments/{id}/process` | `[x]` | AI + media end-to-end (dry-run/Gemini) |
| 10 | `GET /api/moments/{id}/status` | `[x]` | status + pachete + assets + `error_message` & alias `error` (I6) |
| 11 | `POST /api/moments/{id}/regenerate-copy` | `[x]` | integrat cu ai_engine.copywriter |
| 12 | `POST /api/moments/{id}/rerender-carousel` | `[x]` | render_carousel + ZIP, selected_photo_ids |
| 13 | `GET /api/feed` | `[x]` | filtre `festival_id`, `format`; sort `recent/fastest/liked` |
| 14 | `POST /api/feed` | `[x]` | publicare doar din moment `ready` (I8 → 409 altfel); preia `turnaround_sec` |
| 15 | `POST /api/feed/{post_id}/like` | `[x]` | increment atomic persistent (I5 confirmat simplu pentru demo) |
| 16 | `POST /api/feed/{post_id}/comments` | `[x]` | comentariu persistent |
| 17 | `GET /api/chat/channels` | `[x]` | `scope=festival&festival_id=...` sau `scope=inter` |
| 18 | `GET /api/chat/channels/{id}/messages` | `[x]` | polling 3s din frontend; ordonate cronologic |
| 19 | `POST /api/chat/channels/{id}/messages` | `[x]` | mesaj cu rol/accent/attachment |

---

## 2. Backlog complet

### A. Fundație, SQLite & seed — P0

- [x] **A1.** Schema celor 7 tabele + indexuri (`backend/db/schema.sql`).
  - Acceptare: `python -m db.reset` recreează tot; FK cascade funcțional.
- [x] **A2.** Conexiune SQLite cu FK, WAL, `busy_timeout`, `check_same_thread=False`.
  - Acceptare: upload async + background task nu mai dau `database is locked`.
- [x] **A3.** Seed 3 festivaluri demo (BEACH, PLEASE!, UNTOLD, ROBOTIKA FEST) cu Brand DNA.
- [x] **A4.** Seed canale: 3 private/festival + 3 inter-festivaluri.
- [x] **A5.** Reset complet dintr-o comandă (`python -m db.reset`).
- [x] **A6.** Test automat pentru seed idempotent (rulat de 2 ori → tot 3 festivaluri, 12 canale).
- [x] **A7.** Test automat pentru constrângeri: `status` invalid respins, FK cascade la ștergere moment.
- [x] **A8.** `/api/health` să verifice și DB (`SELECT 1`), nu doar procesul.
- [x] **A9.** Documentează în `backend/README.md` schema și comenzile de reset/seed.

### B. Contract API & consistență — P0

- [x] **B1.** Toate cele 19 rute înregistrate și vizibile în `/docs`.
- [x] **B2.** OpenAPI complet: summary, descriere, exemple de request/response pentru fiecare rută.
- [x] **B3.** Format unitar de eroare `{ "detail": "..." }` + teste pentru 404/409/413/415/422/503.
- [x] **B4.** Verificare că toate rutele întorc codurile corecte (201 la creare, 202 la process, 409 la conflict).
- [x] **B5.** Contract tests: schema răspunsului pentru fiecare endpoint (chei obligatorii, tipuri).
- [x] **B6.** Test `POST /api/feed` cu moment inexistent → 404; format invalid → 422.
- [x] **B7.** Test `POST /api/moments` cu festival inexistent → 404.
- [x] **B8.** Test upload tip neacceptat → 415; fișier peste limită → 413.
- [x] **B9.** Confirmat cu utilizatorul (I6): păstrăm `moments.error_message` și expunem aliasul `error` în `GET /api/moments/{id}/status`.

### C. Multi-tenant & acces — P0/P1

- [x] **C1.** Toate interogările pe liste/filtre folosesc `festival_id` (`festivals`, `assets`, `feed`, `chat`).
- [x] **C2.** Audit query-by-query: niciun acces la moment/asset/feed/chat fără verificarea festivalului.
- [x] **C3.** Feed publică doar momente din festivalul corect (derivat din moment, nu din body).
- [x] **C4.** Protecție path traversal la ștergerea fișierelor (deja implementată) + test automat.
- [x] **C5.** Decis & implementat (I1): `/storage/...` rămâne accesibil direct în LAN pentru `<img>`/`<video>`/Range 206/ZIP (fără header obligatoriu, opțional `?token=...`).
- [x] **C6.** Verificare acces canale private de chat implementată (I1): `require_festival_access` pe `scope=festival`; `scope=inter` rămâne public.
- [x] **C7.** Decis (I5): pentru demo păstrăm increment atomic global pe `likes` (fără toggle per user).

### D. Upload & hook-uri Omul 4 — P0

- [x] **D1.** Auto-clasificare: poză / video / livestream (după extensie, content-type și nume).
- [x] **D2.** Upload multi-fișier cu salvare streaming în `storage/raw/{festival_id}/{moment_id}/`.
- [x] **D3.** Limită 200 MB/fișier + cleanup la eroare.
- [x] **D4.** Hook-uri `make_photo_thumb`, `make_video_proxy`, `get_video_metadata` apelate dacă modulul există.
- [x] **D5.** Ștergere asset curăță original + thumb + proxy.
- [x] **D6.** Normalizare metadate video după ce O4 confirmă cheile reale (`duration_sec`, `width`, `height`).
- [x] **D7.** Test cu `media_engine` mock: thumb/proxy/metadata se salvează corect în `assets`.
- [x] **D8.** Test că upload-ul continuă și fără `media_engine` (doar originalul).
- [x] **D9.** Confirmă contractul de URL: `GET /storage/raw/...`, `/thumbs/...`, `/proxies/...`.

### E. Orchestrator, contracte JSON & Demo Cache — P0/P1

- [x] **E1.** Status lifecycle: `uploading → analyzing_ai → rendering_media → ready | error`.
- [x] **E2.** Commit explicit înainte de background task (fix lock SQLite).
- [x] **E3.** `ai_package_json` + `rendered_package_json` salvate și servite pe `/status`.
- [x] **E4.** `processing_time_sec` salvat la final; `error_message` la eșec.
- [x] **E5.** AI + media end-to-end (dry-run/Gemini); `asyncio.gather` carusel + Reel + ZIP.
- [x] **E6.** Adapter O2/O4: `media_adapter` folose?te func?iile reale din media_engine; O2 se adaug? c?nd apare.
- [x] **E7.** Test de contract cu module O2/O4 mock: pachete JSON valide, status `ready`, timp salvat.
- [x] **E8.** Demo Cache: copiază `reel`, caruselele și ZIP-ul în `storage/cache/{festival_id}/{moment_id}/` după succes.
- [x] **E9.** Fallback offline: dacă AI/internetul pică, servește ultimul pachet din cache.
- [x] **E10.** `regenerate-copy` integrat cu `ai_engine.copywriter.regenerate_copy`.
- [x] **E11.** `rerender-carousel` integrat: `render_carousel` versionat + `export_zip`; body `selected_photo_ids`/`crop_overrides`.
- [ ] **E12.** Măsoară și optimizează până la ținta 20–35s per moment.
- [x] **E13.** Test procesare dublă → 409; test recovery la restart pentru momente blocate pe `analyzing_ai`/`rendering_media`.
- [x] **E14.** Validatoare O2 integrate (4?6 poze, EDL 15?20s).
- [x] **E15.** Documentează în README fluxul orchestrator și contractele JSON.

### F. For You & Chat — P0

- [x] **F1.** Feed cu filtre și sortare (`recent`, `fastest`, `liked`).
- [x] **F2.** Publicare postare din moment + `turnaround_sec`.
- [x] **F3.** Like persistent (increment atomic).
- [x] **F4.** Comentarii persistente + `comments_count`.
- [x] **F5.** Canale chat pe scope festival/inter, mesaje ordonate.
- [x] **F6.** Seed canale inter: `#toate-festivalurile`, `#provocări-for-you`, `#echipamente-c2c`.
- [x] **F7.** Test feed: filtre, sortare, like, comentariu, 404 pe post inexistent.
- [x] **F8.** Test chat: scope lipsă → 422, canal inexistent → 404, mesaj gol → 422.
- [x] **F9.** Acces privat la canale (`scope=festival`) implementat după decizia I1 (`Authorization: Bearer`, `X-Festival-Token`, `?token=`).

### G. Demo day & checkpoints — P0/P1

- [x] **G1.** H3 (partea backend): `/docs` răspunde, 7 tabele, CRUD festivaluri/brand, seed.
- [!] **G2.** H6 flow complet dry-run trecut; **real Gemini API key/credits** ?nc? netestat.
- [ ] **G3.** H9 feature freeze: audit „zero funcții noi după freeze”, listă de fișiere înghețate.
- [x] **G4.** H11:30: 0 erori consolă/server, reset DB într-o comandă, Demo Cache populat (3/3 festivaluri: `beach-please`, `untold`, `robotika`) + backup full-storage salvat.
- [x] **G5.** Rulare pe laptopul principal: `localhost:3000` (Next.js O1) + `localhost:8000` (FastAPI O3), CORS LAN (`http://172.20.10.4:3000`) + `/api/lan-ip` verificate live.
- [x] **G6.** Mediu: Python 3.12, Pillow 13, ffmpeg 9.1, ffprobe ? (PATH user; terminal nou).
- [ ] **G7.** Test QR/mobile upload pe telefon în același Wi-Fi (ruta `/mobile-upload/beach-please` + GPS/creator metadata + `unlocked: true` verificate live pe `:3000`/`:8000`; rămâne doar scanarea fizică de pe telefon pe Wi-Fi-ul sălii).
- [x] **G8.** Backup înainte de demo: `rush.db` + `storage/cache/`.
- [x] **G9.** Colecție curl/Postman cu toate cele 19 rute pentru demo și debug.
- [x] **G10.** Logs curate, fără traceback-uri pe fluxurile demo.

### H. Teste & calitate — P0/P2

- [x] **H1.** Smoke test automat (script/pytest) pentru toate rutele fericite.
- [x] **H2.** Teste multi-tenant: festival A nu vede materiale/feed/chat de la festival B.
- [x] **H3.** Test clasificare upload (poză, video, live, tip invalid).
- [x] **H4.** Test Range pe `/storage` → 206 + `Content-Range`.
- [x] **H5.** Test CORS preflight pentru `localhost:3000` și un IP LAN.
- [x] **H6.** Test reset: DB + storage curățate, seed recreat.
- [x] **H7.** Teste erori: 404, 409, 413, 415, 422, 503.
- [x] **H8.** Test regresie lock SQLite: process + status + feed în paralel.
- [x] **H9.** `compileall` / lint pe backend, zero erori.
- [x] **H10.** `requirements.txt` cu versiuni minime testate; notă pentru venv.
- [x] **H11.** README final: pornire, seed/reset, structură, stare integrări.
- [x] **H12.** Logging consistent pe upload/orchestrator/erori (fără date sensibile).

### I. Blocaje & decizii care necesită utilizatorul — `[!]`

- [x] **I1. Comunități private cu parolă + roluri (Partea B) — aprobat & implementat.**
  - Parolă opțională per festival (`festivals.password_hash`, festivalurile fără parolă rămân deschise pentru demo), `festival_members(member_id, festival_id, display_name, role IN ('organizer','member'), token_hash, created_at)`.
  - Rute `POST /api/festivals/{id}/join` + alias `/unlock`; token acceptat prin `Authorization: Bearer <token>`, `X-Festival-Token` și `?token=`; `/storage` rămâne accesibil direct în LAN.
- [x] **I2.** Structura `brand_profile.json` integrată în `ai_engine.schemas.BrandProfileInput`.
- [x] **I3.** Semnături O2 confirmate: `run_ai_pipeline_async`, `analyze_brand_references`, `regenerate_copy`.
- [x] **I4.** Semnături O4 confirmate: `render_carousel`, `render_reel`, `export_zip`.
- [x] **I5. Like per user — decis:** pentru demo păstrăm contor atomic simplu `likes`.
- [x] **I6. Coloana `moments.error_message` — confirmată:** rămâne în DB + expus alias `error` în `GET /api/moments/{id}/status`.
- [x] **I7. Pachetele demo:** `backend/demo_pack/` disponibil și verificat E2E (`demo_h6_e2e.py`, `seed_demo_feed_chat.py`).
- [x] **I8. Publicare doar pentru momente `ready` — confirmat & implementat:** `POST /api/feed` acceptă doar `status == 'ready'` (`409 Conflict` altfel).

---

## 3. Ordinea de execuție recomandată (autonom)

1. **A6–A9, H1–H3, H7–H9** — teste + robustețe pe ce există deja.
2. **B2–B8** — OpenAPI, format erori, contract tests.
3. **C2–C4** — audit multi-tenant + test path traversal.
4. **D6–D9, E13** — upload hooks, recovery, procesare dublă.
5. **E8–E9** — Demo Cache generic (fără O2/O4), testat cu fișiere fake.
6. **G9** — colecție curl/Postman.
7. **I1** — propunere finală de auth, pentru aprobarea utilizatorului.
8. Când apar `ai_engine/` și `media_engine/`: **E5–E12, G2** — integrare reală + H6.

---

## 4. Prompt de autonomie (mod continuu)

> Lucrează CONTINUU, fără să te oprești după un task. Ia următorul task neînceput din `TASKS.md` (ordinea din secțiunea 3), strict în zona Omului 3, fără să modifici `frontend/`, `ai_engine/` sau `media_engine/`. După fiecare task: rulează testele, bifează în `TASKS.md`, actualizează `RUN_REPORT.md`, înregistrează fișierele în `file-memory` — apoi treci imediat la următorul. Task-urile blocate (O2/O4/decizie) le marchezi `[!]` cu motivul și mergi mai departe; nu te opri să întrebi. Când nu mai e nimic neblocat, treci la faza de revizie (secțiunea 5) și repet-o până când o trecere completă nu mai găsește nimic de îmbunătățit.

**Stop conditions:** revizie completă fără îmbunătățiri · expirarea sesiunii/automatizării · utilizatorul oprește.

---

## 5. Faza de revizie & optimizare (buclă după ce backlog-ul e gata)

La fiecare trecere, în ordine:
1. Recitește `plan-rush.md` și compară cu codul: 19 endpoint-uri, 7 tabele, statusuri, contracte JSON, reguli de aur.
2. Rulează toate testele + `compileall`; repară orice eșec.
3. Re-audit multi-tenant query-by-query și securitate (path traversal, limite upload, validări).
4. Optimizare: query-uri (indexuri, N+1), timpi de răspuns, I/O la upload, orchestrator (țintă 20–35s), cod duplicat, simplificare.
5. Verifică dacă au apărut `ai_engine/` sau `media_engine/` → deblochează task-urile `[!]` corespunzătoare.
6. Actualizează README + `RUN_REPORT.md` („Jurnal sesiuni”: ce ai găsit, ce ai optimizat, cu dovezi).
7. Dacă trecerea a schimbat ceva → începe o nouă trecere. Dacă nu → stop și raport final.
