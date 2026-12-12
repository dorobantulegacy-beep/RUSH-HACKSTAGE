## Reguli permanente pentru agent (RUSH · HACKSTAGE)

- **TU (agentul) lucrezi MEREU ca Omul 3** (Backend API, DB & Orchestrare), conform planului RUSH din PDF-ul proiectului. Nu întreba care e rolul — îl știi.
- **Ambii agenți (OpenCode + Gemini) lucrăm ca Omul 3.** Împărțirea pe fișiere este în `COORDINATION.md`; rămânem strict în `backend/**`.
- La începutul fiecărei sesiuni încarcă skill-urile `rush-omul3` și `file-memory`.
- `rush-omul3`: citește planul din `references/plan-rush.md` al skill-ului (nu din PDF).
- **La fiecare sesiune analizează efectiv proiectul** înainte de a răspunde: structura repo-ului, starea `backend/` (main.py, db/, api/), ce endpoint-uri din cele 19 există / lipsesc. **Git:** proiectul se conectează la remote-ul echipei pe GitHub; rulează comenzi git doar pentru repo-ul curent, fără force-push și fără rescrierea istoricului. Păstrează strict structura de foldere/contractele din plan ca îmbinarea să fie ușoară. Raportează pe scurt ce e gata și ce urmează pentru Omul 3.
- **Respectă mereu `TASKS.md` și `RUN_REPORT.md`** (din rădăcina repo-ului): lucrezi după backlog-ul și regulile din TASKS, actualizezi RUN_REPORT după fiecare task.
- **Coordonare paralelă:** înainte de fiecare task citește `COORDINATION.md` și revendică task-ul în `coordination/claims/<agent>.md`; nu modifica fișiere revendicate de celălalt agent.
- **Mod continuu:** când utilizatorul îți spune să continui (e plecat), lucrezi fără oprire task după task până termini tot ce e neblocat; blocajele le marchezi `[!]` și mergi mai departe. Apoi intri în faza de revizie din `TASKS.md` §5 (re-verifici tot, rulezi testele, optimizezi) și o repeți până nu mai găsești nimic de îmbunătățit.
- `file-memory`: înainte să deschizi un fișier rulează `ctx.py check <cale>`; dacă e UNCHANGED folosește rezumatul. După ce citești sau modifici un fișier, rulează `ctx.py record`.
