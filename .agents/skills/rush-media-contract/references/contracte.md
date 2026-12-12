# Contractele de lucru din planul RUSH

Sursă de proiect: „RUSH — Plan de Coordonare (5 Capitole) | HACKSTAGE”, planul tehnic §§2–7 și descrierea produsului §§2, 5–9, 14. Tabelul inventariază câmpurile, iar modelele și apelanții confirmați în checkout stabilesc tipurile, câmpurile obligatorii, valorile implicite și extensiile acceptate.

| Frontieră | Câmpuri și obligații |
|---|---|
| Upload, Omul 3 → Omul 4 → Omul 2 | Originale și metadate asociate cu `festival_id`, `moment_id`, `file_id`, `source`, `media_type`; către AI pleacă thumbnail-uri și proxy-uri păstrând corespondența cu originalele. |
| `ai_package.json`, Omul 2 → Omul 4 și Omul 1 | `moment_id`, `artist_name`, `stage_name`; `carousel.cover_headline`, `carousel.selected_photos`, `carousel.rejected_photos`; `reel_edl.target_duration_sec`, `reel_edl.segments`; `copy.caption`, `copy.hashtags`, `copy.variants`. |
| Selecție și respingeri | Selecția poate include `file_id`, `order`, `score`, `role`, `crop_focus`, `reason`; exemplul de respingere are `file_id`, `score`, `reason`. Validează duplicate, ordinea și limitele din schema agreată. |
| Segmente | `source`, `file_id`, `start_sec`, `end_sec`, `reason`. Exemple de surse: `livestream` și `videographer`. Ordinea EDL controlează montajul. |
| `brand_profile`, Omul 3 → Omul 4 | Planul arată `visual_preset`, `watermark_position`, `logo_path`, `font_family`, `primary_color` în contextul brandului. Confirmă forma obiectului, enum-urile, valorile implicite și tratamentul brandingului opțional. |
| `rendered_package.json`, Omul 4 → Omul 3 → Omul 1 | `moment_id`, `processing_time_sec`, `reel_url`, `carousel_urls`, `download_zip_url`. Confirmă când se serializează și dacă Omul 3 completează timpul. |

Semnăturile de preprocesare apar în plan. Pentru carusel, Reel, ZIP și rerandare citește importurile existente sau agreează cu Omul 3 intrările, retururile, excepțiile și proprietarul publicării. Refolosește modelele și convențiile din repo. Pentru prima probă izolată cere o mostră AI completă sau construiește o fixture locală după o schemă confirmată.

## Puncte de clarificat înaintea integrării

- Exemplul AI are o singură poză și două segmente de 6,5 s, total 13 s față de ținta declarată 17 s. Exemplul Media are două URL-uri. Sunt ilustrări ale formei. Confirmă cu Omul 2 acceptarea a 4–6 fotografii și 4–6 segmente totalizând 15–20 s, regula editorială de 2,5–4,5 s pe segment, toleranța, clamp-ul și comportamentul pentru selecții insuficiente sau ținte diferite de sumă.
- Exemplul de URL folosește un ID mai scurt decât `moment_id`; exemplele de `file_id` seamănă cu nume de fișier. Omul 3 confirmă resolverul, URL-urile, namespace-ul festival/moment, câmpurile de storage și accesul autorizat la linkuri directe și cereri Range. Un mount static cu acces deschis ar contrazice izolarea cerută de descrierea produsului.
- Uploadul de stil acceptă PNG/SVG. Rendererul așteaptă PNG transparent. Echipa decide unde se validează și, dacă este cazul, se rasterizează SVG, plus tratamentul logo-ului absent sau invalid. Confirmă și tokenurile pentru preseturi, colț și font.
- Decide cu Omul 3 dacă `processing_time_sec` este timpul pipeline-ului, de la pornirea procesării până la disponibilitate, și cine îl setează. Cronometrează separat etapele media. Confirmă contractul pentru update după rerandare, editarea copy-ului, concurența și invalidarea cache-ului.
