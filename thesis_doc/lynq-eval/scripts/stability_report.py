"""Stability of the extraction: needs no human labels.

Per posting and per resume: how much the skills and tags change between runs.
With resumes present, also: how much each pair's score moves when only the
extraction is redrawn, how stable each posting's ranking of resumes is, and how
many tag matches are lost to rewording (near misses).

    python3 scripts/stability_report.py      # writes results/stability.md
"""

from __future__ import annotations

import itertools
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import metrics, score, store  # noqa: E402
from lynq_eval.stability import mean_pairwise_jaccard, near_misses  # noqa: E402


def _fmt(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _mean(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def extraction_table(runs: dict[str, list[dict]], titles: dict[str, str], label: str) -> list[str]:
    lines = [f"| {label} | runs | skills Jaccard | tags Jaccard | # skills | # tags | latency s |",
             "|---|---|---|---|---|---|---|"]
    skills_j, tags_j = [], []
    for entity_id, entity_runs in sorted(runs.items()):
        fresh = [r for r in entity_runs if r["run"] > 0]
        sj = mean_pairwise_jaccard([r["skills"] for r in fresh])
        tj = mean_pairwise_jaccard([r["similarity_tags"] for r in fresh])
        skills_j.append(sj)
        tags_j.append(tj)
        latencies = [r["latency_s"] for r in fresh if "latency_s" in r]
        lines.append(
            f"| {titles.get(entity_id, entity_id)[:50]} | {len(fresh)} | {_fmt(sj)} | {_fmt(tj)} "
            f"| {_fmt(_mean([len(r['skills']) for r in fresh]), 1)} "
            f"| {_fmt(_mean([len(r['similarity_tags']) for r in fresh]), 1)} "
            f"| {_fmt(_mean(latencies), 1)} |"
        )
    lines.append(f"| **mean** | | **{_fmt(_mean(skills_j))}** | **{_fmt(_mean(tags_j))}** | | | |")
    return lines


def stored_vs_fresh(job_runs: dict[str, list[dict]]) -> list[str]:
    """Agreement of the ingestion-time extraction (run 0) with the fresh ones."""
    skills_j, tags_j = [], []
    for runs in job_runs.values():
        stored = [r for r in runs if r["run"] == 0]
        for fresh in (r for r in runs if r["run"] > 0):
            if stored:
                skills_j.append(mean_pairwise_jaccard([stored[0]["skills"], fresh["skills"]]))
                tags_j.append(mean_pairwise_jaccard([stored[0]["similarity_tags"], fresh["similarity_tags"]]))
    return [f"- Stored (ingestion) vs fresh extraction — skills Jaccard {_fmt(_mean(skills_j))}, "
            f"tags Jaccard {_fmt(_mean(tags_j))}."]


def pair_sections(job_runs: dict[str, list[dict]], cv_runs: dict[str, list[dict]]) -> list[str]:
    lines = ["", "## Score spread per pair (all job-run × resume-run combinations)", "",
             "| variant | mean SD (pts) | mean range (pts) | max range (pts) |", "|---|---|---|---|"]
    for name, variant in score.VARIANTS.items():
        sds, ranges = [], []
        for job_id, cv_id in itertools.product(job_runs, cv_runs):
            values = [variant(j["skills"], j["similarity_tags"], c["skills"], c["similarity_tags"])
                      for j in job_runs[job_id] if j["run"] > 0 for c in cv_runs[cv_id]]
            if len(values) > 1:
                sds.append(statistics.pstdev(values))
                ranges.append(max(values) - min(values))
        lines.append(f"| {name} | {_fmt(_mean(sds), 1)} | {_fmt(_mean(ranges), 1)} "
                     f"| {_fmt(max(ranges) if ranges else None, 0)} |")

    lines += ["", "## Ranking stability (production score, run r of posting vs run r of resumes)", ""]
    taus = []
    common_runs = set.intersection(*({r["run"] for r in rs} for rs in [*job_runs.values(), *cv_runs.values()]))
    common_runs.discard(0)
    cv_by_run = {cv: {r["run"]: r for r in runs} for cv, runs in cv_runs.items()}
    for job_id, runs in job_runs.items():
        by_run = {r["run"]: r for r in runs}
        rankings = []
        for run in sorted(common_runs):
            job = by_run[run]
            rankings.append([score.production(job["skills"], job["similarity_tags"],
                                              cv_by_run[cv][run]["skills"], cv_by_run[cv][run]["similarity_tags"])
                             for cv in sorted(cv_runs)])
        taus += [metrics.kendall_tau_b(a, b) for a, b in itertools.combinations(rankings, 2)]
    lines.append(f"- Mean Kendall τ-b between runs: {_fmt(_mean(taus))} "
                 f"({len([t for t in taus if t is not None])} comparisons).")

    lines += ["", "## Tag matches lost to rewording (run 1 of each side)", ""]
    exact = misses = 0
    examples: Counter = Counter()
    for job_id, cv_id in itertools.product(job_runs, cv_runs):
        job = next((r for r in job_runs[job_id] if r["run"] == 1), None)
        cv = next((r for r in cv_runs[cv_id] if r["run"] == 1), None)
        if not job or not cv:
            continue
        vocabulary = score.normalize(cv["skills"], cv["similarity_tags"])
        exact += len(score.normalize(job["similarity_tags"]) & vocabulary)
        found = near_misses(job["similarity_tags"], [*cv["skills"], *cv["similarity_tags"]])
        misses += len(found)
        examples.update(found)
    lines.append(f"- Exact tag matches: {exact}. Near misses (same meaning, different text): {misses}.")
    for (job_term, cv_term), count in examples.most_common(10):
        lines.append(f"  - `{job_term}` vs `{cv_term}` ×{count}")
    return lines


def main() -> None:
    job_runs = store.runs_by_id(store.JOB_RUNS, "jobId")
    cv_runs = store.runs_by_id(store.CV_RUNS, "cvId")
    if not job_runs:
        raise SystemExit("No extraction runs yet: run scripts/extract_jobs.py first.")
    titles = {job["jobId"]: job["title"] for job in store.read_jsonl(store.JOBS)}

    lines = ["# Extraction stability", "", "## Postings", ""]
    lines += extraction_table(job_runs, titles, "posting")
    lines += ["", *stored_vs_fresh(job_runs)]
    if cv_runs:
        lines += ["", "## Resumes", "", *extraction_table(cv_runs, {}, "resume")]
        lines += pair_sections(job_runs, cv_runs)

    store.RESULTS.mkdir(parents=True, exist_ok=True)
    out = store.RESULTS / "stability.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
