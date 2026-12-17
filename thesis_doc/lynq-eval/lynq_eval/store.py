"""Paths and JSON-lines helpers shared by the scripts.

Everything under ``data/`` and ``results/`` is git-ignored: it holds resumes and
what was extracted from them.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("LYNQ_EVAL_DATA", ROOT / "data"))
RESULTS = Path(os.environ.get("LYNQ_EVAL_RESULTS", ROOT / "results"))

JOBS = DATA / "jobs.jsonl"              # sampled postings, as stored by the platform
CVS_DIR = DATA / "cvs"                  # <CODE>.pdf, one per participant
PARSED_CVS = DATA / "cvs" / "parsed"    # <CODE>.json, structured and stripped of contact data
JOB_RUNS = DATA / "runs" / "jobs.jsonl"
CV_RUNS = DATA / "runs" / "cvs.jsonl"
LABELS_DIR = DATA / "labels"            # one CSV per annotator


def read_jsonl(path: Path) -> Iterator[dict]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def append_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def runs_by_id(path: Path, id_field: str) -> dict[str, list[dict]]:
    """Group extraction runs by entity id, ordered by run number."""
    grouped: dict[str, list[dict]] = {}
    for row in read_jsonl(path):
        grouped.setdefault(row[id_field], []).append(row)
    for runs in grouped.values():
        runs.sort(key=lambda row: row["run"])
    return grouped
