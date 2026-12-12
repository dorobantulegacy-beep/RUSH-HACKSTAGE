"""Metadate OpenAPI pentru cele 19 endpoint-uri (Omul 3)."""
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

TAGS = [
    {"name": "festivals", "description": "Festivaluri, Brand DNA și logo (rutele 1–5)"},
    {"name": "moments", "description": "Momente, upload, procesare și status (rutele 6–12)"},
    {"name": "feed", "description": "For You: feed, like-uri și comentarii (rutele 13–16)"},
    {"name": "chat", "description": "Chat pe festival și între festivaluri (rutele 17–19)"},
    {"name": "health", "description": "Stare server + bază de date"},
]

OPERATIONS = {
    ("/api/festivals", "get"): (
        "Listează festivalurile",
        "Returnează toate festivalurile cu contoarele posts_count și assets_count.",
    ),
    ("/api/festivals", "post"): (
        "Creează un festival",
        "Creează spațiul festivalului și cele 3 canale private de chat (#general, #foto-video, #aprobare-live).",
    ),
    ("/api/festivals/{festival_id}/brand", "put"): (
        "Actualizează Brand DNA",
        "Update parțial: culori, font, preset vizual, ton, hashtaguri obligatorii, poziția watermarkului, note AI.",
    ),
    ("/api/festivals/{festival_id}/logo", "post"): (
        "Încarcă logo",
        "Acceptă PNG, SVG, JPG sau WEBP, maximum 5 MB; salvează în /storage/raw/logos/.",
    ),
    ("/api/festivals/{festival_id}/brand/analyze", "post"): (
        "Extrage stilul din poze de referință",
        "Primește 2–5 imagini, rulează ai_engine.brand_analyzer și actualizează ai_style_notes + presetul vizual (necesită organizer dacă festivalul are parolă).",
    ),
    ("/api/festivals/{festival_id}/brand/extract-brandbook", "post"): (
        "Extrage Brand DNA din Brandbook (PDF/imagine)",
        "Primește un brandbook PDF sau imagine (max 15 MB), extrage paleta de culori, fontul și stilul vizual și actualizează profilul festivalului.",
    ),
    ("/api/festivals/{festival_id}/brand/extract-socials", "post"): (
        "Extrage Brand DNA din linkuri sociale & website",
        "Analizează linkurile sociale oficiale (Instagram, Facebook, TikTok, YouTube, Website) fără SSRF și actualizează hashtag-urile și tonul Brand DNA.",
    ),
    ("/api/festivals/{festival_id}/join", "post"): (
        "Autentificare membru în festival (I1)",
        "Verifică parola festivalului (dacă există) și emite un token folosit în Authorization: Bearer sau X-Festival-Token (rol implicit: member).",
    ),
    ("/api/festivals/{festival_id}/unlock", "post"): (
        "Deblochează festivalul (alias /join, I1)",
        "Alias pentru POST /api/festivals/{festival_id}/join — compatibil cu fluxul frontend.",
    ),
    ("/api/festivals/{festival_id}/moments", "get"): (
        "Listează momentele festivalului (Live Crew Inbox)",
        "Returnează ultimele momente ale festivalului ordonate descrescător, cu toate asset-urile (batch fără N+1), ai_package și rendered_package.",
    ),
    ("/api/moments", "post"): (
        "Creează un moment",
        "Un moment = artist + scenă, legat obligatoriu de un festival_id existent.",
    ),
    ("/api/moments/{moment_id}/assets", "post"): (
        "Încarcă materiale",
        "Upload multi-fișier cu auto-clasificare poză/video/live; apelează thumb/proxy dacă există media_engine.",
    ),
    ("/api/moments/{moment_id}/assets/{file_id}", "delete"): (
        "Șterge un material",
        "Elimină rândul din assets și fișierele original/thumb/proxy din storage.",
    ),
    ("/api/moments/{moment_id}/assets/{file_id}/location", "patch"): (
        "Actualizează locația unui material pe hartă",
        "Salvează manual coordonatele GPS și/sau zona festivalului pentru un asset și îl recalifică pe harta 2.5D.",
    ),
    ("/api/moments/{moment_id}/process", "post"): (
        "Pornește procesarea",
        "Setează analyzing_ai și pornește orchestratorul în background; 409 dacă momentul e deja în procesare.",
    ),
    ("/api/moments/{moment_id}/status", "get"): (
        "Status moment",
        "Returnează statusul, timpul de procesare, ai_package, rendered_package și lista de assets.",
    ),
    ("/api/moments/{moment_id}/regenerate-copy", "post"): (
        "Regenerează textele",
        "Rulează ai_engine.copywriter.regenerate_copy și actualizează copy-ul + cover headline-ul.",
    ),
    ("/api/moments/{moment_id}/rerender-carousel", "post"): (
        "Re-randează caruselul",
        "Primește selected_photo_ids + opțional cover_headline/crop_overrides, randează 4–6 slide-uri și regenerează ZIP-ul.",
    ),
    ("/api/moments/{moment_id}/livestream-clips", "post"): (
        "Extrage clipuri virale din livestream",
        "Scanează audio + video cu ai_engine.livestream_clips și randează până la 5 clipuri 9:16 cu 3 stiluri de caption (hype/funny/emotional).",
    ),
    ("/api/moments/{moment_id}/livestream-clips/{rank}/style", "post"): (
        "Schimbă stilul de caption al unui clip din livestream",
        "Re-randează rapid clipul selectat cu textul on-screen din stilul ales (hype, funny sau emotional).",
    ),
    ("/api/moments/{moment_id}/youtube-ingest", "post"): (
        "Importă livestream sau video din link YouTube",
        "Validează strict link-ul YouTube (anti-SSRF), capturează un segment MP4 din livestream sau VOD și îl adaugă în moment cu source='livestream'.",
    ),
    ("/api/feed", "get"): (
        "Listează feed-ul For You",
        "Filtrează după festival_id și format; sortează după recent, fastest sau liked; include comments_count.",
    ),
    ("/api/feed", "post"): (
        "Publică un moment aprobat în For You",
        "Acceptă doar momente cu status='ready' (409 altfel); festival_id este derivat din moment, nu din body.",
    ),
    ("/api/feed/{post_id}/like", "post"): (
        "Like pe o postare",
        "Increment atomic al contorului likes; răspunde cu noul total.",
    ),
    ("/api/feed/{post_id}/comments", "post"): (
        "Adaugă comentariu",
        "Comentariu persistent pe o postare din feed, cu autor și festival_tag opțional.",
    ),
    ("/api/chat/channels", "get"): (
        "Listează canalele de chat",
        "scope=festival cere festival_id; scope=inter returnează camerele comune între festivaluri.",
    ),
    ("/api/chat/channels/{channel_id}/messages", "get"): (
        "Listează mesajele",
        "Mesaje ordonate cronologic; frontend-ul face polling la 3 secunde.",
    ),
    ("/api/chat/channels/{channel_id}/messages", "post"): (
        "Trimite mesaj",
        "Mesaj cu autor, rol/festival, accent și attachment opțional.",
    ),
    ("/api/health", "get"): (
        "Health check",
        "Verifică procesul și conexiunea la SQLite.",
    ),
    ("/api/ai/status", "get"): (
        "Stare motor AI calibrat",
        "Returnează modelul Gemini activ, modul Vertex AI și statusul artefactelor calibrate (photo_scorer, Beach, Please! playbook).",
    ),
}

