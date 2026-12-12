---
name: rush-media-contract
description: Verifică și integrează contractele RUSH dintre AI, Media și FastAPI când lucrezi cu ai_package, EDL, brand_profile, file_id sau rendered_package.
---

# Contractele motorului media RUSH

## Scop și activare

Folosește acest skill pentru schema sau semantica datelor consumate și livrate de Omul 4, inclusiv semnături Python. Ajustările de look, filtergraph și orchestrare au skill-uri proprii.

## Flux de lucru

1. Citește instrucțiunile din checkout și inspectează modelele Pydantic ale Omului 2, apelurile Omului 3, tipurile consumatorului și exemplele existente. Compară cu [contractele și punctele de confirmat](references/contracte.md).
2. Separă validarea structurii la frontieră de verificarea fișierelor și duratelor la execuție. Păstrează numele, tipurile, comportamentul pentru câmpuri existente și semantica erorilor confirmate. Cere confirmarea proprietarului pentru orice schimbare incompatibilă.
3. Leagă fiecare `file_id` de o înregistrare furnizată de backend pentru festivalul și momentul curent. Confirmă tipul, sursa, existența și apartenența căii canonice la rădăcina autorizată, inclusiv după rezolvarea symlinkurilor și junction-urilor. Tratează ID-ul ca identificator opac.
4. Construiește rezultatul doar după validarea artefactelor finale. Separă timpii interni de randare de timpul de pipeline și lasă Omul 3 să confirme proprietarul lui `processing_time_sec`.

## Reguli tehnice și erori

- Pentru EDL verifică valori finite, ordinea segmentelor, numărul, sursa și intervalul `0 <= start < end <= durata_originalului`. Dacă normalizarea intervalelor este deja parte din contract, revalidează durata totală și segmentele după ea. Evită repararea editorială implicită.
- Verifică selecția și ordinea fotografiilor, profilul de brand și convențiile URL. Construiește URL-ul relativ la rădăcina serverului din convenția backendului, cu segmente codificate corect. Păstrează căile OS interne.
- Pentru payload invalid, asset lipsă, cale neautorizată sau timestamp imposibil, returnează eroarea structurată convenită, cu etapa și identificatorul relevant. Oprește publicarea pachetului incomplet și păstrează ultimul rezultat coerent.

## Verificare și criterii de finalizare

Rulează un contract test pe payload valid realist, un caz cu ID inexistent sau din alt festival și un EDL în afara duratei. Verifică serializarea modelului în versiunea Pydantic a proiectului și un apel real al consumatorului când acesta există. Predă diferențele, cazurile validate și acordurile rămase.
