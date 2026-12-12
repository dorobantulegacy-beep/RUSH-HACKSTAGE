# Rețetă de montaj și diagnosticare FFmpeg

## Construirea grafului

1. Probează fluxurile înaintea grafului și mapează explicit fluxul video util. Alege același reper temporal pentru video și audio pe fiecare sursă, inclusiv pentru fișiere cu `start_time` nenul sau offset între streamuri. Folosește `trim` și `atrim` pe intervalele EDL după alinierea acestor repere. Resetează timestampurile segmentelor pentru concat cu `setpts` și `asetpts`, păstrând offsetul audio–video măsurat prin completarea zonei lipsă când este necesar. Verifică un caz cu offset înainte de a optimiza seek-ul.
2. Pentru fundal blurat, pornește dintr-un `split`. Pe fundal scalează proporțional pentru acoperire, decupează la W×H și aplică blur. Pe prim-plan scalează proporțional pentru încadrare și centrează cu `overlay=(W-w)/2:(H-h)/2`. Pentru crop simplu scalează proporțional pentru acoperire și decupează central. Pentru surse anamorfe ține cont de raportul de afișare înainte de normalizarea SAR. Normalizează la aceeași rezoluție, SAR, FPS și format de pixeli.
3. Normalizează audio la 44.100 Hz stereo și format comun pentru concat. Aplică politica de nivel convenită, măsoară diferențele audibile și evită clipping. Pentru audio absent generează tăcere stereo la aceeași rată cu `anullsrc`, tăiată la durata segmentului. Completează sau taie fluxurile la frontiera segmentului când este necesar pentru a evita drift și umplere nedorită. Compară durata pe cadre și audio la îmbinări.
4. Cu filtrul `concat=n=N:v=1:a=1` alimentează perechile video/audio în ordinea EDL. Pentru concat demuxer și stream copy verifică parametrii reali ai streamurilor, time base și timestamps. Evită encodarea intermediară cu pierderi dacă un filtru unic este suficient. Pentru debug, păstrează o probă scurtă și jurnalul segmentului într-un spațiu privat.

## Remediere

| Simptom | Verificare și remediere |
|---|---|
| Invalid timestamps | Probează durata și reperul timestampurilor, confirmă unitățile, limitele și offseturile. Corectează referința EDL și rebazează segmentul după trim. |
| Missing audio stream | Probează înainte de mapare și adaugă tăcere finită când segmentul final are nevoie de audio. |
| Incompatible stream parameters | Compară geometrie, SAR, FPS/time base, pix_fmt, format audio, rată și layout. Normalizează și testează filtrul concat. |
| Broken pipe | Colectează stderr și exit code de la ambele procese, identifică primul proces închis, verifică timeout, mapare și resurse. Testează segmentul izolat. |
| Invalid filtergraph | Verifică filtrele din build, perechile de etichete și escaping-ul căilor și textului. Activează graful incremental pe o probă scurtă. |
| Odd frame dimensions | Folosește dimensiuni pare înainte de codare, inclusiv scalarea automată cu `-2` unde se potrivește. |
| Non-monotonic DTS | Identifică discontinuitatea în pachete, verifică intermediarele, normalizează timeline-ul și reperele de segment. Reencodează prin filtru dacă stream copy păstrează conflictul. |
| Corrupted input | Probează și decodează porțiunea relevantă cu erori raportate strict. Returnează cauza pentru acel asset și cere o sursă validă prin fluxul agreat. |
| Encoder unavailable | Verifică lista encoderelor și probează un encode real. Folosește libx264 verificat când hardware-ul eșuează. Dacă lipsește, semnalează dependența. |
| Audio-video desynchronization | Compară PTS la început, la îmbinări și la final. Verifică VFR, offsetul original, rata și durata tăcerii. Corectează sursa decalajului și verifică pe un reper vizual și sonor. |
