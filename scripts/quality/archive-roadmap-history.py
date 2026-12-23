#!/usr/bin/env python3
"""Archive les entrées datées anciennes des lignes H du portefeuille de roadmap.

Chaque cellule « Preuve » accumule des entrées `**JJ/MM … :**`. Celles de plus de
`--days` jours partent, dans leur ordre, sous `## Hnn` de l'archive (ajout
seulement) ; la cellule garde l'en-tête non daté, les entrées récentes et un lien.
Sans réseau ni secret ; `--check` n'écrit rien et sort 1 s'il reste à archiver.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PORTFOLIO = ROOT / "docs/roadmap-portfolio.md"
ARCHIVE = ROOT / "docs/archive/roadmap-portfolio-history.md"
LINK = "archive/roadmap-portfolio-history.md"
# Une entrée commence par un gras dont les 40 premiers caractères portent JJ/MM.
ENTRY = re.compile(r"(?=\*\*[^*]{0,40}?\b\d{2}/\d{2}\b)")
DATE = re.compile(r"\b(\d{2})/(\d{2})\b")
ROW = re.compile(r"^\| (H\d{2}) \|")
TRAIL = re.compile(r" — \[Historique avant le \d{2}/\d{2}\]\(" + re.escape(LINK) + r"#h\d{2}\)")


def entry_date(segment: str, today: dt.date) -> dt.date | None:
    match = DATE.search(segment[:44])
    if not match:
        return None
    day, month = int(match[1]), int(match[2])
    try:
        found = dt.date(today.year, month, day)
    except ValueError:
        return None
    # Une date « future » appartient à l'année précédente (décembre lu en janvier).
    return found.replace(year=today.year - 1) if found > today else found


def split_cell(cell: str, cutoff: dt.date, today: dt.date) -> tuple[str, list[str]]:
    """Renvoie (cellule gardée, entrées archivées) ; une entrée non datée suit la précédente."""
    head, *entries = ENTRY.split(cell)
    dates = [entry_date(segment, today) for segment in entries]
    # L'entrée la plus récente reste toujours : elle porte l'état courant de la ligne.
    newest = max(range(len(entries)), key=lambda i: dates[i] or dt.date.min, default=-1)
    kept, old = [head], []
    for index, (segment, date) in enumerate(zip(entries, dates)):
        archived = date is not None and date < cutoff and index != newest
        (old if archived else kept).append(segment.strip())
    return " ".join(part.strip() for part in kept if part.strip()), old


def archive(text: str, cutoff: dt.date, today: dt.date) -> tuple[str, dict[str, list[str]]]:
    lines, moved = text.splitlines(keepends=True), {}
    for index, line in enumerate(lines):
        match = ROW.match(line)
        if not match:
            continue
        cells = line.rstrip("\n").rstrip().removesuffix("|").split(" | ")
        ident = match[1]
        # Le lien d'archive est retiré puis remis en fin, pour ne jamais partir avec une entrée.
        cell = TRAIL.sub("", cells[-1])
        kept, old = split_cell(cell, cutoff, today)
        if not old:
            continue
        moved[ident] = old
        kept += f" — [Historique avant le {cutoff:%d/%m}]({LINK}#{ident.lower()})"
        cells[-1] = kept
        lines[index] = " | ".join(cells) + " |\n"
    return "".join(lines), moved


def append_archive(path: Path, moved: dict[str, list[str]], today: dt.date) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else (
        "# Historique du portefeuille de roadmap\n\n"
        "Entrées datées retirées de `docs/roadmap-portfolio.md` par "
        "`scripts/quality/archive-roadmap-history.py`, ajoutées sans réécriture.\n"
    )
    for ident in sorted(moved):
        header = f"\n## {ident}\n"
        block = f"\n### Archivé le {today:%d/%m/%Y}\n\n" + "\n\n".join(moved[ident]) + "\n"
        if header in text:
            # Insère à la fin de la section existante, avant la section suivante.
            start = text.index(header) + len(header)
            end = text.find("\n## ", start)
            end = len(text) if end < 0 else end
            text = text[:end].rstrip("\n") + "\n" + block + text[end:]
        else:
            text = text.rstrip("\n") + "\n" + header + block
    path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    cutoff = args.today - dt.timedelta(days=args.days)
    source = PORTFOLIO.read_text(encoding="utf-8")
    updated, moved = archive(source, cutoff, args.today)
    count = sum(map(len, moved.values()))
    print(f"roadmap_history={'TO_ARCHIVE' if moved else 'OK'} rows={len(moved)} entries={count} "
          f"chars={len(source)}->{len(updated)}")
    if moved and not args.check:
        append_archive(ARCHIVE, moved, args.today)
        PORTFOLIO.write_text(updated, encoding="utf-8")
    return 1 if moved and args.check else 0


if __name__ == "__main__":
    raise SystemExit(main())