REQUEST_EXAMPLES = {
    ("/api/festivals", "post"): {
        "name": "BEACH, PLEASE!",
        "edition": "2026",
        "location": "Costinești",
        "primary_color": "#00E5FF",
        "mandatory_hashtags": ["#BeachPlease"],
    },
    ("/api/festivals/{festival_id}/brand", "put"): {
        "primary_color": "#00E5FF",
        "secondary_color": "#F2F1EC",
        "visual_preset": "Stage Contrast",
        "mandatory_hashtags": ["#BeachPlease", "#Costinesti"],
    },
    ("/api/festivals/{festival_id}/brand/extract-socials", "post"): {
        "instagram": "https://instagram.com/beachplease",
        "tiktok": "https://tiktok.com/@beachplease",
        "website": "https://beach-please.ro",
    },
    ("/api/festivals/{festival_id}/join", "post"): {
        "password": "secret-festival-pass",
        "display_name": "Andrei (Foto)",
        "role": "member",
    },
    ("/api/festivals/{festival_id}/unlock", "post"): {
        "password": "secret-festival-pass",
        "display_name": "Andrei (Foto)",
        "role": "member",
    },
    ("/api/moments", "post"): {
        "festival_id": "beach-please",
        "artist_name": "Headliner",
        "stage_name": "Mainstage",
    },
    ("/api/moments/{moment_id}/assets/{file_id}/location", "patch"): {
        "latitude": 43.9665,
        "longitude": 28.6435,
        "location_label": "Main Stage",
        "zone_id": "main-stage",
    },
    ("/api/moments/{moment_id}/regenerate-copy", "post"): {
        "instruction": "mai scurt și mai hype",
    },
    ("/api/feed", "post"): {
        "moment_id": "moment_demo",
        "format": "reel",
        "media_url": "/storage/rendered/moment_demo/reel_final.mp4",
        "headline": "MAINSTAGE ON FIRE",
        "caption": "Final de set...",
        "hashtags": ["#BeachPlease"],
    },
    ("/api/moments/{moment_id}/rerender-carousel", "post"): {
        "selected_photo_ids": ["foto_01.jpg", "foto_02.jpg", "foto_03.jpg", "foto_04.jpg"],
        "cover_headline": "CROWD EXPLOSION",
        "crop_overrides": {"foto_04.jpg": "center"},
    },
    ("/api/moments/{moment_id}/livestream-clips/{rank}/style", "post"): {
        "style": "funny",
    },
    ("/api/moments/{moment_id}/youtube-ingest", "post"): {
        "url": "https://www.youtube.com/live/dQw4w9WgXcQ",
        "clip_duration_sec": 90,
        "location_label": "Main Stage",
    },
    ("/api/feed/{post_id}/comments", "post"): {
        "author": "Omul 1",
        "festival_tag": "BEACH, PLEASE!",
        "text": "Arată super!",
    },
    ("/api/chat/channels/{channel_id}/messages", "post"): {
        "author": "Omul 3",
        "role_or_festival": "Backend",
        "accent_color": "#00E5FF",
        "text": "Salut!",
    },
}

