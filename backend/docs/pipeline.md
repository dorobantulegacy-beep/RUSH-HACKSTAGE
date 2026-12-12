# Pipeline & contracte — Omul 3

> Documentație pentru orchestratorul din `backend/api/orchestrator.py` și contractele JSON din plan §5.

## Statusurile unui moment

```
uploading → analyzing_ai → rendering_media → ready
                                       ↘ error
```

- `POST /api/moments/{id}/process` setează `analyzing_ai` și pornește `orchestrator.run_moment` în background.
- `GET /api/moments/{id}/status` returnează statusul, `processing_time_sec`, `ai_package`, `rendered_package` și assets.
- La restart, momentele rămase pe `analyzing_ai` / `rendering_media` trec automat pe `error` (`recover_stuck_moments`).

## Fluxul țintă (plan §2)

```
POST /process
   │
   ├── Ramura Foto:   photo_culler → photo_renderer
   └── Ramura Video:  video_highlighter → reel_renderer
   │
   └── zip_packager → rendered_package.json
```

- Ramurile rulează în paralel cu `asyncio.gather`.
- Țintă: 20–35 secunde per moment.
- Modulele O2/O4 nu sunt încă prezente; `_run_ai_branch` / `_run_media_branch` sunt punctele de integrare.
- Nu inventăm semnături: când apar folderele, se citesc funcțiile reale și se înlocuiesc TODO-urile.

## `ai_package.json` (O2 → O4 + O1)

```json
{
  "moment_id": "moment_demo_01",
  "artist_name": "Headliner",
  "stage_name": "Mainstage",
  "carousel": {
    "cover_headline": "MAINSTAGE ON FIRE",
    "selected_photos": [
      {"file_id": "foto_01.jpg", "order": 1, "score": 96, "role": "cover", "crop_focus": "top", "reason": "..."}
    ],
    "rejected_photos": [
      {"file_id": "foto_04_blur.jpg", "score": 28, "reason": "Motion blur"}
    ]
  },
  "reel_edl": {
    "target_duration_sec": 17,
    "segments": [
      {"source": "livestream", "file_id": "live_01.mp4", "start_sec": 42.5, "end_sec": 49.0, "reason": "..."}
    ]
  },
  "copy": {
    "caption": "...",
    "hashtags": ["#BeachPlease"],
    "variants": ["Varianta 1", "Varianta 2"]
  }
}
```

## `rendered_package.json` (O4 → O3 → O1)

```json
{
  "moment_id": "moment_demo_01",
  "processing_time_sec": 29.4,
  "reel_url": "/storage/rendered/moment_01/reel_final.mp4",
  "carousel_urls": ["/storage/rendered/moment_01/slide_01.jpg"],
  "download_zip_url": "/storage/exports/rush_pack_moment_01.zip"
}
```

La fallback offline, `rendered_package` primește în plus `"cached": true`.

## Demo Cache

- După un pachet reușit, fișierele din `rendered_package` sunt copiate în
  `storage/cache/{festival_id}/{moment_id}/` împreună cu:
  - `ai_package.json`
  - `rendered_package.json`
  - `manifest.json` (mapare URL original → URL cache)
- Dacă pipeline-ul eșuează și există cache pentru festival, se servește ultimul pachet,
  cu `status=ready` și `rendered_package.cached=true`.
- Cache-ul e best-effort: o eroare de copiere nu transformă un pachet reușit în eroare.

## Puncte de integrare

| Modul | Fișier | Funcții din plan |
|---|---|---|
| O2 | `backend/ai_engine/` | `brand_analyzer`, `photo_culler`, `video_highlighter`, `copywriter`, `validators` |
| O4 | `backend/media_engine/` | `make_photo_thumb`, `make_video_proxy`, `get_video_metadata`, `photo_renderer`, `reel_renderer`, `zip_packager` |

Semnăturile exacte se citesc din codul real înainte de integrare.
