# Audit multi-tenant — Omul 3

> Scop: verifică dacă fiecare rută/query respectă `festival_id` și unde există lacune.
> Concluzie: izolarea **datelor** este aplicată; izolarea **accesului** depinde de decizia de parolă/roluri (TASKS I1).

## Rezumat

| Nivel | Status |
|---|---|
| Filtrare pe `festival_id` în liste/filtre | ✅ aplicată |
| Derivarea `festival_id` din resursă la scriere | ✅ aplicată |
| Verificare apartenență la festival pe fiecare cerere | ⛔ blocat de auth (I1) |
| Protejare link direct `/storage/...` | ⛔ blocat de auth (I1) |
| Canale private de chat | ⛔ blocat de auth (I1) |

## Rută cu rută

| Rută | Cum se aplică festival_id | Lacună |
|---|---|---|
| `GET /api/festivals` | listă globală, fără filtru | nu expune materiale private |
| `POST /api/festivals` | creează festival + canale proprii | oricine poate crea (fără auth) |
| `PUT /api/festivals/{id}/brand` | `require_festival(id)` | fără verificare membru |
| `POST /api/festivals/{id}/logo` | `require_festival(id)` | fără verificare membru |
| `POST /api/festivals/{id}/brand/analyze` | `require_festival(id)` | 501 până la O2 |
| `POST /api/moments` | `require_festival(body.festival_id)` | fără verificare membru |
| `POST /api/moments/{id}/assets` | festival derivat din moment | fără verificare membru |
| `DELETE /api/moments/{id}/assets/{file_id}` | asset căutat cu `moment_id` | fără verificare membru |
| `POST /api/moments/{id}/process` | moment căutat după id | fără verificare membru |
| `GET /api/moments/{id}/status` | moment căutat după id | fără verificare membru |
| `POST /api/moments/{id}/regenerate-copy` | moment + brand din festival | fără verificare membru |
| `POST /api/moments/{id}/rerender-carousel` | moment căutat după id | fără verificare membru |
| `GET /api/feed` | filtru opțional `festival_id`; doar postări publicate | feed-ul e public prin design |
| `POST /api/feed` | festival derivat din moment, body-ul e ignorat | fără verificare membru |
| `POST /api/feed/{post_id}/like` | postare căutată după id | fără identitate user |
| `POST /api/feed/{post_id}/comments` | postare căutată după id | fără identitate user |
| `GET /api/chat/channels` | `scope=festival` cere `festival_id` | fără verificare membru |
| `GET /api/chat/channels/{id}/messages` | canal căutat după id | fără verificare membru |
| `POST /api/chat/channels/{id}/messages` | canal căutat după id | fără verificare membru |
| `/storage/...` | URL conține festivalul în cale | StaticFiles nu verifică accesul |

## Teste care acoperă izolarea datelor

- `backend/tests/test_multitenant.py`
  - feed: postarea din festivalul B nu apare în feed-ul A;
  - chat: canalele A și B au ID-uri disjuncte;
  - assets: contoarele și statusul nu se amestecă între festivaluri.
- `backend/tests/test_db.py`
  - FK cascade la ștergerea momentului;
  - path traversal nu șterge fișiere din afara storage.

## Ce lipsește pentru izolare completă

1. `festivals.password_hash` + tabel `festival_members` + roluri.
2. Rută de join + token/sesiune.
3. Dependency `require_member(festival_id)` pe rutele de mai sus.
4. Verificare acces pe `/storage` (semnătură/token pe link sau rută controlată).
5. Verificare acces pe canalele private de chat.

Detalii în `backend/docs/auth-proposal.md`; implementarea cere confirmarea utilizatorului (TASKS I1).
