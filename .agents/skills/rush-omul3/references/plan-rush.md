# RUSH — Plan Tehnic Complet (conversie din PDF „Plan de Coordonare (5 Capitole) — HACKSTAGE")

> Echipă tehnică 2+2. Perechea 1 = Interfață & AI (Omul 1, Omul 2). Perechea 2 = Bazele Aplicației (**Omul 3**, Omul 4).
> Sursa originală: `references/original.pdf` (deschide-l doar dacă lipsește un detaliu aici).

## Cuprins
1. Arhitectură & stack · 2. Echipa 2+2 · 3. Schema SQLite · 4. API (19 endpoint-uri) · 5. Contracte JSON · 6. Monorepo & Git · 7. Plan de execuție · 8. Fișa de alocare · Partea B: ideea produsului

---

## 1. Arhitectura sistemului & stack
Un singur monorepo local, fără cloud complex, rulabil 100% pe laptopul principal (telefoanele intră prin QR pe același Wi‑Fi/hotspot).

| Strat | Tehnologie | Responsabilitate |
|---|---|---|
| Frontend Web & Mobil QR | Next.js 16 (React + TS + Tailwind), port **3000** | 6 ecrane (Festivaluri, Materiale, Aprobare & Cronometru, For You, Stil, Chat) + ruta `/mobile-upload/[festivalId]` |
| Backend API & Orchestrare | FastAPI (Python 3.11+), port **8000** | Rute REST, izolare multi-tenant per `festival_id`, upload fișiere, orchestrare paralelă (`asyncio.gather`), Demo Cache |
| Bază de date & Storage | SQLite (`rush.db`) + foldere locale `/storage` | 7 tabele + `/raw`, `/thumbs`, `/proxies`, `/rendered`, `/exports`, `/cache` |
| Creierul AI | Google Gemini API (`google-genai`, model Flash curent) | Brand DNA Vision, Photo Culling + `crop_focus`, Highlight EDL 15–20s, Copy + Regenerare |
| Motor Media | Pillow + FFmpeg + ffprobe + zipfile | Miniaturi, proxy 480p, carusel 4:5 cu LUT & watermark, Reel 9:16 + .zip |

Sincronizare între module prin 3 contracte JSON: `brand_profile.json`, `ai_package.json`, `rendered_package.json`. Țintă pipeline paralel: **20–35 secunde**.

---

## 2. Împărțirea echipei (zero conflicte)

### Perechea 1 — Interfață & AI

