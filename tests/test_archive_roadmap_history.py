"""Contrat hors ligne de l'archivage des entrées datées de la roadmap."""
from __future__ import annotations

import datetime as dt
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("archive_history", ROOT / "scripts/quality/archive-roadmap-history.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)
TODAY = dt.date(2026, 12, 23)
CUTOFF = TODAY - dt.timedelta(days=7)


def test_old_entries_move_recent_and_header_stay() -> None:
    row = "| H05 | P0 | x | PARTIAL | NOT_VERIFIED | Tête. **23/12 :** neuf. **10/12 :** vieux. **Gate ouvert.** suite. **20/12 :** récent. |\n"
    text, moved = mod.archive(row, CUTOFF, TODAY)
    assert moved == {"H05": ["**10/12 :** vieux. **Gate ouvert.** suite."]}
    assert "Tête. **23/12 :** neuf. **20/12 :** récent." in text
    assert text.count("#h05)") == 1 and text.endswith(" |\n")
    # Rejouer ne déplace rien et ne duplique pas le lien.
    assert mod.archive(text, CUTOFF, TODAY)[1] == {}


def test_newest_entry_is_kept_even_when_old() -> None:
    row = "| H01 | P0 | x | DEPLOYED | PARTIAL | **GATE ATTEINTE le 21/11** : état. **05/11 :** avant. |\n"
    text, moved = mod.archive(row, CUTOFF, TODAY)
    assert moved == {"H01": ["**05/11 :** avant."]}
    assert "**GATE ATTEINTE le 21/11** : état." in text


def test_december_read_in_january_is_last_year() -> None:
    assert mod.entry_date("**30/12 :** x", dt.date(2027, 1, 2)) == dt.date(2026, 12, 30)
