"""Build the blind annotation sheets, one CSV per annotator.

Pairs come from data/labels/pairs_selection.csv (columns jobId,cvId) when it
exists — the hand-picked design — or else every resume is paired with every
posting. Each annotator gets the postings in their own random order and the
resumes of a posting shuffled; no score appears anywhere. The opaque pair ids
are mapped back to (jobId, cvId) in data/labels/pairs.csv.

    python3 scripts/build_annotation_sheet.py --annotators A B --seed 11
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402

COLUMNS = ["pair_id", "aviso", "aviso_titulo", "aviso_descripcion", "requisitos_centrales",
           "cv", "cv_texto", "match", "cubiertos", "por_equivalente", "entrevista", "duda", "nota"]


def resume_text(resume: dict) -> str:
    """Plain-text rendering of a stripped resume, in the order a recruiter reads it."""
    parts = []
    personal = resume.get("personal_info") or {}
    if personal.get("headline"):
        parts.append(personal["headline"])
    if resume.get("summary"):
        parts.append(f"Resumen: {resume['summary']}")
    for job in resume.get("work_experience") or []:
        dates = f"{job.get('start_date') or '?'} – {'actual' if job.get('is_current') else job.get('end_date') or '?'}"
        parts.append(f"• {job.get('position') or ''} — {job.get('company') or ''} ({dates})")
        if job.get("description"):
            parts.append(f"  {job['description']}")
        parts += [f"  - {a}" for a in job.get("achievements") or []]
        if job.get("technologies"):
            parts.append(f"  Tecnologías: {', '.join(job['technologies'])}")
    for edu in resume.get("education") or []:
        parts.append(f"Formación: {edu.get('degree') or ''} {edu.get('field_of_study') or ''} — {edu.get('institution') or ''}")
    skills = resume.get("skills") or {}
    for bucket, title in (("technical", "Técnicas"), ("tools", "Herramientas"), ("soft", "Blandas")):
        if skills.get(bucket):
            parts.append(f"{title}: {', '.join(skills[bucket])}")
    languages = [f"{l.get('language')} ({l.get('proficiency') or '?'})" for l in resume.get("languages") or []]
    if languages:
        parts.append(f"Idiomas: {', '.join(languages)}")
    for cert in resume.get("certifications") or []:
        parts.append(f"Certificación: {cert.get('name') or ''} — {cert.get('issuer') or ''}")
    for project in resume.get("projects") or []:
        parts.append(f"Proyecto: {project.get('name') or ''}: {project.get('description') or ''}")
    return "\n".join(parts)


def selected_pairs(jobs: dict[str, dict], cvs: dict[str, dict]) -> list[tuple[str, str]]:
    selection = store.LABELS_DIR / "pairs_selection.csv"
    if not selection.exists():
        return [(job, cv) for job in jobs for cv in cvs]
    with selection.open(encoding="utf-8") as handle:
        pairs = [(row["jobId"], row["cvId"]) for row in csv.DictReader(handle)]
    unknown = [p for p in pairs if p[0] not in jobs or p[1] not in cvs]
    if unknown:
        raise SystemExit(f"Pairs naming an unknown posting or resume: {unknown}")
    return pairs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--annotators", nargs="+", default=["A", "B"])
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--retest-fraction", type=float, default=0.0,
                        help="also write retest_<annotator>.csv with this share of the pairs, "
                             "for a blind second pass that measures intra-annotator agreement")
    args = parser.parse_args()

    jobs = {job["jobId"]: job for job in store.read_jsonl(store.JOBS)}
    cvs = {path.stem: json.loads(path.read_text(encoding="utf-8"))
           for path in sorted(store.PARSED_CVS.glob("*.json"))}
    if not jobs or not cvs:
        raise SystemExit("Need data/jobs.jsonl and data/cvs/parsed/*.json first.")

    pairs = selected_pairs(jobs, cvs)
    rng = random.Random(args.seed)
    ids = [f"P{i:03d}" for i in rng.sample(range(1, len(pairs) + 1), len(pairs))]
    pair_ids = dict(zip(pairs, ids))

    store.LABELS_DIR.mkdir(parents=True, exist_ok=True)
    with (store.LABELS_DIR / "pairs.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["pair_id", "jobId", "cvId"])
        writer.writerows(sorted((pid, job, cv) for (job, cv), pid in pair_ids.items()))

    job_codes = {job: f"A{i:02d}" for i, job in enumerate(sorted({j for j, _ in pairs}), start=1)}
    sheets = [(annotator, f"sheet_{annotator}.csv", pairs) for annotator in args.annotators]
    if args.retest_fraction > 0:
        retest = rng.sample(pairs, max(1, round(len(pairs) * args.retest_fraction)))
        sheets += [(annotator, f"retest_{annotator}.csv", retest) for annotator in args.annotators]

    for annotator, name, sheet_pairs in sheets:
        write_sheet(store.LABELS_DIR / name, sheet_pairs, pair_ids, job_codes, jobs, cvs, rng)


def write_sheet(out, pairs, pair_ids, job_codes, jobs, cvs, rng) -> None:
    sheet_jobs = sorted({j for j, _ in pairs})
    order = rng.sample(sheet_jobs, len(sheet_jobs))
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for job_id in order:
            job_cvs = [cv for j, cv in pairs if j == job_id]
            for position, cv_id in enumerate(rng.sample(job_cvs, len(job_cvs))):
                first = position == 0
                writer.writerow({
                    "pair_id": pair_ids[(job_id, cv_id)],
                    "aviso": job_codes[job_id],
                    "aviso_titulo": jobs[job_id]["title"] if first else "",
                    "aviso_descripcion": jobs[job_id]["description"] if first else "",
                    "requisitos_centrales": "",
                    "cv": cv_id,
                    "cv_texto": resume_text(cvs[cv_id]),
                })
    print(f"{len(pairs)} pairs -> {out}")


if __name__ == "__main__":
    main()