RESPONSE_EXAMPLES = {
    ("/api/festivals", "get"): {
        "festivals": [
            {
                "festival_id": "beach-please",
                "name": "BEACH, PLEASE!",
                "edition": "2026",
                "posts_count": 4,
                "assets_count": 12,
            }
        ]
    },
    ("/api/festivals", "post"): {
        "festival": {"festival_id": "beach-please", "name": "BEACH, PLEASE!"},
        "brand_profile": {"festival_id": "beach-please", "primary_color": "#00E5FF"},
    },
    ("/api/festivals/{festival_id}/brand", "put"): {
        "festival": {"festival_id": "beach-please", "primary_color": "#00E5FF"},
        "brand_profile": {"festival_id": "beach-please", "mandatory_hashtags": ["#BeachPlease"]},
    },
    ("/api/festivals/{festival_id}/logo", "post"): {
        "festival_id": "beach-please",
        "logo_path": "/storage/raw/logos/beach-please.png",
        "size_bytes": 12345,
    },
    ("/api/moments", "post"): {
        "moment_id": "moment_demo",
        "festival_id": "beach-please",
        "artist_name": "Headliner",
        "stage_name": "Mainstage",
        "status": "uploading",
    },
    ("/api/moments/{moment_id}/assets", "post"): {
        "moment_id": "moment_demo",
        "assets": [
            {
                "file_id": "asset_demo",
                "media_type": "photo",
                "original_path": "/storage/raw/beach-please/moment_demo/asset_demo.jpg",
                "thumb_path": "/storage/thumbs/asset_demo.jpg",
            }
        ],
    },
    ("/api/moments/{moment_id}/assets/{file_id}", "delete"): {
        "deleted": "asset_demo",
        "moment_id": "moment_demo",
    },
    ("/api/moments/{moment_id}/assets/{file_id}/location", "patch"): {
        "asset": {
            "file_id": "asset_demo",
            "zone_id": "main-stage",
            "location_label": "Main Stage",
            "location_source": "manual",
            "location_confidence": 0.98,
            "latitude": 43.9665,
            "longitude": 28.6435,
        }
    },
    ("/api/moments/{moment_id}/process", "post"): {
        "moment_id": "moment_demo",
        "status": "analyzing_ai",
    },
    ("/api/moments/{moment_id}/status", "get"): {
        "moment_id": "moment_demo",
        "status": "ready",
        "processing_time_sec": 29.4,
        "ai_package": {"copy": {"caption": "..."}},
        "rendered_package": {
            "reel_url": "/storage/rendered/moment_demo/reel_final.mp4",
            "carousel_urls": ["/storage/rendered/moment_demo/slide_01.jpg"],
            "download_zip_url": "/storage/exports/rush_pack_moment_demo.zip",
        },
        "assets": [],
    },
    ("/api/moments/{moment_id}/rerender-carousel", "post"): {
        "moment_id": "moment_demo",
        "reel_url": "/storage/rendered/moment_demo/reel_final.mp4",
        "carousel_urls": [
            "/storage/rendered/moment_demo/carousel_ab12cd34/slide_01.jpg"
        ],
        "download_zip_url": "/storage/exports/rush_pack_moment_demo.zip",
    },
    ("/api/moments/{moment_id}/livestream-clips", "post"): {
        "moment_id": "moment_demo",
        "source_file_id": "asset_live_01",
        "processing_time_sec": 12.4,
        "clips": [
            {
                "rank": 1,
                "moment_type": "drop",
                "crowd": "above_average",
                "shown_caption": "hype",
                "clip_url": "/storage/rendered/beach-please/moment_demo/clips_abc123/01-drop-hype.mp4",
            }
        ],
    },
    ("/api/moments/{moment_id}/livestream-clips/{rank}/style", "post"): {
        "moment_id": "moment_demo",
        "clip": {
            "rank": 1,
            "shown_caption": "funny",
            "clip_url": "/storage/rendered/beach-please/moment_demo/clips_abc123/01-drop-funny.mp4",
        },
        "clips": [],
    },
    ("/api/moments/{moment_id}/youtube-ingest", "post"): {
        "moment_id": "moment_demo",
        "asset": {
            "file_id": "asset_yt_01",
            "source": "livestream",
            "media_type": "video",
            "original_path": "/storage/raw/beach-please/moment_demo/asset_yt_01.mp4",
            "thumb_path": "/storage/thumbs/asset_yt_01.jpg",
            "duration_sec": 90.0,
        },
        "youtube": {
            "title": "BEACH, PLEASE! Mainstage Live",
            "uploader": "Beach, Please!",
            "is_live": True,
        },
    },
    ("/api/festivals/{festival_id}/brand/analyze", "post"): {
        "festival_id": "beach-please",
        "ai_style_notes": "Lumini calde, contrast puternic, public apropiat.",
        "recommended_visual_preset": "clean_editorial",
        "visual_preset": "Clean Editorial",
        "tone_rules": ["Direct", "Energic"],
        "suggested_cover_style": "COVER CAPS",
        "color_mood": "cald, contrast puternic",
    },
    ("/api/festivals/{festival_id}/brand/extract-brandbook", "post"): {
        "festival_id": "beach-please",
        "ai_style_notes": "Brandbook vizual: paletă vibrantă de scenă.",
        "recommended_visual_preset": "neon_high_contrast",
        "primary_color": "#FF5A1F",
        "secondary_color": "#F2F1EC",
        "color_palette": ["#FF5A1F", "#F2F1EC", "#0B0B0C", "#F59E0B"],
        "font_family": "Bricolage Grotesque",
        "tone_of_voice": "Energic, autentic.",
        "mandatory_hashtags": ["#BeachPlease"],
        "watermark_position": "bottom_right",
        "tone_rules": ["Titluri scurte ALL CAPS"],
        "detected_sources": ["Brandbook (brandbook.pdf)"],
    },
    ("/api/festivals/{festival_id}/brand/extract-socials", "post"): {
        "festival_id": "beach-please",
        "ai_style_notes": "Sincronizat din Instagram (@beachplease), TikTok (@beachplease).",
        "recommended_visual_preset": "neon_high_contrast",
        "primary_color": "#FF5A1F",
        "secondary_color": "#F2F1EC",
        "color_palette": ["#FF5A1F", "#F2F1EC", "#0B0B0C", "#F2F1EC"],
        "font_family": "Bricolage Grotesque",
        "tone_of_voice": "Direct, punchy, optimizat Reels & TikTok.",
        "mandatory_hashtags": ["#BeachPlease"],
        "watermark_position": "bottom_right",
        "tone_rules": ["Hook în primele 2s"],
        "detected_sources": ["Instagram (@beachplease)", "TikTok (@beachplease)"],
    },
    ("/api/festivals/{festival_id}/join", "post"): {
        "festival_id": "beach-please",
        "member_id": "member_demo",
        "display_name": "Andrei (Foto)",
        "role": "member",
        "token": "tok_demo_example",
        "has_password": True,
    },
    ("/api/festivals/{festival_id}/unlock", "post"): {
        "festival_id": "beach-please",
        "member_id": "member_demo",
        "display_name": "Andrei (Foto)",
        "role": "member",
        "token": "tok_demo_example",
        "has_password": True,
    },
    ("/api/festivals/{festival_id}/moments", "get"): {
        "festival_id": "beach-please",
        "moments": [
            {
                "moment_id": "moment_demo",
                "festival_id": "beach-please",
                "artist_name": "Don Toliver",
                "stage_name": "Main Stage",
                "status": "ready",
                "processing_time_sec": 18.4,
                "error_message": None,
                "error": None,
                "created_at": "2026-07-10 22:15:00",
                "assets_count": 4,
                "assets": [],
                "ai_package": {"mode": "photo_only"},
                "rendered_package": {
                    "mode": "photo_only",
                    "reel_url": None,
                    "carousel_urls": ["/storage/rendered/beach-please/moment_demo/v1_abc123/carousel/slide_01.jpg"],
                    "download_zip_url": "/storage/rendered/beach-please/moment_demo/v1_abc123/rush_pack_moment_demo.zip",
                },
            }
        ],
    },
    ("/api/moments/{moment_id}/assets/{file_id}/location", "patch"): {
        "latitude": 43.9665,
        "longitude": 28.6435,
        "location_label": "Main Stage",
        "zone_id": "main-stage",
    },
    ("/api/moments/{moment_id}/regenerate-copy", "post"): {
        "moment_id": "moment_demo",
        "cover_headline": "MAINSTAGE ON FIRE",
        "caption": "Final de set...",
        "hashtags": ["#BeachPlease"],
        "variants": ["Varianta 1", "Varianta 2"],
        "copy": {
            "caption": "Final de set...",
            "hashtags": ["#BeachPlease"],
            "variants": ["Varianta 1", "Varianta 2"],
        },
    },
    ("/api/feed", "get"): {
        "posts": [
            {
                "post_id": "post_demo",
                "festival_id": "beach-please",
                "format": "reel",
                "likes": 12,
                "comments_count": 3,
            }
        ],
        "leaderboard": [],
    },
    ("/api/feed", "post"): {
        "post": {
            "post_id": "post_demo",
            "festival_id": "beach-please",
            "format": "reel",
            "likes": 0,
            "comments_count": 0,
        }
    },
    ("/api/feed/{post_id}/like", "post"): {"post_id": "post_demo", "likes": 13},
    ("/api/feed/{post_id}/comments", "post"): {
        "comment": {
            "comment_id": "comment_demo",
            "post_id": "post_demo",
            "author": "Omul 1",
            "text": "Arată super!",
        }
    },
    ("/api/chat/channels", "get"): {
        "channels": [
            {
                "channel_id": "ch_beach-please_general",
                "scope": "festival",
                "festival_id": "beach-please",
                "name": "#general",
            }
        ]
    },
    ("/api/chat/channels/{channel_id}/messages", "get"): {
        "channel_id": "ch_beach-please_general",
        "messages": [
            {
                "message_id": "msg_demo",
                "channel_id": "ch_beach-please_general",
                "author": "Omul 3",
                "text": "Salut!",
            }
        ],
    },
    ("/api/chat/channels/{channel_id}/messages", "post"): {
        "message": {
            "message_id": "msg_demo",
            "channel_id": "ch_beach-please_general",
            "author": "Omul 3",
            "text": "Salut!",
        }
    },
    ("/api/health", "get"): {"status": "ok", "db": "ok"},
    ("/api/ai/status", "get"): {
        "ai_mode": "gemini",
        "model": "gemini-3.8-flash",
        "vertex_ai": True,
        "calibrated_profiles": ["beach-please"],
    },
}


def _set_json_example(container: dict, example) -> None:
    content = container.get("content", {}).get("application/json")
    if content is None:
        return
    content["examples"] = {"default": {"summary": "Exemplu", "value": example}}


def build_openapi(app: FastAPI) -> dict:
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        tags=TAGS,
    )

    for (path, method), (summary, description) in OPERATIONS.items():
        operation = schema.get("paths", {}).get(path, {}).get(method)
        if operation is None:
            continue
        operation["summary"] = summary
        operation["description"] = description

        if "requestBody" in operation and (path, method) in REQUEST_EXAMPLES:
            _set_json_example(operation["requestBody"], REQUEST_EXAMPLES[(path, method)])

        if (path, method) in RESPONSE_EXAMPLES:
            for code in ("200", "201", "202"):
                response = operation.get("responses", {}).get(code)
                if response is not None:
                    _set_json_example(response, RESPONSE_EXAMPLES[(path, method)])
                    break

    app.openapi_schema = schema
    return schema
