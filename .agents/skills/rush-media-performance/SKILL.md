---
name: rush-media-performance
description: Profilează și optimizează RUSH când trebuie măsurată latența media, capacitatea FFmpeg, memoria sau concurența randărilor.
---

# Performanța motorului media RUSH

## Scop și activare

Folosește acest skill pentru benchmark și optimizare după o randare corectă. Ținte de proiect: aproximativ 15–20 s media, video sub 15 s, carusel rerandat sub 2 s și pipeline AI + Media 20–35 s, confirmat împreună cu echipa. Planul menționează și 720p sub 12 s ca țintă de viteză și pragul H9 de 35–40 s pentru E2E.

## Flux de lucru

1. Fixează setul de intrare și EDL, rezoluția, materialele de brand, versiunile, configurația laptopului, workerii și sarcina concurentă. Folosește `time.perf_counter()` pe faze și o măsură de wall time totală. Măsoară cold și warm separat, cu cel puțin trei execuții comparabile dacă timpul permite. Raportează valorile brute, mediana, intervalul și eșecurile.
2. Profilează Python cu `cProfile` când costul e în Python și FFmpeg cu `-benchmark` plus wall time când costul e în encoding. Cronometrează separat decodarea, filtrele, encodarea, scrierile, ZIP și overhead-ul orchestrării. Etapele paralele au wall time suprapus. Măsoară end-to-end cu Omul 3 din start până la pachet utilizabil.
3. Schimbă o variabilă pe rând. Redu I/O și re-encode, cache-uiește resurse neschimbate cu chei care includ festivalul și versiunea, limitează imaginile decodate simultan, thread-urile FFmpeg și numărul joburilor. Măsoară vârful RAM și impactul concurenței, apoi verifică cleanup după succes, eșec și timeout.
4. Încearcă 1080p dacă respectă ținta. Treci la 720p după măsurarea unei depășiri repetabile. Evaluează NVENC, QSV și AMF doar dacă build-ul le listează și un encode real pe laptop reușește. Măsoară și costul filtrelor și transferurilor. Dacă encoderul hardware ales eșuează, reia cu libx264 verificat și profilul de rezoluție potrivit.

## Reguli tehnice și erori

Compară numai rezultate echivalente ca durată, branding, orientare, conținut și contract. La timeout, OOM, coadă saturată sau config hardware incompatibilă, izolează cauza, limitează resursele și repetă proba reprezentativă. Păstrează durata și brandingul în toate profilurile agreate.

## Verificare și criterii de finalizare

Predă comparația înainte/după pe aceleași fișiere și laptopul principal, cu validarea ieșirilor, profilurile de fallback probate și costul vizual evaluat. Marchează explicit țintele nemăsurate și abaterea observată.
