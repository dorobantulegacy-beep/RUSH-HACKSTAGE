# RUSH — HACKSTAGE

Platformă AI pentru echipele media ale festivalurilor: materiale → analiză AI → carusel + reel → aprobare → For You.

## Structură

```
backend/        FastAPI + SQLite + storage local (Omul 3)
  api/          rutele 1–19, orchestrator, OpenAPI
  db/           schema, seed, reset, conexiune
  tests/        116 teste pytest
  docs/         pipeline, multi-tenant, auth proposal, API examples
frontend/       Next.js (Omul 1) — când apare
coordination/   protocol OpenCode ↔ Gemini (claims + mesaje)
```

## Pornire rapidă

```powershell
cd backend
python -m pip install -r requirements.txt
python -m db.seed
uvicorn main:app --reload --port 8000
```

- Docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/api/health>
- Reset complet: `python -m db.reset`
- Teste: `python -m pip install -r requirements-dev.txt; python -m pytest`

## Documentație importantă

- `TASKS.md` — backlogul Omului 3, cu statusuri și blocaje
- `RUN_REPORT.md` — ce s-a livrat, teste, decizii, următori pași
- `GIT-SETUP.md` — conectarea la GitHub, branch-uri, pași de push
- `COORDINATION.md` — cum lucrează OpenCode și Gemini în paralel
- `backend/docs/` — pipeline, contracte, audit multi-tenant, auth proposal
- `RUSH — Plan de Coordonare (5 Capitole) _ HACKSTAGE.pdf` — planul original

## Git

- Branch de lucru: `feat/backend-core` (OpenCode) și `feat/gemini-feed-chat` (Gemini).
- Fără force-push și fără rescrierea istoricului.
- Nu se commit: `backend/rush.db`, `backend/storage/`, `.agent-memory/`, `.env`.
- Detalii: `GIT-SETUP.md`.

## Ownership (ambii sunt Omul 3)

- OpenCode: endpoint-uri 1–12 + DB + orchestrator + teste core.
- Gemini: endpoint-uri 13–19 (For You + Chat) + docs/scripts feed-chat.
- Restul echipa: `frontend/**`, `backend/ai_engine/**`, `backend/media_engine/**`, `backend/assets/fonts/**`.
