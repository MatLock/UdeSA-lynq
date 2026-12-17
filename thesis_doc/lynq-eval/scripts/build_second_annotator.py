"""Draw the second annotator's sample and write their blind sheet.

Postings are drawn whole (every resume of a drawn posting), at random with a
fixed seed inside each stratum, so the sample can be checked against the
protocol and NDCG@5 can also be computed with the second annotator's labels.
The sheet keeps annotator A's pair ids and posting codes and carries A's
central-requirement lists, which the second annotator cannot edit. A's labels
never reach it.

It is written to labels/segundo_anotador/, outside the folder analyze.py reads,
so the pre-registered result keeps using annotator A's labels only.

    LYNQ_EVAL_DATA=data/v2 python3 scripts/build_second_annotator.py
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402
from build_annotation_sheet import COLUMNS  # noqa: E402

# Posting codes as they appear in labels/sheet_A.csv. A09 and A14 are left out on purpose:
# A09 has label 0 for every resume, so it has nothing to rank and adds only trivial
# agreement; A14's labels were corrected after annotation (correcciones_batch2.csv), so A
# has no single label to compare against.
STRATA = {
    "lote1_tecnologia": (["A02", "A03", "A04", "A05", "A07", "A08", "A10", "A12", "A13"], 2),
    "lote1_calidad_industria": (["A01", "A06", "A11"], 2),
    "lote2_comunicacion": (["A15"], 1),
    "lote2_abogacia": (["A16", "A17"], 1),
    "lote2_marketing": (["A18", "A19", "A20"], 1),
}
EXCLUDED = {"A09": "nota 0 en los 5 CVs: no hay nada que ordenar",
            "A14": "notas corregidas después de anotar: A no tiene una nota única"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--annotator", default="B")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--source", type=Path, default=store.LABELS_DIR / "sheet_A.csv")
    parser.add_argument("--out-dir", type=Path, default=store.LABELS_DIR / "segundo_anotador")
    args = parser.parse_args()

    with args.source.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    by_job: dict[str, list[dict]] = {}
    for row in rows:
        by_job.setdefault(row["aviso"], []).append(row)
    title = {job: next(r["aviso_titulo"] for r in rs if r["aviso_titulo"]) for job, rs in by_job.items()}
    description = {job: next(r["aviso_descripcion"] for r in rs if r["aviso_descripcion"]) for job, rs in by_job.items()}
    requirements = {job: next(r["requisitos_centrales"] for r in rs if r["requisitos_centrales"].strip())
                    for job, rs in by_job.items()}

    rng = random.Random(args.seed)
    drawn = {name: sorted(rng.sample(jobs, n)) for name, (jobs, n) in STRATA.items()}
    chosen = [job for jobs in drawn.values() for job in jobs]
    missing = [job for job in chosen if job not in by_job]
    if missing:
        raise SystemExit(f"Postings not in {args.source}: {missing}")

    order = rng.sample(chosen, len(chosen))
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    sheet = out / f"sheet_{args.annotator}.csv"
    with sheet.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for job in order:
            for position, row in enumerate(rng.sample(by_job[job], len(by_job[job]))):
                first = position == 0
                writer.writerow({
                    "pair_id": row["pair_id"], "aviso": job,
                    "aviso_titulo": title[job] if first else "",
                    "aviso_descripcion": description[job] if first else "",
                    "requisitos_centrales": requirements[job],
                    "cv": row["cv"], "cv_texto": row["cv_texto"],
                })

    pair_ids = sorted(r["pair_id"] for job in chosen for r in by_job[job])
    labels_a = Counter(r["match"] for job in chosen for r in by_job[job])
    (out / "seleccion.json").write_text(json.dumps({
        "seed": args.seed, "source": args.source.name, "annotator": args.annotator,
        "strata": {name: {"pool": STRATA[name][0], "drawn": jobs} for name, jobs in drawn.items()},
        "excluded": EXCLUDED, "postings": chosen, "pairs": pair_ids,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{len(pair_ids)} pairs from {len(chosen)} postings -> {sheet}")
    for name, jobs in drawn.items():
        print(f"  {name}: {', '.join(f'{j} ({title[j][:45]})' for j in jobs)}")
    print("  A's labels in the sample: " + ", ".join(f"{k}: {labels_a[k]}" for k in sorted(labels_a)))


if __name__ == "__main__":
    main()
