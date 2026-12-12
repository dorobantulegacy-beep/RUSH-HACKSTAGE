---
name: rush-photo-rendering
description: Randează carusele RUSH cu Pillow când sarcina cere crop 4:5, preseturi, watermark, copertă sau rerandare după editări.
---

# Randarea caruselului RUSH

## Scop și activare

Lucrează în `backend/media_engine/photo_renderer.py` pentru carusel și `rerender_carousel`. Citește [rețetele vizuale](references/preseturi.md) pentru preseturi și reglaje.

## Flux de lucru

1. Consumă selecția validată de 4–6 fotografii în ordinea furnizată. Rezolvă originalele prin Omul 3, corectează EXIF, convertește profilele color valide spre sRGB dacă există și păstrează geometria subiectului.
2. Calculează crop-ul la 4:5 după orientare. Ancorează axa care pierde conținut conform `top`, `center`, `left` sau `right`; centrează axa rămasă. Verifică păstrarea subiectului la marginile crop-ului și revizuiește zona după cadru când indiciul e prea grosier. Păstrează pixelii originali ca sursă și folosește transformări deterministe.
3. Aplică presetul înainte de branding. Scalează logo-ul transparent proporțional și compune-l în colțul selectat cu 48 px margine. Pe primul slide adaugă gradient discret jos, apoi text. Folosește TTF local `SpaceGrotesk-Bold.ttf` sau `Montserrat-Bold.ttf` după profilul confirmat. Măsoară textul în pixeli, rupe-l pe cuvinte și ajustează corpul în limite lizibile. Rezervă zona watermarkului și măsoară inclusiv ascendenții și descendenții.
4. Encodează JPEG RGB de 1080 × 1350, `slide_01.jpg` până la ultimul slide real. După swap, reorder sau editare titlu recalculează coperta și produce o versiune coerentă în staging. Refolosește doar transformări ale căror intrări, preset și branding au rămas valide. Actualizează exportul prin fluxul de publicare.

## Reguli tehnice și erori

Tratează separat fișierul corupt, presetul necunoscut, logo-ul și fontul absent și textul care depășește spațiul. Aplică fallback-ul agreat. Pentru ancoră sau ordine invalidă folosește contractul existent, iar pentru erori de randare păstrează versiunea publicată.

## Verificare și criterii de finalizare

Deschide toate JPEG-urile, verifică dimensiunile, numerotarea și ordinea. Inspectează o copertă cu „Muzică, scenă, cântă, înălțime” și un titlu lung, cadrul artistului, transparența, marginile, culorile și supraexpunerile. Verifică swap și reorder împreună cu ZIP-ul revizuit. Măsoară ținta sub 2 s pe setul demo.
