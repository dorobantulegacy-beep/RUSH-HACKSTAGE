# Calibrarea AI-ului RUSH

RUSH folosește Gemini pentru selecția pozelor, lista de tăieturi a Reelului (EDL) și textul postării. Iterațiile se compară pe aceleași materiale, cu același profil de festival și aceeași versiune de model. Pentru fiecare rulare păstrăm local versiunea prompturilor, modelul folosit efectiv, pachetul JSON și verdictul editorial.

## Prima probă

Rulează din folderul backend, cu dependențele din `requirements.txt` instalate și ffprobe disponibil în PATH.

    python -m ai_engine.evaluate --folder ../demo_pack --package ../demo_ai_package.json --festival beach-please-demo --photo-reference ai_engine/demo_photo_reference.json

Pachetul din repo provine dintr-o rulare offline. El conține șase fotografii și patru tăieturi cu durata totală de 17 secunde. Evaluatorul confirmă că pachetul respectă contractul demo și semnalează cele trei perechi de cadre similare incluse în carusel. Referința foto consemnează și cadrul neclar de evitat, care a rămas în lista de respingeri.

Evaluatorul verifică ID-urile, ordinea slide-urilor, sursele, intervalele în raport cu duratele măsurate local și hashtagurile obligatorii. Codul de ieșire e 0 pentru trecerea verificărilor tehnice, 1 pentru erori în pachet și 2 pentru erori de intrare. Observațiile editoriale cer revizie și nu blochează o rulare tehnic validă.

## Prima schimbare de prompt

Promptul de selecție cere acum gruparea vizuală a cadrelor similare și permite patru cadre când al cincilea ar repeta același moment. Rolurile se deduc din imagine. Pe setul demo, de exemplu, poza numită closeup arată scena și publicul într-un cadru larg. Compară varianta de pe feat/rush-ai-main-integration cu origin/feat/ai-engine pe același lot și același model. Urmărește dacă scade numărul de perechi similare selectate și dacă editorul acceptă coperta și decupajele.

## Prima rulare de model

După ce conexiunea Gemini trece proba CLI, poți genera un pachet nou în directorul temporar cu PowerShell din backend.

    python -m ai_engine.cli --check-key
    $rushBaselinePath = Join-Path $env:TEMP 'rush-gemini-baseline.json'
    python -m ai_engine.cli --folder ../demo_pack --festival beach-please-demo --out $rushBaselinePath
    python -m ai_engine.evaluate --folder ../demo_pack --package $rushBaselinePath --festival beach-please-demo --photo-reference ai_engine/demo_photo_reference.json

Fixture-ul video conține scene aproape identice la momentele inspectate. Folosește-l pentru a verifica timpii și legătura dintre fișiere. Pentru calitatea montajului, folosește un moment real cu evenimente vizuale și sonore distincte, indicații de brand și un Reel aprobat sau câteva intervale marcate de editor.

## Ce consemnăm din feedback

- **Carusel** — coperta preferată, ordinea acceptată, cadrele eliminate și motivul, decupajele în care subiectul își pierde fața sau contextul. Perechile similare sunt semnale de revizie. Într-un lot mic, editorul poate accepta o pereche ca să păstreze un carusel de patru cadre.
- **Reel** — pentru fiecare moment bun, fișierul, începutul, sfârșitul și motivul. Verifică dacă primul cadru introduce un moment puternic și dacă tăieturile urmăresc ce se vede și se aude.
- **Text** — versiunea aprobată, profilul de ton și afirmațiile corectate. Verifică artistul, scena, festivalul și orice detaliu despre ce s-a întâmplat pe scenă.

Păstrează cel puțin un moment pentru evaluare, fără să folosești etichetele lui ca exemple de prompt. După o modificare, compară aceleași materiale și notează ce a acceptat sau schimbat editorul.

## Conectare la Vertex AI

Setează valorile în `backend/.env` local și înlocuiește `YOUR_VERTEX_PROJECT` cu ID-ul proiectului Google Cloud.

```dotenv
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=YOUR_VERTEX_PROJECT
GOOGLE_CLOUD_LOCATION=global
GEMINI_MODEL=gemini-3.8-flash
GEMINI_FALLBACK_MODEL=gemini-flash-latest
```

```console
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_VERTEX_PROJECT
python -m ai_engine.cli --check-key
```

## Carusel, Reel și probe pe date reale

`data/photo_scorer.json` și `data/beach_please_playbook.json` sunt încărcate de motorul AI pentru profilul Beach, Please! Pentru recalibrare offline, instalează NumPy și rulează `python -m ai_engine.training.build_playbook --help` din backend pentru opțiunile de dataset.

Selecția foto, EDL-ul și copywriting-ul intră prin contractele existente din `pipeline.py`. Modulul `livestream_clips.py` oferă selecția mai multor clipuri, cu timpi în sursă, motiv, trei variante de caption și varianta de afișat. Verificatorul CLI apelează modulul direct și scrie fișierele MP4 și `highlights.json`.

Pentru probe, pune FFmpeg și ffprobe în PATH. Rulează din backend cu o rafală de cel puțin 100 de cadre, calea către live-ul original și un font local pentru export.

```console
python -m ai_engine.training.verify_pipeline --photos "path/to/burst" --live "path/to/livestream.mp4" --artist "Sheck Wes" --stage "Mainstage"
python -m ai_engine.training.verify_livestream_clips --live "path/to/livestream.mp4" --artist "Sheck Wes" --stage "Mainstage" --output "path/to/new-output" --font "path/to/bold.ttf"
```

Pe live-ul complet Sheck Wes de 30 min 54 s, proba CLI a analizat filmarea și a exportat două clipuri în 141,7 s, inclusiv 12,4 s pentru randare și verificarea MP4. [Caruselul editat, cele două montaje de referință și textele postărilor](training/examples/README.md) pot fi verificate direct din branch.
