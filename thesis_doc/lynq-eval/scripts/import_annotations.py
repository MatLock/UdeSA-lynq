"""Bring the labels downloaded from the annotation pages into data/labels/.

The pages export ``notas_<sheet>.csv`` (e.g. notas_sheet_A.csv, notas_retest_A.csv).
This merges each one into data/labels/<sheet>.csv by pair id, filling the
annotation columns, and reports pairs still unlabelled. Practice notes are ignored.

    python3 scripts/import_annotations.py                       # looks in ~/Downloads and ~/Desktop
    python3 scripts/import_annotations.py ~/Downloads/notas_sheet_A.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402

FIELDS = ("requisitos_centrales", "match", "cubiertos", "por_equivalente", "entrevista", "duda", "nota")
SEARCH = (Path.home() / "Desktop" / "lynq-anotacion", Path.home() / "Downloads", Path.home() / "Desktop",
          Path.home() / "Descargas")


def newest_exports() -> list[Path]:
    """The most recent notas_<sheet>.csv per sheet; browsers append (1), (2) on repeat downloads."""
    found: dict[str, Path] = {}
    for folder in SEARCH:
        for path in folder.glob("notas_*.csv"):
            sheet = path.stem.removeprefix("notas_").split(" (")[0]
            if not sheet.startswith("practica") and (sheet not in found or path.stat().st_mtime > found[sheet].stat().st_mtime):
                found[sheet] = path
    return list(found.values())


def merge(export: Path, labels_dir: Path = store.LABELS_DIR) -> None:
    sheet = export.stem.removeprefix("notas_").split(" (")[0]
    target = labels_dir / f"{sheet}.csv"
    if not target.exists():
        print(f"{export.name}: no sheet {target.name} in {labels_dir}, skipped.")
        return
    with export.open(encoding="utf-8-sig") as handle:
        notes = {row["pair_id"]: row for row in csv.DictReader(handle)}
    with target.open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        columns, rows = reader.fieldnames, list(reader)

    first_of_job = {}
    for row in rows:
        note = notes.get(row["pair_id"])
        if note:
            for field in FIELDS:
                row[field] = note.get(field, "")
        first_of_job.setdefault(row["aviso"], row)
    # The sheet keeps the requirements once per posting, on its first row.
    for row in rows:
        if row is not first_of_job[row["aviso"]]:
            row["requisitos_centrales"] = ""

    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    missing = [r["pair_id"] for r in rows if not r["match"].strip() or not r["entrevista"].strip()]
    print(f"{export} -> {target.name}: {len(rows) - len(missing)} of {len(rows)} pairs labelled"
          + (f"; missing {', '.join(missing[:10])}{'…' if len(missing) > 10 else ''}" if missing else ""))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("exports", nargs="*", type=Path)
    parser.add_argument("--labels-dir", type=Path, default=store.LABELS_DIR,
                        help="folder holding the sheets to fill (e.g. labels/segundo_anotador)")
    args = parser.parse_args()
    exports = [p.expanduser() for p in args.exports] or newest_exports()
    if not exports:
        raise SystemExit("No notas_*.csv found in ~/Downloads or ~/Desktop.")
    for export in exports:
        merge(export, args.labels_dir)


if __name__ == "__main__":
    main()