**Omul 1 — Frontend & UX** (`frontend/src/`) — deține cele 6 ecrane și conectarea lor la API (fără AI/FFmpeg):
1. **Festivaluri**: selectare spațiu izolat (BEACH, PLEASE!, UNTOLD, ROBOTIKA FEST), contoare live din DB (postări, materiale azi), modal „Creează spațiu nou".
2. **Materiale (Upload Hub)**: dropzone unic (poze, clipuri verticale, livestream → clasificare automată Poze/Video/Live), upload real multipart cu progres, pagină mobilă `/mobile-upload/[festivalId]` prin QR.
3. **Aprobare & Cronometru**: cronometru real (pornește la `POST /api/moments/{id}/process`, se oprește când pachetul e randat, card comparativ vs. flux manual); stepper (Upload → Analiză AI → Randare Brand → Gata); player 9:16 pentru `reel_final.mp4`; preview 4:5 carusel + sertar „Respinse de AI" (motiv, Swap, reordonare); editor titlu/caption/hashtaguri + „Cere altă variantă", „Descarcă .ZIP", „Publică în For You".
4. **For You**: feed competitiv live din DB, clasament viteză & aprecieri, filtre (Toate, Cele mai rapide, Reels, Carusele), like-uri și comentarii persistente.
5. **Stil festival**: upload logo PNG/SVG, accent, 4 preset-uri, colț watermark, ton/hashtaguri, poze de referință + „Extrage stil AI".
6. **Chat**: Chat [Festival] (canale izolate per `festival_id`: #general, #foto-video, #aprobare-live) și Între festivaluri (#toate-festivalurile, #provocări-for-you, #echipamente-c2c); polling la 3 secunde.

**Omul 2 — Creierul AI** (`backend/ai_engine/`) — Gemini API, prompturi, calitate editorială, validare output.
- Setup: credite Google AI Ultra în aistudio.google.com → `GEMINI_API_KEY` în `.env` → SDK `google-genai`, modelul Flash curent din AI Studio (nu `gemini-2.5-flash`, retras/redirecționat).
- Principiu: AI-ul NU modifică pixeli peste fețe/logo-uri; este regizor și returnează **JSON strict** (`response_schema` Pydantic), executat determinist de Omul 4.
- `brand_analyzer.py`: 2–5 imagini din ediții trecute → `ai_style_notes`, preset vizual recomandat, reguli de ton.
- `photo_culler.py`: miniaturi ≤1024px ale celor 10–20 poze + brand_profile → 1 apel multimodal → `selected_photos[]` (top 5–6, ordine narativă copertă→artist→public→final; `score`, `crop_focus` center/top/left/right, `reason` în română) + `rejected_photos[]` cu motiv (motion blur, duplicat, spate întors).
- `video_highlighter.py`: proxy-uri 480p (<20 MB, inline via `Part.from_bytes`) de la videograf + livestream → 1 apel → `reel_edl` (4–6 tăieturi de 2.5–4.5s, total 15–20s, cu `start_sec`, `end_sec`, `source`, `reason`).
- `copywriter.py`: `cover_headline` (2–4 cuvinte), caption, hashtags, 2 variante + `regenerate_copy(moment_context, instruction)` (~1.5s).
- `validators.py`: clamp timpi EDL (`0 <= start < end <= real_duration`), minim 4 poze selectate (FFmpeg să nu dea eroare).

### Perechea 2 — Bazele Aplicației

#### ⭐ Omul 3 — Backend API, Bază de Date & Orchestrare (`backend/api/` + `backend/db/` + `backend/main.py`)
Deține serverul FastAPI, SQLite, storage-ul local, izolarea multi-tenant și legătura între module.
- **Izolare multi-tenant strictă**: toate query-urile pentru materiale, brand, momente și chat privat filtrează **obligatoriu** după `festival_id`.
- **Pre-procesare la upload**: la fiecare upload apelează funcțiile Omului 4 → miniaturi foto (1024px) și proxy video (480p + metadate ffprobe).
- **Orchestrare paralelă** (`orchestrator.py`): la `POST /api/moments/{id}/process` pornește simultan (`asyncio.gather`) Ramura Foto (`photo_culler` → `photo_renderer`) și Ramura Video (`video_highlighter` → `reel_renderer`), apoi împachetează .zip-ul. Țintă totală 20–35s.
- **Status live**: `uploading → analyzing_ai → rendering_media → ready / error`, expus la `GET /api/moments/{id}/status`.
- **DEMO_CACHE_MODE**: salvează automat ultimul pachet randat reușit în `storage/cache/{festival_id}/` pentru servire instantă dacă pică internetul.
- **Servire fișiere & CORS**: `/storage/...` cu suport **Range** (redare/seek `<video>`), CORS pentru `localhost:3000` + IP-ul LAN (telefoane QR).
- Mai deține: rutele For You și Chat, CRUD Festivaluri/Brand, upload multi-fișier, seed pentru festivaluri și canale de chat, script de reset curat al DB-ului.

**Omul 4 — Motor Media** (`backend/media_engine/`) — transformă JSON-ul AI în fișiere reale în <15–20s.
- `preprocessor.py`: `make_photo_thumb(src, dst, max_dim=1024)` (Pillow, <0.2s/poză), `make_video_proxy(src, dst)` (FFmpeg `scale=-2:480`, `-b:v 500k`, AAC 96k, <6 MB/90s), `get_video_metadata(src)` (ffprobe).
- `photo_renderer.py`: crop 1080×1350 ghidat de `crop_focus`; 4 preset-uri (Stage Contrast, 35mm Analog, Clean Editorial, Noir Backstage); logo watermark în `watermark_position` cu safe-margin 48px; copertă cu gradient + `cover_headline` (font .ttf cu diacritice ă â î ș ț); `rerender_carousel` (<2s) după swap/reordonare.
- `reel_renderer.py`: taie din fișierele originale HD (nu din proxy); normalizează 1080×1920 (sau 720×1280 pentru viteză), 30fps, yuv420p, audio 44100Hz stereo; 16:9 → 9:16 cu fundal blurat (`boxblur=25:5`) sau crop central; overlay logo + lower-third (ARTIST • SCENĂ); `-c:v libx264 -preset veryfast -crf 21 -movflags +faststart`.
- `zip_packager.py`: `rush_pack_{moment_id}.zip` cu `reel_final.mp4`, `slide_01..06.jpg`, `caption.txt`.

> ⚠️ Semnăturile funcțiilor Omului 2 și 4 în afară de cele numite explicit (`make_photo_thumb`, `make_video_proxy`, `get_video_metadata`, `regenerate_copy`) NU sunt specificate în plan. Verifică codul lor real sau întreabă — nu inventa.

---

## 3. Schema SQLite (`rush.db`, 7 tabele)

| Tabel | Coloane principale | Rol |
|---|---|---|
| `festivals` | `festival_id` PK, name, edition, location, primary_color, font_family, logo_path, visual_preset, tone_of_voice, mandatory_hashtags_json, watermark_position, ai_style_notes, created_at | Spații izolate + Brand DNA persistent |
| `moments` | `moment_id` PK, `festival_id` FK, artist_name, stage_name, status, processing_time_sec, ai_package_json, rendered_package_json, created_at | Fiecare set/moment + rezultatele AI & Media |
| `assets` | `file_id` PK, `moment_id` FK, `festival_id` FK, source, media_type, original_path, thumb_path, proxy_path, size_bytes, duration_sec, width, height, created_at | Fișiere brute (desktop sau QR) |
| `feed_posts` | `post_id` PK, `festival_id` FK, `moment_id` FK, format, media_url, cover_url, headline, caption, hashtags_json, turnaround_sec, likes, created_at | Postări publicate în For You |
| `feed_comments` | `comment_id` PK, `post_id` FK, author, festival_tag, text, created_at | Comentarii For You |
| `chat_channels` | `channel_id` PK, scope (festival/inter), festival_id, name, topic | Canale private + camere comune |
| `chat_messages` | `message_id` PK, `channel_id` FK, author, role_or_festival, accent_color, text, attachment_label, created_at | Istoric chat |

---

## 4. Contractul REST API (19 endpoint-uri)

| # | Metodă & rută | Descriere | Flux |
|---|---|---|---|
| 1 | `GET /api/festivals` | Listează festivalurile + contoare (`posts_count`, `assets_count`) | O1→O3 |
| 2 | `POST /api/festivals` | Creează spațiu nou + canalele lui private de chat | O1→O3 |
| 3 | `PUT /api/festivals/{id}/brand` | Salvează Brand DNA (culori, font, LUT, ton, hashtaguri, colț watermark) | O1→O3 |
| 4 | `POST /api/festivals/{id}/logo` | Upload logo PNG/SVG | O1→O3 |
| 5 | `POST /api/festivals/{id}/brand/analyze` | Extrage stilul din pozele de referință (Gemini Vision) | O1→O3+O2 |
| 6 | `POST /api/moments` | Creează moment (`artist_name`, `stage_name`) | O1→O3 |
| 7 | `POST /api/moments/{id}/assets` | Upload multi-fișier (desktop & QR) + auto-clasificare + thumb/proxy | O1→O3+O4 |
| 8 | `DELETE /api/moments/{id}/assets/{file_id}` | Elimină un fișier din batch | O1→O3 |
| 9 | `POST /api/moments/{id}/process` | Pornește pipeline-ul paralel (AI + Media Render) | O1→O3+O2+O4 |
| 10 | `GET /api/moments/{id}/status` | Status live, timp scurs, `ai_package`, `rendered_package` | O1→O3 |
| 11 | `POST /api/moments/{id}/regenerate-copy` | Regenerează caption/titlu după instrucțiune | O1→O3+O2 |
| 12 | `POST /api/moments/{id}/rerender-carousel` | Re-generează caruselul după swap/reordonare | O1→O3+O4 |
| 13 | `GET /api/feed` | Postările For You + clasament pe festivaluri | O1→O3 |
| 14 | `POST /api/feed` | Publică un moment aprobat în For You | O1→O3 |
| 15 | `POST /api/feed/{post_id}/like` | Toggle like persistent | O1→O3 |
| 16 | `POST /api/feed/{post_id}/comments` | Adaugă comentariu | O1→O3 |
| 17 | `GET /api/chat/channels` | Canale (`?scope=festival&festival_id=...` sau `?scope=inter`) | O1→O3 |
| 18 | `GET /api/chat/channels/{id}/messages` | Mesajele canalului (polling 3s) | O1→O3 |
| 19 | `POST /api/chat/channels/{id}/messages` | Trimite mesaj | O1→O3 |

---

## 5. Contractele JSON de integrare

### `ai_package.json` (Omul 2 → consumat de Omul 4 și Omul 1)
```json
{
  "moment_id": "moment_beach-please-demo_01",
  "artist_name": "Headliner Mainstage",
  "stage_name": "Mainstage",
  "carousel": {
    "cover_headline": "MAINSTAGE ON FIRE",
    "selected_photos": [
      {"file_id": "foto_01.jpg", "order": 1, "score": 96, "role": "cover",
       "crop_focus": "top", "reason": "Lumină puternică pe artist, public vizibil, claritate maximă"}
    ],
    "rejected_photos": [
      {"file_id": "foto_04_blur.jpg", "score": 28, "reason": "Motion blur pronunțat"}
    ]
  },
  "reel_edl": {
    "target_duration_sec": 17,
    "segments": [
      {"source": "livestream", "file_id": "live_01.mp4", "start_sec": 42.5, "end_sec": 49.0, "reason": "Drop audio + lumini stroboscopice"},
      {"source": "videographer", "file_id": "vert_01.mp4", "start_sec": 2.0, "end_sec": 8.5, "reason": "Cadru aproape cu artistul la final"}
    ]
  },
  "copy": {
    "caption": "Final de set cum n-am mai văzut pe Mainstage...",
    "hashtags": ["#BeachPlease", "#Mainstage", "#Costinesti"],
    "variants": ["Varianta 1 (Hype)", "Varianta 2 (Scurtă)"]
  }
}
```

### `rendered_package.json` (Omul 4 → servit de Omul 3 → afișat de Omul 1)
```json
{
  "moment_id": "moment_beach-please-demo_01",
  "processing_time_sec": 29.4,
  "reel_url": "/storage/rendered/moment_01/reel_final.mp4",
  "carousel_urls": ["/storage/rendered/moment_01/slide_01.jpg", "/storage/rendered/moment_01/slide_02.jpg"],
  "download_zip_url": "/storage/exports/rush_pack_moment_01.zip"
}
```

`brand_profile.json` este al treilea contract (derivat din tabelul `festivals`: culori, font, `visual_preset`, `tone_of_voice`, hashtaguri obligatorii, `watermark_position`, `ai_style_notes`) — structura exactă nu e detaliată în plan.

---

## 6. Structura monorepo & reguli Git
```
rush-hackstage/
├── frontend/            ← Omul 1 (Next.js 16)
│   ├── public/demo/
│   └── src/ (lib/api.ts, types/contracts.ts, app/mobile-upload/[festivalId]/page.tsx, features/...)
└── backend/             ← Python FastAPI (uv / venv)
    ├── main.py          ← Omul 3 (FastAPI app, CORS, static /storage)
    ├── db/              ← Omul 3 (schema SQLite, seed, CRUD)
    ├── api/             ← Omul 3 (rute REST + orchestrator paralel)
    ├── ai_engine/       ← Omul 2
    ├── media_engine/    ← Omul 4
    ├── assets/fonts/    ← Omul 4 (TTF cu diacritice)
    └── storage/         ← ignorat în Git: raw/, thumbs/, proxies/, rendered/, cache/
```
- Branch per persoană: `feat/frontend` (O1), `feat/ai-engine` (O2), **`feat/backend-core` (O3)**, `feat/media-engine` (O4) → merge în `main` la **H3, H6, H9**.
- Un singur Laptop Principal desemnat din ora 0: rulează `localhost:3000` + `localhost:8000`, cu ffmpeg și cheia API verificate.

---

## 7. Plan de execuție

### Pregătire (înainte de start)
- O2: credite AI Ultra, test cheie, folder local cu 15 poze + 1 clip vertical + 1 livestream (<50 MB).
- O4: ffmpeg/ffprobe/Pillow verificate pe laptopul lui și pe cel principal + fonturi `SpaceGrotesk-Bold.ttf`, `Montserrat-Bold.ttf`.
- **O3: inițializează scheletul `backend/` cu FastAPI + `rush.db` + script de seed pentru cele 3 festivaluri și canalele de chat.**
- O1: `frontend/` curat și verificat (paginile deja construite pe localhost:3000).

### Sprint 12 ore — ce are de făcut **Omul 3**
| Bloc | Omul 3 (Backend & DB) | Checkpoint |
|---|---|---|
| **Ore 0–3** (module izolate) | SQLite (7 tabele + seed), CRUD Festivaluri/Brand, upload multi-fișier, rute For You și Chat | **H3**: O3 răspunde pe `/docs` (O2 scoate `ai_package.json` valid; O4 scoate `reel.mp4` + 6 poze reale) |
| **Ore 3–6** (integrare end-to-end) | Leagă `ai_engine` + `media_engine` în `orchestrator.py` cu `asyncio.gather` + `POST /process` și `GET /status` | **H6 (OBLIGATORIU)**: primul flux real cap-coadă din browser: upload → AI real → Reel + Carusel → download .zip → publicat în For You |
| **Ore 6–9** (funcții complete & viteză) | `regenerate-copy`, `rerender-carousel` și modul Demo Cache (salvare automată ultim pachet) | **H9 — FEATURE FREEZE**: zero funcții noi; tot fluxul end-to-end sub 35–40s |
| **Ore 9–12** (stabilizare) | Rulează tot stack-ul pe laptopul principal, script de reset curat al DB-ului, testează fallback-ul offline | **H11:30**: 0 erori în consolă/server, cache populat, reset DB într-o comandă |

(Ceilalți: O1 — lib/api.ts + ecran Aprobare + QR upload, apoi integrare reală, apoi bugfixing UI; O2 — photo_culler/video_highlighter/copywriter, apoi rafinare prompturi, brand_analyzer, regenerate_copy, validators; O4 — preprocessor/photo_renderer/reel_renderer, apoi zip_packager și optimizare <15s, rerender_carousel <2s, lower-third, diacritice.)

## 8. Fișa de alocare
| Pereche & rol | Branch · folder |
|---|---|
| Perechea 1 · Omul 1 — Frontend & UX | `feat/frontend` · `/frontend` |
| Perechea 1 · Omul 2 — Creierul AI | `feat/ai-engine` · `/backend/ai_engine` |
| Perechea 2 · **Omul 3 — Backend, DB & API** | **`feat/backend-core` · `/backend/api`, `/backend/db`** |
| Perechea 2 · Omul 4 — Media Engine | `feat/media-engine` · `/backend/media_engine` |

---

# Partea B — Ideea produsului RUSH (rezumat fidel)

RUSH = platformă AI pentru echipele media ale festivalurilor: centralizează materialele fotografilor, videografilor și voluntarilor și le transformă în pachete gata de verificare și publicare. Scop: reducerea timpului dintre captarea unui moment și postarea pe social media. Omul verifică și decide ce se publică.

1. **Problema**: transfer, selecție, editare, aprobare făcute manual în aplicații separate → întârzieri.
2. **Comunitate privată per festival, cu parolă** stabilită de organizator. Materiale, conversații, brand, pachete și arhivă sunt separate per festival. **Protecția trebuie aplicată și pe server, la fiecare cerere** (inclusiv link direct către conținutul altui festival). Produsul complet are roluri (organizator, coordonator, voluntar foto-video, editor, social media): parola dă intrarea, rolul dă permisiunile.
3. **Transfer automat de pe aparate** (transmițătoare) = funcție a produsului complet, NU integrare demonstrată acum. Se menține upload manual desktop/telefon; QR deschide pagina mobilă de upload a festivalului, cu respectarea regulilor de acces.
4. **Momente**: fișierele sunt grupate pe moment (artist + scenă): poze, filmări verticale, secvențe livestream, analizate împreună.
5. **Brand**: logo, culoare principală, stil vizual, poziție watermark, ton, hashtaguri obligatorii; poze de referință analizate de AI; preseturi Stage Contrast, 35mm Analog, Clean Editorial, Noir Backstage.
6. **Selecție foto AI**: calitate, relevanță, diversitate; identifică neclare/repetitive; ordine narativă (copertă, artist, public, final); indică zona de încadrare; respinsele rămân accesibile (recuperare, înlocuire, reordonare).
7. **Secvențe video**: Reel ~15–20s din mai multe secvențe, din fișierele **originale**; orizontal → vertical prin crop sau fundal blurat.
8. **Pachet per moment**: carusel 4:5 (încadrare, stil, logo), copertă cu titlu scurt, Reel 9:16 cu branding și artist/scenă, descriere + hashtaguri + variante, arhivă ZIP. AI propune deciziile; motorul media le execută pe materialele reale.
9. **Aprobare & Cronometru**: social media verifică Reelul, caruselul, textele; poate înlocui poze, recupera respinse, reordona, edita titlu/descriere/hashtaguri, cere altă variantă. Se afișează etapele și timpul de procesare (vs. flux manual). Descărcare sau publicare în „For You". Publicarea automată pe rețele = opțională, în produsul complet.
10. **For You**: feed comun cu Reels, carusele, like-uri, comentarii, filtre (tip/viteză), clasamente (timp de procesare + aprecieri). **Doar rezultatele publicate explicit** ajung în feed; brutele și conversațiile interne rămân private.
11. **Chat**: canale interne (general, foto-video, aprobare-live) accesibile doar membrilor autorizați ai festivalului; camere comune între festivaluri (discuții generale, provocări For You, echipamente), separate de cele private.
12. **Arhivă media** privată per eveniment (originale, pachete, texte, brand), cu acces conform apartenenței și permisiunilor.
13. **Flux complet**: organizator creează comunitatea + parola + brand → membrii intră cu roluri → materialele ajung în RUSH → se pornește procesarea → AI selectează/montează/scrie → social media verifică și aprobă → ZIP / For You.
14. **Demo HACKSTAGE**: poze și clipuri existente pe laptop, încărcate în RUSH; se demonstrează analiza AI, selecția, caruselul, Reelul, textele, verificarea umană, modificările, ZIP și publicarea în For You. Comunitățile private cu parolă și separarea conversațiilor trebuie să fie demonstrabile. Transferul automat se explică, nu se demonstrează. Țintă tehnică: **~20–35s** per set (măsurat în aplicație).
15. **Public & model comercial**: organizatori de festivaluri/evenimente și echipele lor media (inclusiv voluntari); B2B cu tarif pe zi de eveniment, ajustat după mărime, număr de membri și volum procesat.
