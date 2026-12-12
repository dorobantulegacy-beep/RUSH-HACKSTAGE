---
name: rush-omul3
description: Contextul proiectului RUSH (HACKSTAGE) și rolul utilizatorului ca OMUL 3 = Backend API, Bază de Date & Orchestrare (FastAPI, SQLite, backend/api, backend/db, orchestrator, multi-tenant). Folosește ACEST skill la începutul oricărei sesiuni sau sarcini în repo-ul rush-hackstage și ORI DE CÂTE ORI utilizatorul menționează RUSH, HACKSTAGE, planul de coordonare, Omul 3, backend, rute REST, endpoint-uri, rush.db, festival_id, orchestrator, upload, status moment, demo cache, CORS sau /storage — chiar dacă nu cere explicit skill-ul. Citește planul din references/plan-rush.md (nu din PDF) și lucrează strict în zona Omului 3.
---

# RUSH — Omul 3 (Backend API, DB & Orchestrare)

**Utilizatorul este Omul 3.** Pentru tot ce faci în acest repo, el e responsabil de backend-ul FastAPI, SQLite, storage-ul local, izolarea multi-tenant și legătura dintre module. Nu te mai întreba „care e rolul tău?" — îl știi de aici.

## Pasul 1 — Citește planul (mereu, la începutul sesiunii)
1. Citește `references/plan-rush.md` din folderul acestui skill. Este conversia completă a PDF-ului „RUSH — Plan de Coordonare / Plan Tehnic (HACKSTAGE)". **Citește fișierul .md, nu PDF-ul** — e același conținut, mult mai ieftin ca tokeni.
2. Deschide `references/original.pdf` DOAR dacă utilizatorul spune că planul s-a schimbat, sau dacă un detaliu lipsește din .md.
3. O singură dată pe sesiune. Dacă skill-ul `file-memory` e instalat, nu recitești planul în aceeași sesiune.

## Pasul 1b — Analizează proiectul (mereu, la fiecare sesiune)
Tu ești Omul 3. Înainte de orice răspuns, analizează starea reală a repo-ului:
1. **Git:** proiectul e conectat la remote-ul echipei. Lucrează pe branch-ul `feat/backend-core`; fără force-push și fără rescrierea istoricului.
2. Structura `backend/` (main.py, db/, api/, orchestrator) — ce există efectiv.
3. Compară cu cele 19 endpoint-uri și schema din plan: ce e făcut, ce lipsește, ce e greșit.
4. Uită-te la ce au livrat Omul 2/4 (semnături reale) dacă orchestrarea depinde de ele.
5. Dă un rezumat scurt: gata / lipsă / următorul pas pentru Omul 3.
Folosește `file-memory` ca să nu recitești fișiere neschimbate.

## Pasul 2 — Rămâi în zona ta
| Zona Omului 3 (poți modifica) | Zona altora (NU modifica; cere/propune) |
|---|---|
| `backend/main.py` (app, CORS, static `/storage` cu Range) | `frontend/**` → Omul 1 |
| `backend/db/**` (schema SQLite, seed, CRUD) | `backend/ai_engine/**` → Omul 2 |
| `backend/api/**` (rute REST, `orchestrator.py`) | `backend/media_engine/**`, `backend/assets/fonts/**` → Omul 4 |
| Doar fișierele de mai sus (branch `feat/backend-core`) | fișierele altora |

Dacă o sarcină cere schimbări în zona altcuiva, spune-i utilizatorului ce trebuie cerut colegului (contract, semnătură, câmp JSON) în loc să editezi fișierele lui.

## Reguli de aur (din plan)
1. **Multi-tenant**: orice query pe materiale, brand, momente, chat privat, feed filtrează după `festival_id`. Verifică pe server la fiecare cerere — inclusiv link direct către `/storage/...` al altui festival.
2. **Contractul API = 19 endpoint-uri** (listă completă în `references/plan-rush.md` §4). Nu schimba căile sau formele de răspuns fără să anunți — Omul 1 depinde de ele.
3. **Contracte JSON**: `ai_package.json` (de la Omul 2) și `rendered_package.json` (de la Omul 4) se stochează ca atare în `moments.ai_package_json` / `rendered_package_json` și se servesc pe `GET /api/moments/{id}/status`.
4. **Status moment**: `uploading → analyzing_ai → rendering_media → ready | error`.
5. **Orchestrare**: `POST /api/moments/{id}/process` pornește în paralel `asyncio.gather` Ramura Foto (`photo_culler → photo_renderer`) și Ramura Video (`video_highlighter → reel_renderer`), apoi `zip_packager`. Țintă 20–35s. Salvează `processing_time_sec`.
6. **Upload**: clasifică automat (poză/video/live), apoi apelează Omul 4: `make_photo_thumb(src, dst, max_dim=1024)`, `make_video_proxy(src, dst)`, `get_video_metadata(src)`; salvează în `assets`.
7. **DEMO_CACHE_MODE**: după fiecare pachet reușit, copiază în `storage/cache/{festival_id}/`; dacă AI/internetul pică, servește din cache.
8. **/storage** servit cu suport **Range** (seek video) și **CORS** pentru `localhost:3000` + IP-ul LAN (QR).
9. Semnăturile funcțiilor lui Omul 2/4 în afară de cele de mai sus nu sunt în plan — **citește codul lor real, nu inventa**.
10. Nu adăuga funcții noi după **H9 (feature freeze)**; la H11:30 ținta e 0 erori și reset DB într-o comandă.

## Lacune în plan de semnalat utilizatorului (nu le decide singur)
- Partea B cere **comunități private cu parolă + roluri**, aplicate pe server, dar schema `festivals` și cele 19 endpoint-uri **nu au** câmp de parolă/rol și nici rută de autentificare. Dacă se lucrează la acces/parolă, propune explicit: coloană `password_hash` în `festivals`, rută de „join" și un dependency FastAPI care verifică accesul la fiecare cerere — și cere confirmarea utilizatorului înainte de a modifica contractul.
- Structura exactă a `brand_profile.json` nu e detaliată; derivă-o din coloanele `festivals` doar după confirmare.

## Cum răspunzi
- Răspunde în limba utilizatorului (de obicei română).
- Când propui cod, aliniază-l la căile, numele de tabele/coloane și statusurile din plan.
- Dacă skill-ul `file-memory` este disponibil, folosește-l împreună cu acesta (nu redeschide fișiere deja analizate).
