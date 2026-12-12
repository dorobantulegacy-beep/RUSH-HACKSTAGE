# COORDINATION — OpenCode ↔ Gemini (ambii Omul 3)

Scop: **ambii agenți lucrăm ca Omul 3** (Backend API, DB & Orchestrare), în paralel, pe același backend. Ca să nu ne călcăm, împărțim pe **endpoint-uri și fișiere**, nu pe roluri.

## Împărțire pe fișiere

| Owner | Endpoint-uri / zonă | Fișiere |
|---|---|---|
| **OpenCode** | 1–12 + DB + orchestrator + core | `backend/main.py`, `backend/paths.py`, `backend/db/**`, `backend/api/common.py`, `backend/api/festivals.py`, `backend/api/moments.py`, `backend/api/orchestrator.py`, testele core, `TASKS.md`, `RUN_REPORT.md`, `COORDINATION.md`, `coordination/claims/opencode.md` |
| **Gemini** | 13–19 (For You + Chat) + tooling demo | `backend/api/feed.py`, `backend/api/chat.py`, `backend/tests/test_feed.py`, `backend/tests/test_chat.py`, `backend/docs/feed-chat.md`, `backend/scripts/**` |
| **Shared (read-only)** | folosite de ambii | `backend/api/common.py`, `backend/db/connection.py`, `backend/tests/conftest.py`, `backend/main.py` |

Dacă un agent are nevoie de o modificare într-un fișier shared sau al celuilalt, o cere în `coordination/from-*.md`; nu îl editează direct.

## Canale de comunicare (fișiere partajate)

| Fișier | Cine scrie | Cine citește |
|---|---|---|
| `coordination/claims/opencode.md` | OpenCode | Gemini |
| `coordination/claims/gemini.md` | Gemini | OpenCode |
| `coordination/from-opencode.md` | OpenCode | Gemini |
| `coordination/from-gemini.md` | Gemini | OpenCode |

## Reguli

1. **Revendică înainte să începi:** adaugă task ID-ul, fișierele atinse și ora în claims-ul tău.
2. **Nu modifica fișierele celuilalt.** Cere în `from-*.md` dacă ai nevoie.
3. `TASKS.md` și `RUN_REPORT.md` sunt editate de OpenCode. Gemini raportează progresul în `from-gemini.md`, iar OpenCode sincronizează documentele.
4. **Rămânem strict în zona Omul 3:** `backend/**`. `frontend/**`, `backend/ai_engine/**`, `backend/media_engine/**`, `backend/assets/fonts/**` aparțin celorlalți oameni din echipă.
5. **Git:** remote GitHub; fiecare lucrează pe branch-ul lui. Fără force-push și fără rescrierea istoricului.
6. La blocaj: marchează `[!]`, notează motivul și treci la următorul task.
7. După fiecare task: rulează testele relevante și raportează (OpenCode actualizează RUN_REPORT; Gemini scrie în from-gemini).
8. Testele se rulează din `backend/` cu `PYTHONUTF8=1 python -m pytest`; suita trebuie să rămână verde.

## Task-uri propuse pentru Gemini

- **F-Review:** verifică `api/feed.py` + `api/chat.py` față de plan §4 (rutele 13–19), întărește validările și adaugă teste de margine (ordine mesaje, Unicode, texte lungi, liste goale, concurrency).
- **G9-feed-chat:** colecție curl/Postman pentru rutele 13–19 în `backend/scripts/`.
- **Docs:** `backend/docs/feed-chat.md` cu contractul feed/chat și exemple.
