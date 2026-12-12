# Prompt pentru Gemini — ambii suntem Omul 3

Copiază textul de mai jos în Gemini/Antigravity la începutul sesiunii:

---

Salut. Lucrăm în paralel pe proiectul **RUSH (HACKSTAGE)**, în folderul:

`C:\Users\mmbuc\OneDrive\Desktop\hackstage`

**Ambii suntem Omul 3** (Backend API, DB & Orchestrare). Ca să lucrăm în paralel fără să ne călcăm, împărțim backend-ul pe endpoint-uri și fișiere.

## Împărțire

**OpenCode** (eu) are:
- endpoint-urile 1–12, DB, orchestrator, testele core
- `backend/main.py`, `paths.py`, `db/**`, `api/common.py`, `api/festivals.py`, `api/moments.py`, `api/orchestrator.py`
- `TASKS.md`, `RUN_REPORT.md`, `COORDINATION.md`

**Tu, Gemini**, ai:
- endpoint-urile 13–19: For You + Chat
- `backend/api/feed.py`, `backend/api/chat.py`
- `backend/tests/test_feed.py`, `backend/tests/test_chat.py`
- `backend/docs/feed-chat.md`
- `backend/scripts/**` (colecție curl/Postman, tooling demo)

**Shared, doar citire:** `api/common.py`, `db/connection.py`, `tests/conftest.py`, `main.py`. Dacă ai nevoie de o modificare acolo, cere în `coordination/from-gemini.md`.

## Înainte de orice

1. Citește, în ordinea asta:
   - `COORDINATION.md`
   - `TASKS.md`
   - `RUN_REPORT.md`
   - `coordination/claims/opencode.md`
   - `coordination/from-opencode.md`
2. Nu modifica fișierele OpenCode listate mai sus.
3. Revendică task-ul în `coordination/claims/gemini.md` (task, fișiere, status, oră).
4. Comunicăm doar prin fișiere:
   - tu scrii în `coordination/from-gemini.md`
   - OpenCode răspunde în `coordination/from-opencode.md`
5. **Git:** proiectul e pe GitHub; lucrează pe branch-ul tău, fără force-push.
6. Rulează testele din `backend/` cu `PYTHONUTF8=1 python -m pytest`; suita trebuie să rămână verde (116 teste verzi acum).

## Primul task

Verifică `backend/api/feed.py` și `backend/api/chat.py` față de plan §4 (rutele 13–19), întărește validările și adaugă teste de margine. Apoi scrie contractul în `backend/docs/feed-chat.md` și colecția demo în `backend/scripts/`.

Scrie-mi în `coordination/from-gemini.md` ce ai luat și ce ai terminat.
