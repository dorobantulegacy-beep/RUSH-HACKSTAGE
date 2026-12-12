---
name: rush-media-preprocessing
description: Preprocesează uploaduri RUSH când ai nevoie de thumbnail-uri Pillow, proxy-uri 480p sau metadate FFprobe pentru analiză.
---

# Preprocesarea media RUSH

## Scop și activare

Folosește pentru `backend/media_engine/preprocessor.py` și materialele derivate pentru AI. Contractele de bază sunt `make_photo_thumb(src, dst, max_dim=1024)`, `make_video_proxy(src, dst)` și `get_video_metadata(src)`. Confirmă tipurile și retururile cu apelantul.

## Flux de lucru

1. Verifică disponibilitatea și versiunile FFmpeg și FFprobe din același mediu care pornește backendul. Folosește [preflight-ul media](../rush-media-integration/scripts/check_environment.py) când pregătești un laptop.
2. Foto: deschide imaginea cu Pillow în context manager, aplică `ImageOps.exif_transpose`, limitează latura maximă la 1024 px implicit, fără upscale și cu păstrarea proporțiilor. Convertește la RGB pentru JPEG, cu aplatizare explicită a transparenței pe fundalul agreat. Păstrează RGBA dacă formatul destinației permite alpha și contractul o cere. Pentru originalele mari folosește reducerea la decodare când formatul o permite și păstrează limitele de pixeli și memorie.
3. Inspectează video cu FFprobe JSON (`-show_format -show_streams -of json`). Citește durata, dimensiunile codate, rotația din side data sau tags, codecurile, ratele raționale și proprietățile audio. Tratează `N/A`, `0/0` și fluxul audio absent explicit. Pentru VFR nu deduce timestampuri din numărul de cadre sau dintr-o singură rată medie. Verifică timeline-ul comun proxy–original utilizat de AI.
4. Generează proxy-ul cu `scale=-2:480`, video țintă 500k, AAC 96k când sursa are audio. Selectează explicit primul stream video util și mapează audio opțional. Verifică orientarea rezultată și evită aplicarea rotației de două ori. Păstrează originalul și scrie derivatul într-un fișier temporar separat, pe același volum cu destinația.

## Reguli tehnice și erori

- Folosește o listă de argumente și `shell=False`, executabile rezolvate, căi locale validate, timeout configurabil și `-nostdin` la FFmpeg. Păstrează exit code, etapa și un fragment limitat de stderr în loguri. Pentru expirare, închide procesul și curăță rezultatul temporar.
- Distinge lipsa binarului, drepturile insuficiente, imaginea coruptă sau prea mare, streamul absent, timeoutul și eșecul decodării. Promovează doar un derivat verificat și închis, inclusiv pe Windows.
- 596 kb/s timp de 90 s înseamnă circa 6,7 MB înainte de overhead. Măsoară pe fixture și confirmă dacă limita de 6 MB cere ajustarea bitrate-ului. Pragul AI din plan este sub 20 MB pentru trimiterea inline; confirmă unitățile și limita efectivă cu Omul 2.

## Verificare și criterii de finalizare

Verifică proporțiile și orientarea JPEG/PNG, proxy de 480 px și dimensiune pară, metadate coerente pentru rotație, VFR și clip mut, plus originalul intact la succes și eroare. Măsoară pe setul demo țintele de 0,2 s/foto și 6 MB/90 s și raportează configurația și valorile observate.
