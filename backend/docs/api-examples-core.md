# Exemple curl — endpoint-urile 1–12 (core Omul 3)

> Windows: folosește `curl.exe`. Serverul local: `http://127.0.0.1:8000`.
> Endpoint-urile 13–19 (feed/chat) sunt documentate separat de Gemini.

## 1–2. Festivaluri

```bash
curl.exe http://127.0.0.1:8000/api/festivals

curl.exe -X POST http://127.0.0.1:8000/api/festivals \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"Test Fest\",\"edition\":\"2026\",\"location\":\"Bucharest\"}"
```

## 3. Brand DNA

```bash
curl.exe -X PUT http://127.0.0.1:8000/api/festivals/beach-please/brand \
  -H "Content-Type: application/json" \
  -d "{\"primary_color\":\"#00E5FF\",\"visual_preset\":\"Stage Contrast\",\"mandatory_hashtags\":[\"#BeachPlease\"]}"
```

## 4. Logo

```bash
curl.exe -X POST http://127.0.0.1:8000/api/festivals/beach-please/logo \
  -F "file=@logo.png;type=image/png"
```

## 5. Brand analyze (blocat pe O2)

```bash
curl.exe -X POST http://127.0.0.1:8000/api/festivals/beach-please/brand/analyze
# 501 până la ai_engine.brand_analyzer
```

## 6. Creează moment

```bash
curl.exe -X POST http://127.0.0.1:8000/api/moments \
  -H "Content-Type: application/json" \
  -d "{\"festival_id\":\"beach-please\",\"artist_name\":\"Artist\",\"stage_name\":\"Mainstage\"}"
# răspuns: moment_id
```

## 7. Upload materiale

```bash
curl.exe -X POST http://127.0.0.1:8000/api/moments/MOMENT_ID/assets \
  -F "files=@photo.jpg;type=image/jpeg" \
  -F "files=@clip.mp4;type=video/mp4" \
  -F "source=desktop"
```

## 8. Șterge material

```bash
curl.exe -X DELETE http://127.0.0.1:8000/api/moments/MOMENT_ID/assets/FILE_ID
```

## 9. Pornește procesarea

```bash
curl.exe -X POST http://127.0.0.1:8000/api/moments/MOMENT_ID/process
# 202; fără O2/O4 -> status error cu mesaj clar
```

## 10. Status

```bash
curl.exe http://127.0.0.1:8000/api/moments/MOMENT_ID/status
```

## 11. Regenerate copy (blocat pe O2)

```bash
curl.exe -X POST http://127.0.0.1:8000/api/moments/MOMENT_ID/regenerate-copy \
  -H "Content-Type: application/json" \
  -d "{\"instruction\":\"mai scurt si mai hype\"}"
```

## 12. Rerender carousel (blocat pe O4)

```bash
curl.exe -X POST http://127.0.0.1:8000/api/moments/MOMENT_ID/rerender-carousel
# 501 până la media_engine.photo_renderer
```
