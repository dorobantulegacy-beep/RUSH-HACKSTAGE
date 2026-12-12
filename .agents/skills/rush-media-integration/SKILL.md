---
name: rush-media-integration
description: Integrează Media Engine RUSH în monorepo când pregătești branch-ul, interfețele apelabile, handoff-ul asincron sau laptopul demo.
---

# Integrarea Omului 4

## Scop și activare

Folosește pentru conectarea media la pipeline, preflight și checkpointurile echipei. Pentru schimbări de date folosește skill-ul de contract. Citește [calendarul și handoff-ul](references/sprint.md) când pregătești primul PR sau demo-ul.

## Flux de lucru

1. Confirmă că ești în checkoutul de echipă. Verifică `AGENTS.md`, statusul, branch-urile existente, contractele și schimbările colegilor. Folosește `feat/media-engine` unde este deja disponibil sau coordonează crearea lui din baza echipei. Limitează editările la responsabilitatea Omului 4. Fă merge în `main` doar coordonat la checkpoint. Evită resetul destructiv, force push și ștergerea branch-urilor.
2. Confirmă cu Omul 2 un pachet complet de intrare și maparea original/proxy. Confirmă cu Omul 3 semnăturile importabile, căile furnizate, lifecycle-ul joburilor, erorile, actualizarea versiunii la rerender, timingul și autorizarea URL-urilor. Pentru Omul 1 verifică ordinea caruselului, disponibilitatea URL-urilor și formatul playerului prin backend.
3. Expune funcții importabile fără execuție la import, configurate prin argumentele agreate. Omul 3 rulează funcțiile blocante într-un pool limitat sau folosește subprocess asincron după nevoi. Profilează un process pool numai dacă munca CPU și costul serializării îl justifică. Limitează FFmpeg și joburile împreună. Coordonează anularea și timeout-ul, deoarece anularea unui await nu oprește automat o funcție deja pornită în thread.
4. Rulează `python .agents/skills/rush-media-integration/scripts/check_environment.py` din rădăcina proiectului, cu interpreterul backendului. Verifică laptopul principal și un upload real cu setul demo înainte de livrare. Encoderele listate sunt candidați pentru probe ulterioare.

## Reguli tehnice și erori

Întoarce etapa, cauza și contextul necesar prin tipul de eroare convenit. Omul 3 gestionează stările API, procesarea paralelă și Demo Cache. Reproduce cu comanda, versiunea, fixture-ul și etapa pe mediul local. Păstrează logurile interne și limitează accesul la materialele demo.

## Verificare și criterii de finalizare

Verifică importul în mediul backend, pipeline-ul real upload → AI → Reel/carusel → ZIP în browser și răspunsul corect la eșec, rerender și procesare simultană. Confirmă cu echipa redarea/seek, publicarea în For You și fallback-ul cache la checkpointul relevant. Predă dependențele, pașii de reproducere și problemele deschise.
