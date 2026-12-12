# HANDOFF — RUSH backend + coordination

Pachet pentru colegi: conține **backend-ul Omului 3** și **coordonarea**, ca să poată fi integrat și push-uit rapid.

## Ce conține

- `backend/` — FastAPI, SQLite, toate cele 19 rute, teste, docs, scripturi demo.
- `coordination/` — claims/mesaje OpenCode ↔ Gemini.
- Documente rădăcină: `TASKS.md`, `RUN_REPORT.md`, `README.md`, `GIT-SETUP.md`, `COORDINATION.md`, `AGENTS.md`, `HANDOFF.md`.

## Ce NU conține (intenționat)

- `frontend/` (Omul 1)
- `backend/ai_engine/` (Omul 2)
- `backend/media_engine/` + fonturi (Omul 4)
- `backend/rush.db`, `backend/storage/`, `.env`
- `.git`, `.agents/`, `.agent-memory/`, PDF-uri

## Integrare la colegi

1. Dezarhivează peste rădăcina repo-ului lor, păstrând folderele.
2. Nu suprascrie `frontend/`, `backend/ai_engine/`, `backend/media_engine/` — sunt ale altor oameni.
3. Rulează:
   ```powershell
   cd backend
   python -m pip install -r requirements-dev.txt
   python -m pytest
   ```
   Trebuie să fie **116 teste verzi**.
4. Commit + push pe branch-ul echipei:
   ```powershell
   git checkout -b feat/backend-core
   git add backend coordination TASKS.md RUN_REPORT.md README.md GIT-SETUP.md COORDINATION.md AGENTS.md HANDOFF.md
   git commit -m "feat(backend): RUSH Omul 3 backend + coordination"
   git push -u origin feat/backend-core
   ```

## Stare

- 116 teste verzi; live smoke OK.
- Git local pregătit pe `feat/backend-core`.
- Secrete/runtime excluse prin `.gitignore`.
- Blocaje rămase: O2/O4, ffmpeg/ffprobe, decizii de auth/publicare/like.
