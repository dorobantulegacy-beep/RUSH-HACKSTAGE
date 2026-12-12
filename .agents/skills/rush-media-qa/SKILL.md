---
name: rush-media-qa
description: Testează motorul media RUSH când ai nevoie de verificare automată, inspecție vizuală, regresie, smoke test sau validare în browser.
---

# Verificarea motorului media RUSH

## Scop și activare

Folosește după implementarea unei etape, pentru diagnosticarea unui rezultat suspect sau înainte de demo. Benchmark-ul comparativ și schimbările de configurație revin skill-ului de performanță.

## Flux de lucru

1. Pregătește fixture-uri locale reproductibile cu așteptări explicite și setul demo pentru aspect vizual. Folosește ID-uri și rădăcini separate pentru două festivaluri. Păstrează un director temporar pe test și originalele intacte.
2. Unit și regresie: verifică geometria crop-ului pe portret și landscape, EXIF, transparență PNG, logo absent/invalid, text lung și diacritice, ordine și swap. Acoperă clipuri 16:9 și 9:16, FPS diferite sau VFR, clipuri mute și rotite și probe corupte. Pentru fiecare defect reparat, păstrează o așteptare care eșua anterior.
3. Contract și integrare: validează payload complet, EDL invalid, lipsa unui fișier, izolare între festivaluri, moment concurent și apelurile reale dintre module. Verifică starea observabilă la eșec parțial și consistența ZIP-ului după rerandare. Verificările de acces prin URL direct și Range se fac cu Omul 3 în mediul echipei.
4. Smoke/end-to-end: pornește cu un upload aprobat, verifică stările, pachetul randat, seek în player, slide-urile și descărcarea ZIP, apoi schimbă festivalul și repetă o cale de regresie. Pentru benchmark folosește același set, documentează laptopul și cronometrează fazele.

## Reguli tehnice și erori

- Inspectează rezultatul video cu `ffprobe -v error -show_streams -show_format -of json`. Verifică rezoluție, durată, FPS, H.264, yuv420p, AAC, stereo și 44.100 Hz. Decodează complet ambele streamuri cu FFmpeg în null output, cu `-v error -xerror` și mapare explicită. Pentru faststart confirmă ordinea atomilor MP4 (`moov` înainte de `mdat`) când trebuie diagnosticat și testează pornirea/seek în browser cu servirea backendului.
- Inspectează toate slide-urile și cadrele de la început, la fiecare îmbinare și aproape de final. Verifică crop, fețe, watermark, text, luminanță și deformări. Ascultă începutul, tranzițiile și finalul. Păstrează dovada vizuală doar în spațiul autorizat.
- Raportează nivelul de test, fixture, comandă sau pași, rezultat observat și simptom reproductibil. Un test indisponibil rămâne neverificat.

## Criterii de finalizare

Verificările automate și vizuale relevante au rezultate înregistrate. Pentru orice problemă deschisă, predă cazul reproductibil și etapa afectată. Confirmă că exportul rămas disponibil este coerent după un eșec.
