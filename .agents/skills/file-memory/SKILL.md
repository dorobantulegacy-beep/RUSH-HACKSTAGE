---
name: file-memory
description: Jurnal .md al fișierelor analizate/deschise/modificate, ca agentul să NU redeschidă același fișier a doua oară și să reducă consumul de tokeni (usage). Folosește ACEST skill la începutul fiecărei sesiuni și ÎNAINTE de fiecare deschidere/citire/analiză de fișier, respectiv DUPĂ fiecare citire sau modificare, în orice proiect — chiar dacă utilizatorul nu cere explicit. Declanșatori - cod de explorat, refactor, bug de urmărit, "ce face fișierul X", continuarea unei sesiuni anterioare, reducerea usage-ului sau a tokenilor, cache de context, memorie între sesiuni.
---

# file-memory — nu deschide același fișier de două ori

Menții un jurnal markdown: `.agent-memory/FILE_LOG.md` (la rădăcina proiectului). Fiecare fișier analizat sau modificat are acolo: hash de conținut, acțiune, dată și un **rezumat dens**. Scopul: dacă fișierul nu s-a schimbat, citești rezumatul (câteva zeci de tokeni) în loc de fișier (mii).

Scriptul `scripts/ctx.py` (doar Python 3, fără dependențe) face partea mecanică. Calea lui: `<folderul acestui skill>/scripts/ctx.py`, de obicei `.agents/skills/file-memory/scripts/ctx.py`. Folosește `python3` pe macOS/Linux și `python` pe Windows. Mai jos scriu `ctx` pentru comanda completă `python3 .agents/skills/file-memory/scripts/ctx.py`.

## Protocol (obligatoriu)

### 1. La începutul sesiunii
```
ctx status      # ce s-a schimbat/dispărut de la ultima analiză
ctx show        # doar dacă vrei tot contextul acumulat (note și decizii incluse)
```
Citește `FILE_LOG.md` o dată (este mic). De aici știi ce ai analizat deja în sesiunile trecute.

### 2. ÎNAINTE să deschizi orice fișier
```
ctx check src/app/page.tsx backend/api/moments.py     # poți da mai multe căi
```
Rezultate:
- **UNCHANGED** → NU deschide fișierul. Folosește rezumatul. Dacă îți trebuie o linie anume, folosește `grep`/citire pe interval de linii, nu fișierul întreg.
- **CHANGED** sau **NEW** → deschide-l, apoi înregistrează-l (pasul 3).
- **MISSING** → a fost șters/mutat; rulează `ctx forget <cale>`.

### 3. DUPĂ ce ai citit/analizat un fișier
```
ctx record <cale> -a read -s "Rol: ...; exporturi/funcții: ...; depinde de: ...; atenție: ..."
```
Dacă ai citit doar o parte (interval de linii, grep): `-a partial`, ca să nu pară analizat complet.

### 4. DUPĂ ce creezi sau modifici un fișier
```
ctx record <cale> -a edited  -s "Ce am schimbat și de ce; stare actuală"
ctx record <cale> -a created -s "Ce conține și la ce servește"
```
Înregistrează **după** ultima editare, ca hash-ul să corespundă versiunii finale. Dacă ștergi un fișier: `ctx record <cale> -a deleted`.

### 5. Decizii și descoperiri care nu țin de un singur fișier
```
ctx note "Auth: se folosește header X-Festival-Token; rutele din api/ trec prin dependency require_member"
```

## Cum scrii un rezumat bun (≤ ~400 caractere)
Rezumatul trebuie să te scutească de redeschidere. Include, în funcție de fișier:
- rolul fișierului într-o propoziție;
- funcții/clase/rute importante cu semnătura scurtă (ex. `POST /api/moments/{id}/process → orchestrator.run()`);
- tabele/coloane, variabile de mediu, dependențe importante;
- bug-uri găsite, TODO-uri, locuri delicate, intervale de linii utile;
- pentru `edited`: ce s-a schimbat și starea rămasă de făcut.

Evită rezumate vagi gen „fișier cu utilitare" — acelea te obligă să redeschizi.

## Reguli
- **Nu înregistra secrete**: nu pune în rezumat chei API, parole, conținut din `.env`; scrie doar „conține GEMINI_API_KEY".
- Fișiere binare / foarte mari (imagini, video, db): înregistrează doar ce sunt și unde sunt folosite.
- Nu edita de mână coloana Hash din `FILE_LOG.md`. Dacă Python nu e disponibil, poți edita tabelul manual cu rezumate, dar fără hash verificarea e „încredere" — spune-i utilizatorului.
- Dacă utilizatorul spune explicit „recitește fișierul X" sau fișierul e CHANGED, îl citești oricum.
- Jurnalul e personal: recomandă `.agent-memory/` în `.gitignore`, ca să nu intre în commit-uri.
- Nu redeschide un fișier doar „ca să verifici" când e UNCHANGED; încrederea în hash este scopul skill-ului.

## Exemplu de flux
1. `ctx check backend/api/orchestrator.py` → `NEW`
2. Îl citești, apoi: `ctx record backend/api/orchestrator.py -a read -s "run(moment_id): gather(foto_branch, video_branch) -> zip; actualizează moments.status; lipsește fallback cache"`
3. Îl modifici (adaugi fallback), apoi: `ctx record backend/api/orchestrator.py -a edited -s "Adăugat fallback DEMO_CACHE_MODE în run(); la eroare AI servește storage/cache/{festival_id}"`
4. Sesiune nouă: `ctx check backend/api/orchestrator.py` → `UNCHANGED … :: Adăugat fallback…` → nu îl mai deschizi.
