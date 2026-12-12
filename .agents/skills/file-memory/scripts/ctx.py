#!/usr/bin/env python3
"""ctx.py - jurnal de fisiere pentru agenti (OpenCode / Antigravity).

Tine un fisier markdown (.agent-memory/FILE_LOG.md) cu fiecare fisier analizat/modificat:
hash de continut + rezumat. Inainte sa deschizi un fisier rulezi `check`; daca e UNCHANGED
folosesti rezumatul si NU il mai deschizi.

Comenzi:
  check  <cale>...                      NEW / UNCHANGED / CHANGED / MISSING pentru fiecare cale
  record <cale> -a ACTIUNE -s "text"    salveaza/actualizeaza (ACTIUNE: read|partial|edited|created)
  record <cale> -a deleted              scoate din jurnal un fisier sters
  status                                listeaza ce din jurnal s-a schimbat/disparut de la ultima inregistrare
  note   "text"                         adauga o nota/decizie
  show                                  tipareste jurnalul
  forget <cale>...                      scoate caile din jurnal
  init                                  creeaza jurnalul gol

Doar biblioteca standard Python 3. Radacina proiectului = primul folder (de la cwd in sus) cu .git
sau .agent-memory; se poate forta cu variabila FILE_MEMORY_ROOT.
"""
import argparse
import datetime
import hashlib
import os
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

LOG_DIR = ".agent-memory"
LOG_NAME = "FILE_LOG.md"
SEC_FILES = "## Fișiere"
SEC_NOTES = "## Note și decizii"
HEADER = """# FILE_LOG — memoria de lucru a agentului

> Jurnal întreținut de skill-ul `file-memory`. Înainte să deschizi un fișier: `ctx.py check <cale>`.
> Dacă e UNCHANGED, folosește rezumatul de aici și NU îl redeschide. Nu edita hash-urile de mână.

"""
VALID_ACTIONS = {"read", "partial", "edited", "created", "deleted"}


def find_root() -> Path:
    env = os.environ.get("FILE_MEMORY_ROOT")
    if env:
        return Path(env).resolve()
    cur = Path.cwd().resolve()
    for p in [cur, *cur.parents]:
        if (p / LOG_DIR).exists() or (p / ".git").exists():
            return p
    return cur


ROOT = find_root()
LOG = ROOT / LOG_DIR / LOG_NAME


def key_of(arg: str) -> str:
    p = Path(arg)
    p = (Path.cwd() / p).resolve() if not p.is_absolute() else p.resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def abs_of(key: str) -> Path:
    p = Path(key)
    return p if p.is_absolute() else ROOT / key


def sha(path: Path) -> str:
    if path.is_dir():
        return "dir"
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def clean(text: str) -> str:
    return " ".join((text or "").replace("|", "/").split())


def load():
    rows, notes = {}, []
    if not LOG.exists():
        return rows, notes
    section = None
    for line in LOG.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line.strip()
            continue
        if section == SEC_FILES and line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 5 or cells[0] == "Fișier" or set(cells[0]) <= set("-: "):
                continue
            rows[cells[0].strip("`")] = [cells[1], cells[2], cells[3], " | ".join(cells[4:])]
        elif section == SEC_NOTES and line.startswith("- "):
            notes.append(line[2:].rstrip())
    return rows, notes


def save(rows, notes):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    out = [HEADER, SEC_FILES, "", "| Fișier | Hash | Acțiune | Actualizat | Rezumat |", "|---|---|---|---|---|"]
    for k in sorted(rows):
        h, a, d, s = rows[k]
        out.append(f"| `{k}` | {h} | {a} | {d} | {s} |")
    out += ["", SEC_NOTES, ""]
    out += [f"- {n}" for n in notes]
    LOG.write_text("\n".join(out) + "\n", encoding="utf-8")


def cmd_check(args):
    rows, _ = load()
    for a in args.paths:
        k = key_of(a)
        p = abs_of(k)
        if not p.exists():
            print(f"MISSING    {k}" + (" (era în jurnal; rulează `forget`)" if k in rows else ""))
        elif k not in rows:
            print(f"NEW        {k}")
        else:
            h, act, d, s = rows[k]
            if sha(p) == h:
                print(f"UNCHANGED  {k} [{act} {d}] :: {s}")
            else:
                print(f"CHANGED    {k} (ultima analiză {d}) :: {s}")


def cmd_record(args):
    rows, notes = load()
    k = key_of(args.path)
    p = abs_of(k)
    if args.action == "deleted":
        rows.pop(k, None)
        save(rows, notes)
        print(f"OK scos {k}")
        return
    if not p.exists():
        sys.exit(f"Eroare: {k} nu există")
    if not args.summary:
        sys.exit("Eroare: lipsește -s/--summary")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    rows[k] = [sha(p), args.action, now, clean(args.summary)]
    save(rows, notes)
    print(f"OK {args.action} {k}")


def cmd_status(_):
    rows, _n = load()
    bad = 0
    for k in sorted(rows):
        p = abs_of(k)
        if not p.exists():
            print(f"MISSING    {k}")
            bad += 1
        elif sha(p) != rows[k][0]:
            print(f"CHANGED    {k} (ultima analiză {rows[k][2]})")
            bad += 1
    print(f"{len(rows)} fișiere în jurnal, {bad} de re-verificat." if rows else "Jurnal gol.")


def cmd_note(args):
    rows, notes = load()
    text = clean(args.text)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d")
    entry = f"{stamp}: {text}"
    if not any(n.endswith(text) for n in notes):
        notes.append(entry)
    save(rows, notes)
    print("OK notă")


def cmd_show(_):
    if not LOG.exists():
        print("Jurnal gol (încă nu există).")
    else:
        print(LOG.read_text(encoding="utf-8"))


def cmd_forget(args):
    rows, notes = load()
    for a in args.paths:
        rows.pop(key_of(a), None)
    save(rows, notes)
    print("OK")


def cmd_init(_):
    if LOG.exists():
        print(f"Există deja: {LOG}")
    else:
        save({}, [])
        print(f"Creat: {LOG}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("check"); s.add_argument("paths", nargs="+"); s.set_defaults(f=cmd_check)
    s = sub.add_parser("record"); s.add_argument("path")
    s.add_argument("-a", "--action", required=True, choices=sorted(VALID_ACTIONS))
    s.add_argument("-s", "--summary"); s.set_defaults(f=cmd_record)
    s = sub.add_parser("status"); s.set_defaults(f=cmd_status)
    s = sub.add_parser("note"); s.add_argument("text"); s.set_defaults(f=cmd_note)
    s = sub.add_parser("show"); s.set_defaults(f=cmd_show)
    s = sub.add_parser("forget"); s.add_argument("paths", nargs="+"); s.set_defaults(f=cmd_forget)
    s = sub.add_parser("init"); s.set_defaults(f=cmd_init)
    args = ap.parse_args()
    args.f(args)


if __name__ == "__main__":
    main()
