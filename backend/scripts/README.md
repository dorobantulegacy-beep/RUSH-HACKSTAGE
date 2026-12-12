# RUSH Backend — Tooling Demo & Colecții (`backend/scripts/`)

> Owner: Gemini (Omul 3). Toate scripturile rulează fără a modifica schema/codul core și sunt pregătite pentru ziua de demo HACKSTAGE.

| Fișier | Rol (TASKS) | Cum se rulează |
|---|---|---|
| `rush-full-api.postman_collection.json` | Colecție Postman v2.1 completă: **Health + toate cele 19 rute** cu auto-chaining (`G9`) | Import direct în Postman / Bruno / Hoppscotch |
| `rush-feed-chat.postman_collection.json` | Colecție Postman dedicată rutelor 13–19 (For You + Chat) | Import direct în Postman |
| `demo_full_smoke.ps1` | Smoke end-to-end pe server pornit (Health, 1–3, 6–8, 10, 13–19, Range 206, CORS LAN) | `powershell -ExecutionPolicy Bypass -File backend\scripts\demo_full_smoke.ps1` |
| `demo_feed_chat.ps1` | Smoke rapid pentru rutele 13–19 (inclusiv `comments`, `leaderboard`, `after_id`) | `powershell -ExecutionPolicy Bypass -File backend\scripts\demo_feed_chat.ps1` |
| `demo_curl.sh` | Script `curl` cross-platform (macOS / Linux / Git Bash) (`G9`) | `bash backend/scripts/demo_curl.sh` |
| `start_demo.ps1` | Pornește Uvicorn pe `0.0.0.0:8000` (accesibil din LAN/QR), opțional `-Reset -SeedDemo -Reload` (`G5/G7`) | `powershell -ExecutionPolicy Bypass -File backend\scripts\start_demo.ps1 -Reset -SeedDemo` |
| `check_env.py` | Preflight demo: Python, pachete, SQLite, `ffmpeg`/`ffprobe`/`Pillow`, DB, LAN IP + URL QR (`G5/G6/G7`) | `python backend/scripts/check_env.py` |
| `backup_demo.ps1` | Backup online SQLite (WAL-safe) + `storage/cache` + `-Restore` (`G8`) | `powershell -ExecutionPolicy Bypass -File backend\scripts\backup_demo.ps1` |
| `demo_h6_e2e.py` | **Flux complet H6 cap-coadă** (`demo_pack/` → upload → AI/Media `/process` → ZIP → rerender → For You, `G2`) | `python backend/scripts/demo_h6_e2e.py` |
| `bench_media_e2e.py` | Benchmark real pe `media_engine` (6 poze + 2 clipuri 1080p, paralel Foto\|\|Video + ZIP, vs ținta 20–35s `E12`) | `python backend/scripts/bench_media_e2e.py` |
| `seed_demo_feed_chat.py` | Populează postări (folosește media reală din `demo_pack/`, fallback Pillow/ffmpeg), like-uri, comentarii și mesaje demo prin HTTP API | `python backend/scripts/seed_demo_feed_chat.py` |
