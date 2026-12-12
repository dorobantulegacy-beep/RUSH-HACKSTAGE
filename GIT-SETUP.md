# Git setup — RUSH / HACKSTAGE

> Status: Git 2.56.1 + GitHub CLI 2.106.1 instalate. Repo local pe `feat/backend-core` (ultimul commit `3435865`). Lipsesc **URL-ul repo-ului** și **login-ul `gh`**.
> După ce utilizatorul rulează `gh auth login`, OpenCode adaugă remote-ul și face push pe `feat/backend-core`.

## Ce trebuie de la utilizator

1. URL-ul repo-ului GitHub (ex. `https://github.com/team/rush-hackstage`).
2. O singură autentificare în browser:

```powershell
gh auth login
# GitHub.com -> HTTPS -> Login with a web browser
```

Nu se trimit tokenuri în chat.

## Ce face OpenCode după auth

```powershell
$git = "C:\Program Files\Git\cmd\git.exe"
$gh  = "C:\Program Files\GitHub CLI\gh.exe"

& $gh auth status
& $git remote add origin <URL>
& $git push -u origin feat/backend-core
```

Repo-ul local există deja, cu commit-urile pe `feat/backend-core`; nu se mai face `init`.

Dacă `git` nu are identitate configurată:

```powershell
& $git config user.name "<nume GitHub>"
& $git config user.email "<email sau noreply>"
```

## Reguli

- Branch de lucru: `feat/backend-core`. Gemini lucrează tot pe el, dar doar în fișierele lui (`feed/chat/docs/scripts`).
- Merge în `main` după review; fără force-push și fără rescrierea istoricului.
- Nu se commit: `rush.db`, `storage/`, `.agent-memory/`, `__pycache__/`, `.env`.
- `.gitignore` acoperă deja aceste căi.
- Dacă remote-ul are deja istoric, push pe branch nou (fără pull peste fișierele locale); integrarea se face prin PR.

> Notă: modificările Gemini (feed/chat/docs/scripts) au fost commit-uite pe `feat/backend-core` în `e7d6c24`/`2060e1e`; working tree curat după `3435865`.
