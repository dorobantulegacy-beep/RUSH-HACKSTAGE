---
name: rush-video-rendering
description: Montează Reeluri RUSH din EDL și originale HD când ai nevoie de tăieturi precise, filtergraph FFmpeg, branding sau MP4 final.
---

# Randarea Reelului RUSH

## Scop și activare

Lucrează în `backend/media_engine/reel_renderer.py` pentru `reel_final.mp4`. Folosește [rețeta FFmpeg și diagnosticarea](references/ffmpeg.md) când proiectezi graful sau repari un eșec. Folosește skill-ul de contract când se schimbă interpretarea EDL.

## Flux de lucru

1. Primește EDL validat cu 4–6 segmente ordonate totalizând 15–20 s conform toleranței confirmate. Rezolvă originalele HD, inspectează streamurile și verifică intervalele pe timeline-ul original. Asigură tăieturi precise inclusiv între keyframe-uri prin decodare și trim.
2. Normalizează fiecare segment la 1080 × 1920, cu opțiunea măsurată 720 × 1280, la 30 FPS, SAR 1:1, `yuv420p`, audio 44.100 Hz stereo. Aplică orientarea o singură dată. Pentru 16:9 folosește crop central când subiectul rămâne în cadru sau compoziție cu fundal blurat pentru cadre largi. Păstrează proporțiile pe ambele straturi.
3. Concatenează numai segmente cu parametri, streamuri și timestamps normalizate. Aplică logo PNG și lower-third `ARTIST • SCENĂ` în zone sigure, cu contrast și font local cu diacritice. Evaluează textul și watermarkul pe cadre luminoase și întunecate. Folosește 720p cu layout scalat proporțional.
4. Livrează H.264 + AAC în MP4 cu `-c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -c:a aac -ar 44100 -ac 2 -movflags +faststart` ca punct de plecare. Verifică ieșirea temporară înainte de promovare.

## Reguli tehnice și erori

Construiește argumentele fără shell. Pentru text venit din payload, preferă compoziția dintr-un overlay transparent randat cu Pillow sau folosește `drawtext` cu `textfile` și `expansion=none` când build-ul și escaping-ul căilor permit. Folosește tăcere doar pentru segmentele care au nevoie de stream audio și păstrează audio real unde există. La eșec, izolează segmentul, păstrează stderr relevant, curăță staging și reia numai după identificarea cauzei.

## Verificare și criterii de finalizare

Verifică proprietățile livrabilului cu FFprobe și o decodare completă. Compară durata și tăieturile cu EDL, inspectează redimensionarea, brandingul, sincronizarea și mixul la îmbinări, apoi verifică redarea și seek în browser prin backend. Măsoară ținta sub 15 s pe laptopul demo.
