"""Build an additional annotation batch without touching the labels already made.

Pairs every posting of a candidates file with every resume (minus the excluded
ones), numbers pairs and postings after the ones in data/labels/pairs.csv and
the existing sheet, and writes:

- data/labels/pairs_<name>.csv   pair_id, jobId, cvId for this batch only
- data/labels/<name>.csv          the blind sheet, same columns as sheet_A.csv
- an HTML annotation page (--out), exporting notas_<name>.csv

The batch is merged into pairs.csv and sheet_A.csv only after it is annotated.

    LYNQ_EVAL_DATA=$PWD/data/v2 python3 scripts/build_batch.py \\
        --candidates data/v2/labels/batch2_candidates.json --exclude CV06 \\
        --name batch2_A --out ~/Desktop/lynq-anotacion/4_anotacion_lote2.html
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lynq_eval import store  # noqa: E402
from build_annotation_app import page  # noqa: E402
from build_annotation_sheet import COLUMNS, resume_text  # noqa: E402


def next_number(values: list[str], prefix: str) -> int:
    numbers = [int(v[len(prefix):]) for v in values if v.startswith(prefix) and v[len(prefix):].isdigit()]
    return max(numbers, default=0) + 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--name", required=True, help="sheet name, e.g. batch2_A")
    parser.add_argument("--exclude", nargs="*", default=[], help="resume codes left out")
    parser.add_argument("--out", type=Path, required=True, help="HTML page to write")
    parser.add_argument("--seed", type=int, default=41)
    args = parser.parse_args()

    sheet_path = store.LABELS_DIR / f"{args.name}.csv"
    if sheet_path.exists():
        raise SystemExit(f"{sheet_path} already exists: refusing to overwrite a batch.")

    job_ids = list(json.loads(args.candidates.read_text(encoding="utf-8"))["jobs"])
    jobs = {job["jobId"]: job for job in store.read_jsonl(store.JOBS)}
    missing = [j for j in job_ids if j not in jobs]
    if missing:
        raise SystemExit(f"Postings not in {store.JOBS}: {missing}")
    cvs = {p.stem: json.loads(p.read_text(encoding="utf-8"))
           for p in sorted(store.PARSED_CVS.glob("*.json")) if p.stem not in args.exclude}

    with (store.LABELS_DIR / "pairs.csv").open(encoding="utf-8") as handle:
        existing_pairs = [row["pair_id"] for row in csv.DictReader(handle)]
    with (store.LABELS_DIR / "sheet_A.csv").open(encoding="utf-8") as handle:
        existing_jobs = [row["aviso"] for row in csv.DictReader(handle)]
    first_pair, first_job = next_number(existing_pairs, "P"), next_number(existing_jobs, "A")

    rng = random.Random(args.seed)
    pairs = [(job, cv) for job in job_ids for cv in sorted(cvs)]
    numbers = rng.sample(range(first_pair, first_pair + len(pairs)), len(pairs))
    pair_ids = {pair: f"P{n:03d}" for pair, n in zip(pairs, numbers)}
    job_codes = {job: f"A{first_job + i:02d}" for i, job in enumerate(job_ids)}

    with (store.LABELS_DIR / f"pairs_{args.name}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["pair_id", "jobId", "cvId"])
        writer.writerows(sorted((pid, job, cv) for (job, cv), pid in pair_ids.items()))

    rows = []
    for job in rng.sample(job_ids, len(job_ids)):
        job_cvs = [cv for j, cv in pairs if j == job]
        for position, cv in enumerate(rng.sample(job_cvs, len(job_cvs))):
            first = position == 0
            rows.append({
                "pair_id": pair_ids[(job, cv)], "aviso": job_codes[job],
                "aviso_titulo": jobs[job]["title"] if first else "",
                "aviso_descripcion": jobs[job]["description"] if first else "",
                "requisitos_centrales": "", "cv": cv, "cv_texto": resume_text(cvs[cv]),
            })
    with sheet_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    out = args.out.expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page("Anotación LYNQ — lote 2", args.name,
                        [{k: r[k] for k in ("pair_id", "aviso", "aviso_titulo", "aviso_descripcion", "cv", "cv_texto")}
                         for r in rows]), encoding="utf-8")
    print(f"{len(pairs)} pairs ({len(job_ids)} postings × {len(cvs)} resumes), "
          f"pairs P{first_pair:03d}–P{first_pair + len(pairs) - 1:03d}, postings "
          f"A{first_job:02d}–A{first_job + len(job_ids) - 1:02d}")
    print(f"-> {sheet_path}\n-> {out}")


if __name__ == "__main__":
    main()
