---
name: rush-media-export
description: Împachetează artefactele RUSH când trebuie generat, verificat sau actualizat ZIP-ul local și legăturile exportului.
---

# Exportul media RUSH

## Scop și activare

Folosește în `backend/media_engine/zip_packager.py` pentru `rush_pack_{moment_id}.zip`, regenerarea lui după editări și predarea căii către backend. Endpointul, autorizarea, starea jobului și publicarea în For You aparțin Omului 3.

## Flux de lucru

1. Primește o versiune coerentă a renderului, validată pentru festival și moment: `reel_final.mp4`, exact slide-urile JPEG finale ordonate și `caption.txt` UTF-8 cu descrierea și hashtagurile curente.
2. Construiește explicit lista de membri. Verifică existența, căile canonice și numele unice înainte de a scrie. Acceptă numai numele plate convenite, din snapshotul validat. Evită globurile pe directoare partajate și tratează `moment_id` după convenția sigură de naming convenită.
3. Creează cu `zipfile` într-un temporar unic lângă destinație. Pentru JPEG și MP4 evaluate deja ca fiind comprimate poți folosi `ZIP_STORED`. Închide arhiva și redeschide-o pentru verificarea manifestului, numărului de intrări și `ZipFile.testzip()`. Decodează `caption.txt` strict UTF-8 și compară-l cu versiunea agreată.
4. Promovează cu `os.replace` pe același volum, după închiderea fișierelor. Coordonează predarea întregii generații cu Omul 3. Înlocuirea atomică a arhivei protejează un singur fișier. Publică URL-urile și metadatele pachetului doar când toate trimit către aceeași versiune.
5. Folosește namespace festival/moment și coordonarea pe moment din backend ca două rerandări să nu publice în ordine greșită. Retry-ul aceluiași snapshot păstrează coerența membrilor și o singură versiune activă. După swap, reorder sau schimbare de copertă actualizează ZIP-ul. Schimbările de copy urmează fluxul de publicare agreat.

## Reguli tehnice și erori

Include numai livrabilele finale. Pentru membru lipsă, CRC invalid, coliziune sau fișier blocat pe Windows, tratează cauza, curăță temporarul și păstrează versiunea publicată. Folosește URL-uri relative la rădăcina serverului din convenția backendului și lasă căile OS în interior.

## Verificare și criterii de finalizare

Verifică numele arhivei, lista exactă a membrilor, CRC, descărcarea și conținutul UTF-8 cu diacritice. Testează export inițial, repetare, rerandare cu mai puține slide-uri și eșec înainte de promovare, plus două festivaluri.
