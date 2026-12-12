# Plan de implementare · Omul 4

| Pas | Livrabil Media Engine | Criteriu de acceptare |
|---|---|---|
| 1 · Preprocesare | Miniaturi, proxy-uri 480p și metadate | EXIF corect, original intact, proxy decodabil, teste cu rotație, VFR și clip mut. |
| 2 · Carusel | 4–6 JPEG-uri 1080 × 1350, preseturi și watermark | Ordinea selecției, crop corect, branding proporțional, publicare completă. |
| 3 · Reel | 4–6 segmente HD, ieșire MP4 verticală de 15–20 s | Verificare tăieturi, 30 FPS, H.264/AAC, faststart, decodare integrală. |
| 4 · Export | `rush_pack_{moment_id}.zip` cu Reel, slide-uri și text UTF-8 | Lista exactă de membri, CRC verificat, publicare atomică. |
| 5 · Editări și branding | Rerandare după swap/reorder, copertă și lower-third | Diacritice lizibile, originalele intacte, pachetul actualizat din aceeași versiune de editare. |
| 6 · QA și performanță | Probă locală completă, regresii, verificare vizuală și benchmark | Output verificat la succes și eșec. Măsurători separate pentru fixtures și setul demo de pe laptopul principal. |
| 7 · Predare | Funcții importabile și exemple pentru Omul 2 și Omul 3 | Contracte confirmate, backendul apelează Media Engine și echipa verifică browserul și exportul. |

Pașii 1–3 formează Media Core pentru H3. Exportul și conectarea cu echipa intră în H6. Editările și brandingul se închid la H9. Verificarea și regresiile continuă până la H12.

## Predarea funcțiilor locale

| Modul | Apel și rezultat |
|---|---|
| `preprocessor.py` | `make_photo_thumb` și `make_video_proxy` întorc căile derivate. `get_video_metadata` întoarce dimensiunile codate, rotația, durata și informațiile video/audio. |
| `photo_renderer.py` | `render_carousel` primește originale rezolvate, cu `CarouselPhoto(path, crop_focus)` în ordine. Primește opțional `preset`, `logo_path`, `watermark_position`, `cover_headline` și `font_path`. Întoarce 4–6 căi ordonate. După swap sau reordonare, apelează `rerender_carousel` cu lista modificată și cu un director nou, apoi publică ZIP-ul acelei versiuni. |
| `reel_renderer.py` | `render_reel` primește tăieturi ordonate `ReelSegment(source, start_sec, end_sec)` din originale și scrie `reel_final.mp4`. Reperul implementat local este prima imagine a streamului video, inclusiv când audio pornește mai devreme sau mai târziu. Confirmă acest reper cu Omul 2 înaintea legării EDL-ului. |
| `zip_packager.py` | `export_zip` primește ID-ul momentului, Reelul și slide-urile din aceeași versiune, descrierea și hashtagurile. Întoarce fișierul ZIP validat. |
| `contracts.py` | `build_rendered_package` întoarce forma de rezultat din plan. Apelantul furnizează URL-urile deja publicate și timpul pipeline-ului convenit. |

Pentru copertă sau lower-third, transmite calea către fontul local TTF de brand împreună cu textul. Pentru watermark, transmite un PNG transparent al festivalului. Resolverul backendului trebuie să autorizeze calea originalului, a fontului și a logo-ului înainte să le paseze motorului. Apelează funcțiile blocante într-un worker limitat și folosește un director distinct pentru fiecare generație. Comută versiunea publică doar după ce randarea și ZIP-ul au reușit.

### Probă locală repetabilă

Rulează din rădăcina checkoutului, cu Python 3.11+ și cu FFmpeg și FFprobe în `PATH`. Encoderul trebuie să includă libx264 și AAC, iar filtrul `scale` să ofere opțiunea `reset_sar`.

```powershell
uv run --isolated --with-requirements backend/media_engine/requirements.txt python -B -m unittest discover -s backend/media_engine/tests -v
```

Testele generează fișiere locale temporare. Proba video este sărită dacă executabilele lipsesc. Pentru acceptarea demo, repetă pe materialele agreate și măsoară separat latența media și latența AI + Media.

## Ce este necesar pentru demo și predare

- Set demo aprobat: 4–6 fotografii, un clip vertical, un clip landscape sau livestream, un logo PNG transparent și fontul TTF de brand dacă este deja ales.
- De la Omul 2: un `ai_package.json` complet cu selecția, EDL-ul și textul pentru export. E util ca intrarea să includă același set demo.
- De la Omul 3: confirmarea reperului temporal al EDL, a funcțiilor apelate și a resolverului autorizat care mapează `file_id` la original. Backendul deține URL-urile, publicarea versiunilor, starea jobului și timpul end-to-end.
- Acces la laptopul principal pentru probele cu build-ul FFmpeg și browserul folosit la demo.
