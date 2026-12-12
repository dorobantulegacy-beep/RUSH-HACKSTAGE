# Calendar și interfețe de echipă

Planul prevede monorepo-ul `rush-hackstage/` cu `frontend/`, `backend/api/`, `backend/db/`, `backend/ai_engine/`, `backend/media_engine/`, `backend/assets/fonts/` și storage local. Verifică structura reală. Omul 4 deține preprocesarea, caruselul, Reelul și ZIP-ul. Omul 2 deține Gemini, selecția editorială și schema AI. Omul 3 deține ingestia REST, resolverul, izolarea la servire, orchestration, stările, măsurarea pipeline-ului dacă se confirmă și Demo Cache. Omul 1 deține ecranele și interacțiunile de revizuire.

| Fereastră | Livrare Omul 4 | Punct de control |
|---|---|---|
| H0–H3 | `preprocessor.py`, miniaturi, proxy 480p, `photo_renderer.py`, patru preseturi și logo, `reel_renderer.py`. Probă izolată pe JSON de test complet și fișiere media reale. | H3: primul Reel și un carusel demo de șase poze, verificabile local. Omul 2 produce un pachet AI valid, Omul 3 demonstrează `/docs`. |
| H3–H6 | `zip_packager.py`, conectare cu AI/backend, FFmpeg sub 15 s ca țintă, probă 16:9 → 9:16. | H6: flux real din browser, de la upload și AI până la download ZIP și publicare For You prin aplicație. |
| H6–H9 | Rerender după swap/reorder, cover headline, lower-third, diacritice, optimizare și verificare vizuală. | H9: feature freeze, flux complet verificat cu echipa. Planul indică sub 35–40 s la checkpoint și ținta de produs 20–35 s. |
| H9–H12 | Regresii și buguri critice, browser/seek, ZIP, cleanup, verificare pe laptopul principal și demo. | H11:30: repetiție și cache verificate cu echipa. H12: demo stabil. Freeze-ul permite remedieri și verificări. |

Pentru calea asincronă, raportează formatele, contractul de erori și resursele necesare. Omul 3 coordonează cele două ramuri foto/video în paralel, publică starea ready după validarea pachetului și servește fișierele prin URL-uri cu Range și accesul confirmat. Păstrează originalele și fișierele temporare în spațiile desemnate pentru festival și moment.
